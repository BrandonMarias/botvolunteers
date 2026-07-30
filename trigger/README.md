# Cron trigger

GitHub's `schedule` event does not fire for this repository. Across five
consecutive slots on an uncongested minute (`13,43`), with GitHub Actions
reporting operational and no auto-disable notice, zero scheduled runs
started. This Worker replaces GitHub's clock with Cloudflare's.

Nothing else moves: the scrape still runs on GitHub Actions, the site is still
served by GitHub Pages. Only the thing that decides *when* lives here.

The `schedule:` block stays in `publish.yml` as a free fallback, in case
GitHub's scheduler starts working later.

## Setup

### 1. Create the token

GitHub → Settings → Developer settings → Personal access tokens →
**Fine-grained tokens** → Generate new token.

- Repository access: **Only select repositories** → `botvolunteers`
- Permissions → Repository permissions → **Actions: Read and write**
- Expiration: up to 1 year

That is the only permission needed. The token cannot read your other repos,
cannot push code, and cannot touch your account.

Copy it now — GitHub shows it once.

### 2. Deploy

```sh
npm install -g wrangler
wrangler login

cd trigger
wrangler secret put GITHUB_TOKEN    # paste the token
wrangler secret put TRIGGER_KEY     # any random string you invent
wrangler deploy
```

### 3. Verify without waiting for the cron

```sh
curl "https://botvolunteers-trigger.<your-subdomain>.workers.dev/?key=<TRIGGER_KEY>"
```

Prints `dispatched` on success. Then check the repo's Actions tab: a new run
should appear within seconds, triggered by `workflow_dispatch`.

Anything other than `dispatched` means the token is wrong or lacks the Actions
permission — the response carries GitHub's own error message.

## When the token expires

The scrape silently stops and the board goes stale. The page says so on its own
(it flags data older than 90 minutes), so the failure is visible rather than
silent, but nothing recovers by itself.

Set a calendar reminder for a week before the expiry date. To rotate:

```sh
cd trigger
wrangler secret put GITHUB_TOKEN
```

No redeploy needed.

## Watching it

```sh
wrangler tail
```

Logs `dispatched` every 30 minutes, or the exact GitHub error if it fails.
