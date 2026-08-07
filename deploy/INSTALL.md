# Running the scraper on an Ubuntu VPS

GitHub disabled the Actions workflow after a week. That was foreseeable: the
Actions terms forbid "any other activity unrelated to the production, testing,
deployment, or publication of the software project," and a Playwright scrape
running 48 times a day is exactly that. A VPS is the right home for this.

Tested target: 2 vCPU, 8 GB RAM, Ubuntu 22.04 or newer.

## 1. Install what the scraper needs

```sh
sudo apt update
sudo apt install -y python3 python3-venv git
```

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
ExecStart=/home/USER/botvolunteers/deploy/run.sh
TimeoutStartSec=45min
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

Actions is no longer available to deploy the site, so GitHub Pages has to
serve from a branch instead. `deploy/run.sh` force-pushes the built `site/`
directory to an orphan `gh-pages` branch, which keeps it at exactly one commit
no matter how many years it runs.

One-time setup:

1. On the VPS, `ssh-keygen -t ed25519 -C "vps deploy"` and copy the `.pub` file
2. GitHub → repo → Settings → Deploy keys → Add, paste it, tick **Allow write access**
3. Set the repo's remote to SSH: `git remote set-url origin git@github.com:BrandonMarias/botvolunteers.git`
4. GitHub → Settings → Pages → Source: **Deploy from a branch** → `gh-pages` / `(root)`

A deploy key is scoped to this one repository and cannot touch anything else in
the account, which a personal access token cannot say.
