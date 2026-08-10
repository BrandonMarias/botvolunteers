# Serving the data from the VPS

The page stays on GitHub Pages. Instead of reading a `data.json` deployed
alongside it, it fetches from an API on the VPS, so a finished scrape is live
immediately with no publishing step.

## The one constraint that decides the setup

GitHub Pages serves the page over **HTTPS**. A browser refuses to let an HTTPS
page fetch from a plain HTTP address — it is blocked as mixed content, silently
from the user's point of view. So the API must be reachable over HTTPS with a
valid certificate.

On a VPS that just means a reverse proxy in front of the API. Caddy does it
with two lines and renews the certificate on its own; no tunnel is involved,
because a tunnel solves the problem of a machine with no public IP, and this
machine has one.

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

`--host 127.0.0.1` is deliberate: uvicorn listens only on the machine itself,
and Caddy is the only thing that can reach it. Binding uvicorn to `0.0.0.0`
would put it on the public internet unencrypted, next to the properly
configured one.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now volunteers-api
curl localhost:8000/health
```

## 3. Put HTTPS in front of it

Install Caddy:

```sh
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

Replace `/etc/caddy/Caddyfile` with:

```
api.brandonmarias.dev {
    reverse_proxy localhost:8000
}
```

That is the whole configuration. Caddy obtains the certificate on first start
and renews it thereafter.

```sh
sudo systemctl reload caddy
```

### DNS

Add an `A` record for `api.brandonmarias.dev` pointing at the VPS IP, and
**leave it grey-clouded (DNS only)**.

This is the same trap that cost days on the main domain. With Cloudflare's
proxy on, Caddy cannot complete the certificate challenge, because the request
never reaches the VPS. Grey cloud, certificate issues in seconds.

If the firewall is on, ports 80 and 443 have to be open — 80 is not optional,
it is how the certificate gets issued:

```sh
sudo ufw allow 80,443/tcp
```

Check from anywhere:

```sh
curl https://api.brandonmarias.dev/health
```

### If you would rather not expose the VPS IP

Grey-clouded DNS publishes the server's address. That is ordinary and fine for
this. The alternative is Cloudflare Tunnel, which keeps the IP private and
needs no open ports, at the cost of another moving part. It is a reasonable
choice for a machine without a public IP; on a VPS it is optional.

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
