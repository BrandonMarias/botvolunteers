# Serving the data from the VPS

The page stays on GitHub Pages. Instead of reading a `data.json` deployed
alongside it, it fetches from an API on the VPS, so a finished scrape is live
immediately with no publishing step.

## The one constraint that decides the setup

GitHub Pages serves the page over **HTTPS**. A browser refuses to let an HTTPS
page fetch from a plain HTTP address — it is blocked as mixed content, silently
from the user's point of view. So the API must be reachable over HTTPS with a
valid certificate.

Cloudflare Tunnel handles that with no open ports and no certificate to renew,
and it is already installed. This is what a tunnel is actually for: exposing
one live service, not hosting a static page.

## 1. Install

The API lives in the same virtualenv as the scraper:

```sh
cd ~/botvolunteers
git pull
.venv/bin/pip install -r requirements.txt
```

## 2. Run it as a service

`/etc/systemd/system/volunteers-api.service` — replace `USER` with your
username:

```ini
[Unit]
Description=English Chat availability API
After=network-online.target
Wants=network-online.target

[Service]
User=USER
WorkingDirectory=/home/USER/botvolunteers
Environment=VOLUNTEERS_DATA=/home/USER/botvolunteers/site/data.json
Environment=VOLUNTEERS_ORIGINS=https://volunteers.brandonmarias.dev,https://brandonmarias.github.io
ExecStart=/home/USER/botvolunteers/.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

`--host 127.0.0.1` is deliberate: the API listens only on the machine itself
and reaches the world through the tunnel. Nothing is exposed directly.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now volunteers-api
curl localhost:8000/health
```

## 3. Publish it through the tunnel

Add an ingress rule to your `cloudflared` config, above the catch-all:

```yaml
ingress:
  - hostname: api.brandonmarias.dev
    service: http://localhost:8000
  - service: http_status:404
```

Then point the hostname at the tunnel and restart it:

```sh
cloudflared tunnel route dns <TUNNEL_NAME> api.brandonmarias.dev
sudo systemctl restart cloudflared
```

Check it from anywhere:

```sh
curl https://api.brandonmarias.dev/health
```

## 4. Point the page at it

In `site/index.html`, `DATA_URL` becomes the API address. Then push, and
GitHub Pages serves the updated page.

`VOLUNTEERS_ORIGINS` must list exactly the sites allowed to read the API from a
browser. Anything not listed is refused by the browser itself. If the board
ever loads empty with a console error mentioning CORS, that list is what to
check first.

## What breaks, and how

| If this dies | The page |
|---|---|
| The scraper | Keeps working, data ages, page says how old it is |
| The API or the VPS | Loads, shows "The board could not load", offers retry |
| GitHub Pages | Down — but it is a CDN, and it is the piece least likely to fail |

Compared to shipping `data.json` with the page, this trades a little
availability for freshness: the board is only as reachable as the VPS. The page
handles that honestly rather than showing a blank screen.

## Checking on it

```sh
curl -s https://api.brandonmarias.dev/health | python3 -m json.tool
journalctl -u volunteers-api -f
```

`age_minutes` in the health response is the number that matters. If it keeps
climbing past a few hundred, the scraper timer has stopped, not the API.
