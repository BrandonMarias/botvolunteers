# Serving the data from the VPS

The page stays on GitHub Pages. Instead of reading a `data.json` deployed
alongside it, it fetches from an API on the VPS, so a finished scrape is live
immediately with no publishing step.

## The one constraint that decides the setup

GitHub Pages serves the page over **HTTPS**. A browser refuses to let an HTTPS
page fetch from a plain HTTP address — it is blocked as mixed content, silently
from the user's point of view. So the API must be reachable over HTTPS with a
valid certificate.

On a VPS that just means a reverse proxy in front of the API — nginx with
certbot, alongside whatever else the box already serves. No tunnel is involved:
a tunnel solves the problem of a machine with no public IP, and this machine
has one.

The API lives at `https://volunteersapi.brandonmarias.dev`.

## 1. Install

The API lives in the same virtualenv as the scraper:

```sh
cd ~/botvolunteers
git pull
.venv/bin/pip install -r requirements.txt
```

## 2. Run it as a service

`/etc/systemd/system/volunteers-api.service`, assuming the dedicated
`volunteers` user from `INSTALL.md`:

```ini
[Unit]
Description=English Chat availability API
After=network-online.target
Wants=network-online.target

[Service]
User=volunteers
WorkingDirectory=/home/volunteers/botvolunteers
Environment=VOLUNTEERS_DATA=/home/volunteers/botvolunteers/site/data.json
Environment=VOLUNTEERS_ORIGINS=https://volunteers.brandonmarias.dev,https://brandonmarias.github.io
ExecStart=/home/volunteers/botvolunteers/.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

`--host 127.0.0.1` is deliberate: uvicorn listens only on the machine itself,
and nginx is the only thing that can reach it. Binding uvicorn to `0.0.0.0`
would put it on the public internet unencrypted, next to the properly
configured one.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now volunteers-api
curl localhost:8000/health
```

## 3. Put nginx in front of it

`/etc/nginx/sites-available/volunteersapi`:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name volunteersapi.brandonmarias.dev;

    # The payload is JSON and the audience is on phones. It compresses about
    # 4.5x, which is worth having when 200 people check it several times a day.
    gzip on;
    gzip_types application/json;
    gzip_min_length 512;
    gzip_proxied any;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 30s;
    }
}
```

**Do not add CORS headers here.** FastAPI already sends them, and a browser
rejects a response carrying two `Access-Control-Allow-Origin` headers — the
board would fail to load with an error that looks like CORS is missing when in
fact it is duplicated. If CORS ever needs changing, it changes in
`VOLUNTEERS_ORIGINS`, never in nginx.

```sh
sudo ln -s /etc/nginx/sites-available/volunteersapi /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### DNS, then the certificate

Add an `A` record for `volunteersapi.brandonmarias.dev` pointing at the VPS IP,
and **leave it grey-clouded (DNS only)**.

Same trap as the main domain: with Cloudflare's proxy on, certbot cannot
complete the HTTP-01 challenge because the request never reaches the VPS.

```sh
sudo certbot --nginx -d volunteersapi.brandonmarias.dev
```

Certbot rewrites the server block with the TLS configuration and installs the
renewal timer. Port 80 must stay open afterwards — that is how renewal works.

Check from somewhere that is not the VPS:

```sh
curl https://volunteersapi.brandonmarias.dev/health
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
curl -s https://volunteersapi.brandonmarias.dev/health | python3 -m json.tool
journalctl -u volunteers-api -f
```

`age_minutes` in the health response is the number that matters. If it keeps
climbing past a few hundred, the scraper timer has stopped, not the API.
