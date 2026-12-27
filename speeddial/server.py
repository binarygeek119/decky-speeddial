#!/usr/bin/env python3
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("SPEEDDIAL_PORT", "80"))
HOST = os.environ.get("SPEEDDIAL_HOST", "127.0.0.1")


def _find_favorites_file():
    candidates = []
    # Decky settings env (when launched by plugin)
    settings_dir = os.environ.get("DECKY_PLUGIN_SETTINGS_DIR")
    if settings_dir:
        candidates.append(os.path.join(settings_dir, "favorites.json"))
    homes = []
    for h in (os.path.expanduser("~"), "/home/deck"):
        if h and h not in homes:
            homes.append(h)
    for home in homes:
        for name in ("decky-speeddial", "decky-chromium", "decky-chrome"):
            candidates.append(os.path.join(home, "homebrew", "settings", name, "favorites.json"))
        candidates.append(os.path.join(home, ".config", "decky-speeddial", "favorites.json"))
        candidates.append(os.path.join(home, ".config", "decky-chromium", "favorites.json"))
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0] if candidates else None


import hashlib

def _thumb_name_for_url(url):
    h = hashlib.sha1((url or "").encode("utf-8")).hexdigest()[:16]
    return h + ".png"


def _flatten_favorites(node, out):
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        if isinstance(value, str) and key.endswith("_P"):
            url = value
            thumb = _thumb_name_for_url(url)
            thumb_path = os.path.join(HERE, "thumbs", thumb)
            out.append({
                "title": key[:-2],
                "url": url,
                "thumb": f"/thumbs/{thumb}" if os.path.exists(thumb_path) else "",
            })
        elif isinstance(value, dict):
            _flatten_favorites(value, out)


DEFAULT_ITEMS = [
    {"title": "Google", "url": "https://www.google.com", "thumb": "/assets/site/google.jpg"},
]


def load_favorites():
    items = []
    path = _find_favorites_file()
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                _flatten_favorites(data, items)
        except Exception:
            pass
    # de-dupe by url, keep defaults first
    seen = set()
    uniq = []
    for it in DEFAULT_ITEMS + items:
        url = (it.get("url") or "").rstrip("/")
        if not url or url in seen:
            continue
        seen.add(url)
        uniq.append(it)
    return uniq


def refresh_thumbnail(url):
    if not url:
        return {"success": False, "error": "missing url"}
    import urllib.request, ssl
    thumb = _thumb_name_for_url(url)
    thumb_dir = os.path.join(HERE, "thumbs")
    os.makedirs(thumb_dir, exist_ok=True)
    thumb_path = os.path.join(thumb_dir, thumb)
    shot_url = "https://image.thum.io/get/width/640/crop/360/noanimate/" + url
    req = urllib.request.Request(shot_url, headers={"User-Agent": "decky-speeddial"})
    try:
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
        except Exception:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
                data = resp.read()
        if not data:
            return {"success": False, "error": "empty response"}
        with open(thumb_path, "wb") as f:
            f.write(data)
        return {"success": True, "thumb": f"/thumbs/{thumb}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def _send_json(self, obj, status=200):
        payload = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/favorites":
            self._send_json({"items": load_favorites()})
            return
        if parsed.path == "/api/refresh_thumbnail":
            from urllib.parse import parse_qs
            qs = parse_qs(parsed.query or "")
            url = (qs.get("url") or [""])[0]
            result = refresh_thumbnail(url)
            self._send_json(result, 200 if result.get("success") else 500)
            return
        if parsed.path.startswith("/assets/"):
            # serve plugin assets (e.g. /assets/site/google.jpg)
            rel = parsed.path.lstrip("/")
            base = os.path.join(os.path.dirname(HERE), "assets")
            target = os.path.normpath(os.path.join(os.path.dirname(HERE), rel))
            if not target.startswith(os.path.normpath(base) + os.sep) and target != os.path.normpath(base):
                self.send_error(403)
                return
            if os.path.exists(target) and os.path.isfile(target):
                ctype = "image/jpeg" if target.lower().endswith(".jpg") or target.lower().endswith(".jpeg") else "application/octet-stream"
                with open(target, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return
        if parsed.path in ("/", ""):
            self.path = "/speeddial.html"
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/refresh_thumbnail":
            try:
                length = int(self.headers.get("Content-Length") or "0")
                body = self.rfile.read(length) if length > 0 else b"{}"
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                data = {}
            url = data.get("url") or ""
            result = refresh_thumbnail(url)
            self._send_json(result, 200 if result.get("success") else 500)
            return
        self.send_error(404)

    def log_message(self, fmt, *args):
        # keep logs quiet
        pass


def main():
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as e:
        if e.errno == 98:  # address already in use
            print(f"SpeedDial server port {PORT} already in use, exiting.")
            return
        raise
    print(f"SpeedDial server running at http://{HOST}:{PORT}/speeddial.html")
    server.serve_forever()


if __name__ == "__main__":
    main()
