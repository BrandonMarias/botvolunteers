# Running the scraper on an Ubuntu VPS

GitHub disabled the Actions workflow after a week. That was foreseeable: the
Actions terms forbid "any other activity unrelated to the production, testing,
deployment, or publication of the software project," and a Playwright scrape
running 48 times a day is exactly that. A VPS is the right home for this.

Tested target: 2 vCPU, 8 GB RAM, Ubuntu 22.04 or newer.

## 1. Install what the scraper needs

```sh
sudo apt update
sudo apt install -y python3 python3-venv git nodejs npm
```

Node is only there to run `wrangler`, the tool that uploads the finished site
to Cloudflare Pages.

Clone and set up an isolated Python environment, so this never fights with
anything else on the box:

```sh
git clone https://github.com/BrandonMarias/botvolunteers.git
cd botvolunteers
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Chromium needs a set of system libraries. That part needs root; the browser
download itself does not:

```sh
sudo .venv/bin/playwright install-deps chromium
.venv/bin/playwright install chromium
```

Budget roughly 1 GB of disk: ~170 MB for Chromium, the rest for its libraries.

## 2. Check it works

```sh
.venv/bin/python find_days.py --sync-links --concurrency 6 --months 2
```

**Use `--concurrency 6`, not 10.** Rendering calendars is CPU-bound and you
have 2 cores. Pushing higher will not go faster, it just makes each page slower
and raises the odds Google starts refusing requests. Expect 8-14 minutes, which
is irrelevant against a 2-hour cycle. RAM is not your constraint: 6 headless
contexts peak under 1 GB and you have 8.

`--months 2` instead of 3 because nobody books conversation practice three
months out, and it cuts the work by a third.

## 3. Run it on a schedule

systemd rather than cron: it logs properly, it will not silently break over a
missing PATH, and `Persistent=true` catches up a run the box slept through.

Both files assume the repo is at `/home/USER/botvolunteers`. Replace `USER`
throughout with your actual username — the timer must run as the same user that
downloaded Chromium, or it will not find the browser.

`/etc/systemd/system/volunteers.service`:

```ini
[Unit]
Description=Check English Chat volunteer availability
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=USER
WorkingDirectory=/home/USER/botvolunteers
EnvironmentFile=/etc/volunteers.env
ExecStart=/home/USER/botvolunteers/deploy/run.sh
TimeoutStartSec=45min
```

`/etc/volunteers.env` holds the Cloudflare credentials. Keep it out of the
repository and readable only by root:

```sh
sudo tee /etc/volunteers.env >/dev/null <<'EOF'
CLOUDFLARE_API_TOKEN=...
CLOUDFLARE_ACCOUNT_ID=...
EOF
sudo chmod 600 /etc/volunteers.env
```

`/etc/systemd/system/volunteers.timer`:

```ini
[Unit]
Description=Check volunteer availability every 2 hours

[Timer]
OnCalendar=*-*-* 00/2:07:00
Persistent=true
RandomizedDelaySec=180

[Install]
WantedBy=timers.target
```

`00/2:07:00` means every two hours at 7 minutes past, and the randomized delay
spreads the start a little so the center's calendars are not hit at an exactly
predictable instant.

Enable it:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now volunteers.timer
```

## 4. Watch it

```sh
systemctl list-timers volunteers.timer   # when it runs next
journalctl -u volunteers.service -n 50   # what the last run did
journalctl -u volunteers.service -f      # follow a run live
```

## Publishing

The site goes to **Cloudflare Pages**, not GitHub.

Two reasons. The site stays up on Cloudflare's CDN whether or not this VPS is
running, so a dead scraper only means stale data, never a dead page — and the
page says so on its own. And Cloudflare already runs this domain's DNS, so the
custom domain and its certificate are handled in the same place, which the
GitHub Pages route never managed to do.

GitHub is left holding the source code only. It is no longer in the path of the
site working.

### One-time setup

**1. Create the Pages project**

Cloudflare dashboard → Workers & Pages → Create → Pages → **Upload assets**.
Name it `volunteers`. Upload anything to create it; the first real deploy will
replace it.

**2. Create an API token**

My Profile → API Tokens → Create Token → **Edit Cloudflare Workers** template,
or a custom token with `Account / Cloudflare Pages / Edit`.

Copy the token and your Account ID (shown on the dashboard sidebar) into
`/etc/volunteers.env` as described above.

**3. Point the domain at it**

Pages project → Custom domains → Set up a domain → `volunteers.brandonmarias.dev`.

Cloudflare issues the certificate itself, usually within minutes. Remove the
old DNS record pointing at GitHub Pages first, and leave the record Cloudflare
creates **proxied** — unlike GitHub, Cloudflare Pages expects to sit behind its
own proxy, which is what broke the earlier setup.

**4. Retire the GitHub side**

In the repo: Settings → Pages → Source → **None**, and delete the custom domain
there so the two are not fighting over the same hostname.
