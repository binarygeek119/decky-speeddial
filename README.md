# Decky Speed Dial

A standalone Decky plugin that serves a Steam Deck-friendly speed dial page for your browser favorites.

Extracted from [decky-chromium](https://github.com/binarygeek119/decky-chromium) so it can be developed and installed on its own.

## What it does

- Runs a small local web server (default: `http://localhost/speeddial.html`) that renders a speed dial page.
- Reads favorites from Decky plugin settings (`favorites.json`) and displays them as cards.
- Supports thumbnail refresh for saved sites.
- Installs/enables a `decky-speeddial.service` systemd unit on the device so the page stays available.

## Project structure

- `main.py` – Decky plugin backend (service setup, favorites/thumbnail RPC methods).
- `speeddial/` – Static speed dial site (`speeddial.html`, `speeddial.css`, `speeddial.js`) and `server.py`.
- `src/` – Minimal Decky frontend (status/URL panel).
- `plugin.json`, `package.json` – Plugin metadata.

## Development

```bash
pnpm install
pnpm run build
```

## Notes

- The server looks for favorites in its own Decky settings directory first, then falls back to known `decky-chromium` locations for compatibility.
- Default port is `80` (override with `SPEEDDIAL_PORT`).
