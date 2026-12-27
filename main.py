import asyncio
import json
import os
import subprocess
import sys

import decky_plugin
try:
    from settings import SettingsManager
except ModuleNotFoundError:
    from decky_loader.settings import SettingsManager

settingsDir = os.environ["DECKY_PLUGIN_SETTINGS_DIR"]

settingManagers = {
    "settings": SettingsManager(name="settings", settings_directory=settingsDir),
    "favorites": SettingsManager(name="favorites", settings_directory=settingsDir),
}

SERVICE_NAME = "decky-speeddial.service"
SERVICE_PATH = f"/etc/systemd/system/{SERVICE_NAME}"


class Plugin:
    def _config_dir(self):
        d = os.path.join(os.path.expanduser("~"), ".config", "decky-speeddial")
        os.makedirs(d, exist_ok=True)
        return d

    def _speed_dial_file(self):
        return os.path.join(self._config_dir(), "speeddial.json")

    def _speed_dial_html_path(self):
        return os.path.join(self._config_dir(), "speeddial.html")

    def _thumb_dir(self):
        d = os.path.join(decky_plugin.DECKY_PLUGIN_DIR, "speeddial", "thumbs")
        os.makedirs(d, exist_ok=True)
        return d

    def _thumb_name_for_url(self, url):
        import hashlib
        h = hashlib.sha1((url or "").encode("utf-8")).hexdigest()[:16]
        return h + ".png"

    def _flatten_favorites(self, node, prefix=""):
        items = []
        if not isinstance(node, dict):
            return items
        for key, value in node.items():
            if isinstance(value, str) and key.endswith("_P"):
                name = key[:-2]
                items.append({"title": name, "url": value})
            elif isinstance(value, dict):
                items.extend(self._flatten_favorites(value, prefix))
        return items

    def _load_speed_dial(self):
        # Pull from favorites (own settings first)
        try:
            favs = settingManagers.get("favorites")
            if favs:
                favs.read()
                data = favs.settings if isinstance(favs.settings, dict) else {}
                items = self._flatten_favorites(data)
                seen = set()
                out = []
                for it in items:
                    u = it.get("url")
                    if not u or u in seen:
                        continue
                    seen.add(u)
                    out.append(it)
                if out:
                    return out
        except Exception as e:
            decky_plugin.logger.error(f"Failed to load favorites for speed dial: {e}")

        # fallback to legacy speeddial.json
        p = self._speed_dial_file()
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return data
            except Exception:
                pass
        return []

    def _save_speed_dial(self, items):
        p = self._speed_dial_file()
        with open(p, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)

    def _write_speed_dial_html(self):
        items = self._load_speed_dial()
        import html as _html
        from urllib.parse import urlparse
        cards = []
        for item in items:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", "")).strip()
            if not url:
                continue
            title = str(item.get("title") or url)
            try:
                host = urlparse(url).hostname or url
            except Exception:
                host = url
            favicon = f"https://www.google.com/s2/favicons?domain={host}&sz=128"
            cards.append(f"""
            <a class=\"card\" href=\"{_html.escape(url)}\">
              <img class=\"icon\" src=\"{_html.escape(favicon)}\" alt=\"\">
              <div class=\"title\">{_html.escape(title)}</div>
              <div class=\"url\">{_html.escape(url)}</div>
            </a>""")
        cards_html = "\n".join(cards) if cards else '<div class="empty">No saved pages yet.</div>'
        doc = f"""<!doctype html>
<html>
<head>
<meta charset=\"utf-8\" />
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
<title>Speed Dial</title>
<style>
  body {{ margin:0; font-family:Arial, sans-serif; background: radial-gradient(ellipse at top, #2a475e 0%, #1b2838 45%, #141b24 100%); color:#c7d5e0; }}
  .header {{ padding:20px 28px; border-bottom:1px solid #000; position:sticky; top:0; background: linear-gradient(90deg,#171a21 0%, #1b2838 100%); z-index:2; }}
  .header h1 {{ margin:0; font-size:32px; color:#fff; font-weight:300; letter-spacing:.5px; }}
  .header .sub {{ color:#66c0f4; font-size:13px; margin-top:6px; text-transform:uppercase; letter-spacing:1px; }}
  .wrap {{ padding:24px; padding-bottom:70px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(180px,1fr)); gap:16px; }}
  .card {{ display:flex; flex-direction:column; align-items:center; gap:10px; padding:18px; background:linear-gradient(180deg, rgba(42,71,94,.9) 0%, rgba(22,32,45,.95) 100%); border:1px solid rgba(0,0,0,.35); box-shadow:0 0 8px rgba(0,0,0,.35); text-decoration:none; color:#fff; min-height:150px; }}
  .card:hover, .card:focus {{ outline:1px solid #66c0f4; filter:brightness(1.08); transform:translateY(-2px); }}
  .icon {{ width:64px; height:64px; border-radius:8px; background:#111; object-fit:contain; }}
  .title {{ font-size:14px; text-align:center; word-break:break-word; }}
  .url {{ font-size:11px; opacity:.6; text-align:center; word-break:break-word; }}
  .empty {{ opacity:.7; font-size:16px; padding:24px; }}
  .footer {{ position:fixed; left:0; right:0; bottom:0; padding:10px 28px; border-top:1px solid #000; background:rgba(23,26,33,.96); font-size:12px; color:#8f98a0; display:flex; justify-content:space-between; }}
</style>
</head>
<body>
  <div class=\"header\">
    <h1>Speed Dial</h1>
    <div class=\"sub\">Favorites</div>
  </div>
  <div class=\"wrap\">
    <div class=\"grid\">
      {cards_html}
    </div>
  </div>
  <div class=\"footer\">
    <div>L1 / R1: Scroll up/down</div>
    <div>{len(items)} saved</div>
  </div>
  <script>
    let raf=0;
    function poll(){{
      const pads = navigator.getGamepads ? navigator.getGamepads() : [];
      for (const gp of pads) {{
        if(!gp) continue;
        if (gp.buttons?.[4]?.pressed) window.scrollBy({{top:-20, behavior:'auto'}});
        if (gp.buttons?.[5]?.pressed) window.scrollBy({{top:20, behavior:'auto'}});
      }}
      raf = requestAnimationFrame(poll);
    }}
    raf = requestAnimationFrame(poll);
    window.addEventListener('keydown', (e) => {{
      if (e.key === 'PageUp') {{ e.preventDefault(); window.scrollBy({{top:-300, behavior:'smooth'}}); }}
      if (e.key === 'PageDown') {{ e.preventDefault(); window.scrollBy({{top:300, behavior:'smooth'}}); }}
    }});
  </script>
</body>
</html>"""
        path = self._speed_dial_html_path()
        with open(path, "w", encoding="utf-8") as f:
            f.write(doc)
        return path

    def _ensure_speeddial_service(self):
        server_py = os.path.join(decky_plugin.DECKY_PLUGIN_DIR, "speeddial", "server.py")
        service = f'''[Unit]
Description=Decky Speed Dial web server
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 {server_py}
WorkingDirectory={os.path.join(decky_plugin.DECKY_PLUGIN_DIR, "speeddial")}
Restart=on-failure
RestartSec=2
User=root
Environment=DECKY_PLUGIN_SETTINGS_DIR={settingsDir}

[Install]
WantedBy=multi-user.target
'''
        try:
            if not os.path.exists(server_py):
                decky_plugin.logger.error(f"SpeedDial server missing: {server_py}")
                return
            needs_reload = False
            if not os.path.exists(SERVICE_PATH):
                with open(SERVICE_PATH, "w", encoding="utf-8") as f:
                    f.write(service)
                needs_reload = True
                decky_plugin.logger.info(f"Installed {SERVICE_NAME}")
            else:
                try:
                    existing = open(SERVICE_PATH, "r", encoding="utf-8").read()
                except Exception:
                    existing = ""
                if existing != service:
                    with open(SERVICE_PATH, "w", encoding="utf-8") as f:
                        f.write(service)
                    needs_reload = True
                    decky_plugin.logger.info(f"Updated {SERVICE_NAME}")
            if needs_reload:
                subprocess.run(["systemctl", "daemon-reload"], check=False)
                subprocess.run(["systemctl", "enable", SERVICE_NAME], check=False)
            r = subprocess.run(["systemctl", "is-active", SERVICE_NAME], capture_output=True, text=True)
            if (r.stdout or "").strip() != "active":
                subprocess.run(["systemctl", "start", SERVICE_NAME], check=False)
                decky_plugin.logger.info(f"Started {SERVICE_NAME}")
        except Exception as e:
            decky_plugin.logger.error(f"Failed to ensure SpeedDial service: {e}")

    async def _main(self):
        decky_plugin.logger.info("Starting Decky Speed Dial")
        try:
            for name, manager in settingManagers.items():
                manager.read()
        except Exception as e:
            decky_plugin.logger.error(f"Failed to load settings: {e}")
        try:
            self._ensure_speeddial_service()
        except Exception as e:
            decky_plugin.logger.error(f"SpeedDial service setup failed: {e}")

    async def _unload(self):
        decky_plugin.logger.info("Unloading Decky Speed Dial")

    async def get_speed_dial(self):
        items = self._load_speed_dial()
        return {"success": True, "items": items}

    async def add_speed_dial(self, url="", title=""):
        url = (url or "").strip()
        if not url:
            return {"success": False, "error": "URL required"}
        items = self._load_speed_dial()
        if not any(isinstance(i, dict) and i.get("url") == url for i in items):
            items.append({"url": url, "title": (title or url).strip()})
            self._save_speed_dial(items)
        self._write_speed_dial_html()
        return {"success": True, "items": items}

    async def remove_speed_dial(self, url=""):
        url = (url or "").strip()
        items = self._load_speed_dial()
        items = [i for i in items if not (isinstance(i, dict) and i.get("url") == url)]
        self._save_speed_dial(items)
        self._write_speed_dial_html()
        return {"success": True, "items": items}

    async def get_speed_dial_url(self):
        self._write_speed_dial_html()
        return {"success": True, "url": "http://localhost/speeddial.html"}

    async def save_favorite_thumbnail(self, url="", name=""):
        try:
            if not url:
                return {"success": False, "error": "missing url"}
            import urllib.request, ssl
            thumb_name = self._thumb_name_for_url(url)
            thumb_path = os.path.join(self._thumb_dir(), thumb_name)
            shot_url = "https://image.thum.io/get/width/640/crop/360/noanimate/" + url
            req = urllib.request.Request(shot_url, headers={"User-Agent": "decky-speeddial"})

            def _dl():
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
                    raise Exception("empty response")
                with open(thumb_path, "wb") as f:
                    f.write(data)
                return len(data)

            size = await asyncio.to_thread(_dl)
            return {"success": True, "path": thumb_path, "name": thumb_name, "url": f"/thumbs/{thumb_name}", "size": size}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_status(self):
        active = False
        try:
            r = subprocess.run(["systemctl", "is-active", SERVICE_NAME], capture_output=True, text=True)
            active = (r.stdout or "").strip() == "active"
        except Exception:
            pass
        return {
            "success": True,
            "service": SERVICE_NAME,
            "active": active,
            "url": "http://localhost/speeddial.html",
        }
