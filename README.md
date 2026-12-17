# ZimaOS Dashboard

A modern, read-only dashboard interface for **ZimaOS**, styled in graphite and ember orange.
It runs as a normal ZimaOS app and gets its own tile on the ZimaOS desktop.

![ZimaOS Dashboard on desktop](docs/desktop.png)

<p align="center"><img src="docs/mobile.png" alt="ZimaOS Dashboard on a phone" width="300"></p>

<sub>Screenshots taken from a ZimaBoard 2 (Intel N150, 8 GB) running ZimaOS 1.8.1.</sub>

## What it shows

- **Storage**: used and free space on `/DATA`, as a ring
- **CPU**: live usage graph, temperature, model and core count
- **Memory**: in use vs cache, plus load average
- **Network**: live download and upload speed with graphs
- **Apps**: every installed ZimaOS app with its icon, port and status (Running or Stopped). Click a tile to open the app.

Everything refreshes every 2 seconds.

## Safe by design

- Every host folder is mounted **read-only** (`/proc`, `/sys`, `/DATA`, `/var/lib/casaos/apps`).
- No Docker socket access and no ZimaOS login token.
- Only GET requests are served. The app cannot start, stop or change anything.
- Uninstalling it from ZimaOS removes it completely.

An app is shown as *Running* when its web port answers on the host.

## Install on ZimaOS

1. In ZimaOS, open **App Store → Custom install** (the `+` next to Apps) and choose **Import**.
2. Paste the contents of [`docker-compose.yml`](docker-compose.yml) and install.
3. Open the **ZimaOS Dashboard** tile, or go to `http://<your-zima-ip>:8890`.

Port 8890 is used because the app runs in host network mode. If it's taken, change `PORT` in the compose file.

## Run without ZimaOS

```bash
docker build -t zimaos-dashboard .
docker run -d --network host \
  -v /proc:/host/proc:ro -v /sys:/host/sys:ro \
  -v /DATA:/host/DATA:ro -v /var/lib/casaos/apps:/host/apps:ro \
  zimaos-dashboard
```

The stdlib-only Python server (`app.py`) needs no dependencies.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Small Python HTTP server: `/`, `/api/stats`, `/icon.svg` |
| `page.html` | The dashboard page (HTML, CSS and JS) |
| `icon.svg` | App icon used on the ZimaOS desktop |
| `docker-compose.yml` | ZimaOS install file |
| `Dockerfile` | Image build (published to GHCR by GitHub Actions) |
