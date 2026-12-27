# Decky Speed Dial

A standalone Decky plugin that provides a Steam Deck-friendly speed dial page for your browser favorites.

Extracted from [decky-chromium](https://github.com/binarygeek119/decky-chromium) and designed to use [decky-web-server](https://github.com/binarygeek119/decky-web-server) as its web server.

## How it works

- This plugin does **not** run its own web server.
- On load (and when favorites change), it syncs a static Speed Dial site into `decky-web-server` as the `speeddial` site.
- The page is served by `decky-web-server` at: `http://localhost:8888/speeddial/`
- Favorites are exported as `favorites.json` and thumbnails/assets are copied into the site.

## Dependencies

- [decky-web-server](https://github.com/binarygeek119/decky-web-server) (required to serve the site)

## What it does

- Reads favorites from Decky plugin settings (`favorites.json`) and displays them as cards.
- Syncs the speed dial site (HTML/CSS/JS + `favorites.json` + thumbnails) into `decky-web-server`.
- Supports thumbnail refresh (saves thumbnail and updates the synced site).

## Project structure

- `main.py` – Decky plugin backend (syncs site to decky-web-server, favorites/thumbnail RPC methods).
- `speeddial/` – Static speed dial site source (`speeddial.html`, `speeddial.css`, `speeddial.js`).
- `src/` – Minimal Decky frontend (status/URL/sync panel).
- `plugin.json`, `package.json` – Plugin metadata.

## Development

```bash
pnpm install
pnpm run build
```

## Notes

- The plugin looks for favorites in its own Decky settings directory first, then falls back to known `decky-chromium` favorites locations for compatibility.
- The "Grab new screenshot" action in the page saves the thumbnail via the `decky-web-server` local API (same-origin) and updates `favorites.json`.
