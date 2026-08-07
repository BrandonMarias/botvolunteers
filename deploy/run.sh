#!/usr/bin/env bash
#
# One scrape-and-publish cycle. Run by volunteers.service every 2 hours.
#
# Publishes by force-pushing site/ to an orphan gh-pages branch, so the branch
# stays at exactly one commit however long this runs. Nothing here touches
# master, so a bad run can never damage the source.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

PY="$REPO/.venv/bin/python"
BRANCH="gh-pages"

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

# Publish from a scratch worktree so the checkout above is left untouched.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

cp -r site/. "$WORK/"
cd "$WORK"
git init --quiet
git checkout --quiet -b "$BRANCH"
# Pages serves the branch as-is; without this Jekyll would ignore files that
# start with an underscore.
touch .nojekyll
git add -A
git -c user.name="volunteers-bot" -c user.email="bot@localhost" \
    commit --quiet -m "Availability as of $(date -Is)"
git push --quiet --force "$REPO" "$BRANCH:$BRANCH"

cd "$REPO"
git push --quiet --force origin "$BRANCH:$BRANCH"

echo "=== $(date -Is) published ==="
