import asyncio
import base64
import json
import os
import urllib.request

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

SITE_NAME = "speeddial"
DWS_API = "http://127.0.0.1:8888/__decky_web_server__/api"
DWS_BASE_URL = "http://127.0.0.1:8888"
DWS_HEALTH_URL = "http://127.0.0.1:8888/__decky_web_server__/health"


class Plugin:
    def _config_dir(self):
        d = os.path.join(os.path.expanduser("~"), ".config", "decky-speeddial")
        os.makedirs(d, exist_ok=True)
        return d

    def _speed_dial_file(self):
        return os.path.join(self._config_dir(), "speeddial.json")

    def _thumb_dir(self):
        d = os.path.join(decky_plugin.DECKY_PLUGIN_DIR, "speeddial", "thumbs")
        os.makedirs(d, exist_ok=True)
        return d

    def _site_dir(self):
        # Best-effort guess only; actual serving is handled by decky-web-server.
        # (decky-web-server stores sites under its own settings dir.)
        d = os.path.join(settingsDir, "sites", SITE_NAME)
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

    def _read_favorites_file(self, path):
        try:
            if path and os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return self._flatten_favorites(data)
        except Exception as e:
            decky_plugin.logger.error(f"Failed to read favorites file {path}: {e}")
        return []

    def _load_speed_dial(self):
        items = []
        # 1) own favorites settings
        try:
            favs = settingManagers.get("favorites")
            if favs:
                favs.read()
                data = favs.settings if isinstance(favs.settings, dict) else {}
                items.extend(self._flatten_favorites(data))
        except Exception as e:
            decky_plugin.logger.error(f"Failed to load favorites for speed dial: {e}")

        # 2) fallback to known browser plugin favorites locations
        if not items:
            homes = []
            for h in (os.path.expanduser("~"), "/home/deck"):
                if h and h not in homes:
                    homes.append(h)
            candidates = []
            for home in homes:
                for name in ("decky-chromium", "decky-chrome", "DeckWebBrowser"):
                    candidates.append(os.path.join(home, "homebrew", "settings", name, "favorites.json"))
                candidates.append(os.path.join(home, ".config", "decky-chromium", "favorites.json"))
            for p in candidates:
                items.extend(self._read_favorites_file(p))
                if items:
                    break

        # 3) fallback to legacy speeddial.json
        if not items:
            p = self._speed_dial_file()
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, list):
                        items = data
                except Exception:
                    pass

        # de-dupe by url
        seen = set()
        out = []
        for it in items:
            if not isinstance(it, dict):
                continue
            u = (it.get("url") or "").strip()
            if not u or u in seen:
                continue
            seen.add(u)
            out.append({"title": (it.get("title") or u).strip(), "url": u})
        return out

    def _save_speed_dial(self, items):
        p = self._speed_dial_file()
        with open(p, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)

    def _dws(self, action, **payload):
        body = json.dumps({"action": action, **payload}).encode("utf-8")
        req = urllib.request.Request(
            DWS_API,
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _dws_available(self):
        last_err = None
        for url in (DWS_HEALTH_URL, DWS_API.replace("/api", "/health"), DWS_BASE_URL + "/"):
            try:
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if 200 <= resp.status < 500:
                        return True, None
            except Exception as e:
                last_err = str(e)
                continue
        # one more quick retry after a moment (handles restart races)
        try:
            import time
            time.sleep(1)
            req = urllib.request.Request(DWS_HEALTH_URL)
            with urllib.request.urlopen(req, timeout=2) as resp:
                return resp.status == 200, None
        except Exception as e:
            last_err = str(e)
            decky_plugin.logger.error(f"DWS health check failed: {e}")
            return False, last_err

    def _build_favorites_payload(self):
        items = self._load_speed_dial()
        out = []
        for item in items:
            if not isinstance(item, dict):
                continue
            url = (item.get("url") or "").strip()
            if not url:
                continue
            title = (item.get("title") or url).strip()
            thumb_name = self._thumb_name_for_url(url)
            # prefer thumb in plugin thumbs dir; also check site thumbs dir
            plugin_thumb = os.path.join(self._thumb_dir(), thumb_name)
            site_thumb = os.path.join(self._site_dir(), "thumbs", thumb_name)
            has_thumb = os.path.exists(plugin_thumb) or os.path.exists(site_thumb)
            out.append({
                "title": title,
                "url": url,
                "thumb": f"./thumbs/{thumb_name}" if has_thumb else "",
            })
        # Include default Google with bundled asset if not already present
        seen = { (it.get("url") or "").rstrip("/") for it in out }
        if "https://www.google.com" not in seen:
            out.insert(0, {
                "title": "Google",
                "url": "https://www.google.com",
                "thumb": "./assets/site/google.jpg",
            })
        return {"items": out}

    def _sync_site(self):
        """Install/update the static speed dial site into decky-web-server."""
        available, _err = self._dws_available()
        if not available:
            decky_plugin.logger.warning("Decky Web Server not available; skipping speed dial sync")
            return {"success": False, "error": "decky-web-server not available"}

        plugin_dir = decky_plugin.DECKY_PLUGIN_DIR
        speeddial_dir = os.path.join(plugin_dir, "speeddial")
        assets_dir = os.path.join(plugin_dir, "assets")

        try:
            self._dws("create_site", site=SITE_NAME)
        except Exception as e:
            decky_plugin.logger.error(f"Failed to create site: {e}")
            return {"success": False, "error": str(e)}

        files = []
        # Static site files
        for name in ("speeddial.html", "speeddial.css", "speeddial.js"):
            path = os.path.join(speeddial_dir, name)
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                # serve as index.html too
                files.append({"path": name, "content": content})
                if name == "speeddial.html":
                    files.append({"path": "index.html", "content": content})

        # Favorites data
        fav_payload = self._build_favorites_payload()
        files.append({"path": "favorites.json", "content": json.dumps(fav_payload, indent=2)})

        # Default asset(s)
        google_jpg = os.path.join(assets_dir, "site", "google.jpg")
        if os.path.exists(google_jpg):
            with open(google_jpg, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            files.append({"path": "assets/site/google.jpg", "content": b64, "base64": True})

        # Thumbnails (from plugin thumb dir)
        thumb_dir = self._thumb_dir()
        if os.path.isdir(thumb_dir):
            for fn in sorted(os.listdir(thumb_dir)):
                full = os.path.join(thumb_dir, fn)
                if not os.path.isfile(full):
                    continue
                with open(full, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("ascii")
                files.append({"path": f"thumbs/{fn}", "content": b64, "base64": True})

        written = 0
        last_error = None
        for item in files:
            try:
                payload = {
                    "action": "write_file",
                    "site": SITE_NAME,
                    "path": item["path"],
                    "content": item.get("content", ""),
                }
                if item.get("base64"):
                    payload["base64"] = True
                body = json.dumps(payload).encode("utf-8")
                req = urllib.request.Request(DWS_API, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    json.loads(resp.read().decode("utf-8"))
                written += 1
            except Exception as e:
                last_error = str(e)
                decky_plugin.logger.error(f"Failed to write {item.get('path')}: {e}")

        if written == 0 and last_error:
            return {"success": False, "error": last_error}
        decky_plugin.logger.info(f"Speed dial site synced to decky-web-server: {written} files")
        return {"success": True, "url": f"{DWS_BASE_URL}/{SITE_NAME}/", "count": written, "error": last_error}

    async def _main(self):
        decky_plugin.logger.info("Starting Decky Speed Dial (using decky-web-server)")
        try:
            for name, manager in settingManagers.items():
                manager.read()
        except Exception as e:
            decky_plugin.logger.error(f"Failed to load settings: {e}")
        # Sync site (retry a bit in case web-server is still starting)
        for attempt in range(5):
            try:
                res = await asyncio.to_thread(self._sync_site)
                if res.get("success"):
                    break
            except Exception as e:
                decky_plugin.logger.error(f"Speed dial sync attempt failed: {e}")
            await asyncio.sleep(2)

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
        try:
            await asyncio.to_thread(self._sync_site)
        except Exception:
            pass
        return {"success": True, "items": items}

    async def remove_speed_dial(self, url=""):
        url = (url or "").strip()
        items = self._load_speed_dial()
        items = [i for i in items if not (isinstance(i, dict) and i.get("url") == url)]
        self._save_speed_dial(items)
        try:
            await asyncio.to_thread(self._sync_site)
        except Exception:
            pass
        return {"success": True, "items": items}

    async def get_speed_dial_url(self):
        try:
            await asyncio.to_thread(self._sync_site)
        except Exception:
            pass
        return {"success": True, "url": f"{DWS_BASE_URL}/{SITE_NAME}/"}

    async def sync_site(self):
        return await asyncio.to_thread(self._sync_site)

    async def save_favorite_thumbnail(self, url="", name=""):
        try:
            if not url:
                return {"success": False, "error": "missing url"}
            import urllib.request as _ur, ssl
            thumb_name = self._thumb_name_for_url(url)
            thumb_path = os.path.join(self._thumb_dir(), thumb_name)
            shot_url = "https://image.thum.io/get/width/640/crop/360/noanimate/" + url
            req = _ur.Request(shot_url, headers={"User-Agent": "decky-speeddial"})

            def _dl():
                try:
                    with _ur.urlopen(req, timeout=30) as resp:
                        data = resp.read()
                except Exception:
                    ctx = ssl.create_default_context()
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                    with _ur.urlopen(req, timeout=30, context=ctx) as resp:
                        data = resp.read()
                if not data:
                    raise Exception("empty response")
                with open(thumb_path, "wb") as f:
                    f.write(data)
                return data

            data = await asyncio.to_thread(_dl)
            # also push to web-server site
            try:
                b64 = base64.b64encode(data).decode("ascii")
                await asyncio.to_thread(self._dws, "write_file", site=SITE_NAME, path=f"thumbs/{thumb_name}", content=b64, base64=True)
                # refresh favorites.json to include thumb
                fav_payload = self._build_favorites_payload()
                await asyncio.to_thread(self._dws, "write_file", site=SITE_NAME, path="favorites.json", content=json.dumps(fav_payload, indent=2))
            except Exception as e:
                decky_plugin.logger.error(f"Failed to push thumbnail to web server: {e}")
            return {"success": True, "path": thumb_path, "name": thumb_name, "url": f"./thumbs/{thumb_name}", "size": len(data)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_status(self):
        available, err = await asyncio.to_thread(self._dws_available)
        return {
            "success": True,
            "active": available,
            "url": f"{DWS_BASE_URL}/{SITE_NAME}/",
            "web_server": DWS_BASE_URL,
            "site": SITE_NAME,
            "error": err,
            "version": self._local_version(),
        }

    def _local_version(self):
        try:
            pkg_path = os.path.join(os.path.dirname(__file__), "package.json")
            if os.path.exists(pkg_path):
                with open(pkg_path, "r", encoding="utf-8") as f:
                    return json.load(f).get("version", "0.0.0")
        except Exception:
            pass
        return "0.0.0"

    def _version_tuple(self, v):
        import re
        parts = re.findall(r"\d+", str(v or ""))
        return tuple(int(p) for p in parts) or (0,)

    async def check_update(self):
        try:
            import urllib.request, ssl
            url = "https://api.github.com/repos/binarygeek119/decky-speeddial/releases/latest"
            req = urllib.request.Request(url, headers={"User-Agent": "decky-speeddial", "Accept": "application/vnd.github+json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            tag = (data.get("tag_name") or "").strip()
            latest = tag.lstrip("v")
            current = self._local_version()
            asset_url = None
            for a in (data.get("assets") or []):
                name = a.get("name", "")
                if name.endswith(".zip"):
                    asset_url = a.get("browser_download_url")
                    break
            return {
                "success": True,
                "current": current,
                "latest": latest,
                "tag": tag,
                "update_available": self._version_tuple(latest) > self._version_tuple(current),
                "asset_url": asset_url,
            }
        except Exception as e:
            return {"success": False, "error": str(e), "current": self._local_version()}

    async def do_update(self):
        try:
            import urllib.request, ssl, tempfile, zipfile, shutil, subprocess
            info = await self.check_update()
            if not info.get("success"):
                return info
            if not info.get("update_available"):
                return {"success": True, "updated": False, "message": "Already up to date", **info}
            asset_url = info.get("asset_url")
            if not asset_url:
                return {"success": False, "error": "No release asset found", **info}
            tmp = tempfile.mkdtemp(prefix="decky-speeddial-update-")
            zip_path = os.path.join(tmp, "update.zip")
            req = urllib.request.Request(asset_url, headers={"User-Agent": "decky-speeddial"})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = resp.read()
            except Exception:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                    data = resp.read()
            with open(zip_path, "wb") as f:
                f.write(data)
            extract_dir = os.path.join(tmp, "extract")
            os.makedirs(extract_dir, exist_ok=True)
            with zipfile.ZipFile(zip_path, "r") as z:
                z.extractall(extract_dir)
            src_root = None
            for root, dirs, files in os.walk(extract_dir):
                if "plugin.json" in files and "main.py" in files:
                    src_root = root
                    break
            if not src_root:
                return {"success": False, "error": "Could not find plugin files in update package"}
            plugin_dir = os.path.dirname(__file__)
            for name in os.listdir(src_root):
                s = os.path.join(src_root, name)
                d = os.path.join(plugin_dir, name)
                if os.path.isdir(s):
                    if os.path.exists(d):
                        shutil.rmtree(d)
                    shutil.copytree(s, d)
                else:
                    shutil.copy2(s, d)
            restarted = False
            try:
                subprocess.Popen(["systemctl", "restart", "plugin_loader.service"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                restarted = True
            except Exception as e:
                decky_plugin.logger.warning(f"Update installed but restart failed: {e}")
            return {"success": True, "updated": True, "restarted": restarted, "version": info.get("latest")}
        except Exception as e:
            decky_plugin.logger.error(f"Update failed: {e}")
            return {"success": False, "error": str(e)}
