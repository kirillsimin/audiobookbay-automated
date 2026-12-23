# AudiobookBay Automated

> Forked from [JamesRy96/audiobookbay-automated](https://github.com/JamesRy96/audiobookbay-automated) (archived).

A small self-hosted web app for searching AudioBookBay and sending a result straight to your torrent client. Downloads are filed into a per-book folder, so a library app such as Audiobookshelf can pick them up.

- Search AudioBookBay and browse results with cover, format, bitrate and size
- One click sends the magnet link to **qBittorrent**, **Transmission** or **Deluge** (Web UI)
- A Status page shows download progress, filtered to this app's category on qBittorrent and Deluge (Transmission shows all torrents)
- Dark theme that works on desktop and mobile

Compared with the original, this fork has a redesigned interface, a mobile layout, a search box that keeps your query after results load, and a few small fixes.

## Running with Docker

```bash
docker build -t audiobookbay-automated .
docker run -d --name audiobookbay-automated \
  -p 5078:5078 \
  --env-file .env \
  audiobookbay-automated
```

Then open `http://<your-server>:5078`.

### Docker Compose (e.g. a TrueNAS custom app)

```yaml
services:
  audiobookbay:
    build: /path/to/audiobookbay-automated
    pull_policy: build          # rebuild on each deploy so new requirements get installed
    env_file:
      - /path/to/audiobookbay-automated/.env
    ports:
      - '5078:5078'
    restart: unless-stopped
```

Set `DL_URL` to the torrent client's LAN address (e.g. `http://192.168.1.10:8080`), not a container name: apps on TrueNAS and other compose projects don't share a Docker network by default.

After a `git pull`, redeploy so the image is rebuilt. After editing only `.env`, recreate the container (a plain restart keeps the old values).

## Running locally

```bash
cd app
pip install -r requirements.txt
python app.py
```

`app.py` reads a `.env` file from `app/` or the repo root. See `.env.example` for a template.

## Configuration

Set these as environment variables or in a `.env` file. `.env` is ignored by git: never commit it.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DOWNLOAD_CLIENT` | yes | | `qbittorrent`, `transmission` or `delugeweb` |
| `DL_URL` | yes* | | Full client URL, e.g. `http://192.168.1.10:8080` |
| `DL_SCHEME` / `DL_HOST` / `DL_PORT` | yes* | `http` | Use these instead of `DL_URL` if you prefer |
| `DL_USERNAME` | | | Client username (not used by Deluge) |
| `DL_PASSWORD` | | | Client password |
| `DL_CATEGORY` | | `Audiobookbay-Audiobooks` | Category (qBittorrent) or label (Deluge) used for new downloads and for the Status page |
| `SAVE_PATH_BASE` | yes | | Folder as the torrent client sees it (inside its container, if it runs in one). Each book is saved to `<SAVE_PATH_BASE>/<title>` |
| `ABB_HOSTNAME` | | `audiobookbay.lu` | AudioBookBay mirror to search |
| `ABB_PROXY_HOST` / `ABB_PROXY_PORT` / `ABB_PROXY_USER` / `ABB_PROXY_PASS` | | port `1080` | Proxy for AudioBookBay requests only (SOCKS5 by default, set `ABB_PROXY_SCHEME` to change). Use it if your ISP blocks the site |
| `ABB_PROXY` | | | Same, as one URL, e.g. `socks5h://user:pass@host:1080`. Overrides the fields above |
| `REQUEST_TIMEOUT` | | `15` | Seconds to wait for AudioBookBay before giving up |
| `PAGE_LIMIT` | | `5` | Number of result pages to fetch per search |
| `NAV_LINK_NAME` / `NAV_LINK_URL` | | | Optional extra link in the navbar, e.g. to your Audiobookshelf |

\* Set either `DL_URL` or `DL_HOST` and `DL_PORT`.

Copy `.env.example` to `.env` and fill it in.

## Troubleshooting

**Search fails with `ConnectTimeoutError` but the site opens in your browser.** Some ISPs or home IPs are blocked by AudioBookBay, and the browser is probably going through a VPN or relay. Check from the machine running the app with `curl -m 10 -I https://audiobookbay.lu/`. If that times out, set the `ABB_PROXY_*` variables to a SOCKS5 proxy, such as one from your VPN provider. Only AudioBookBay requests use it.

## Notes

The app has no login of its own. Run it only on a trusted network or behind a reverse proxy with authentication.

Only download content you have the right to download.

## License

MIT. See [LICENSE](LICENSE). Original work © 2026 JamesRy96.
