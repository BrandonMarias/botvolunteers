#!/usr/bin/env bash
#
# One scrape-and-publish cycle. Run by volunteers.service every 2 hours.
#
# Publishes to Cloudflare Pages. GitHub is left holding the source only: it is
# not in the path of the site working, which after Actions was disabled and the
# custom domain certificate never issued is where it belongs. Cloudflare
# already runs this domain's DNS, so the certificate is handled there too.
#
# Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in the environment;
# volunteers.service reads them from /etc/volunteers.env.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

PY="$REPO/.venv/bin/python"
PAGES_PROJECT="${PAGES_PROJECT:-volunteers}"

echo "=== $(date -Is) starting ==="

# Pick up any code changes, but never clobber local work silently.
git fetch --quiet origin master
git checkout --quiet master
git merge --quiet --ff-only origin/master || echo "[!] master has diverged, running existing code"

"$PY" find_days.py --sync-links --concurrency 6 --months 2

# The scrape writes site/data.json. If it is missing or unreadable the run
# failed in a way the script did not report, and publishing would replace a
# working board with a broken one.
"$PY" - <<'PY'
import json, sys
try:
    with open("site/data.json", encoding="utf-8") as f:
        d = json.load(f)
except Exception as e:
    sys.exit(f"data.json unreadable ({e}) - not publishing.")

total, errors = d["total_volunteers"], d["errors"]
print(f"{total} calendars checked, {errors} errored, "
      f"{d['with_availability']} with availability")

if total == 0:
    sys.exit("no volunteers in the roster - not publishing.")

# A handful of timeouts is normal. Half the board failing means something
# changed upstream; keep the last good deploy live rather than publishing a
# falsely empty board.
if errors > total / 2:
    sys.exit(f"{errors}/{total} calendars failed - not publishing.")
PY

: "${CLOUDFLARE_API_TOKEN:?not set - see deploy/INSTALL.md}"
: "${CLOUDFLARE_ACCOUNT_ID:?not set - see deploy/INSTALL.md}"

npx --yes wrangler@latest pages deploy site \
    --project-name "$PAGES_PROJECT" \
    --branch main \
    --commit-dirty=true

echo "=== $(date -Is) published ==="
