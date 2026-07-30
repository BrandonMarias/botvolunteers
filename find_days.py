"""
BotVolunter - Shows the available days for each volunteer.

Usage:
    python find_days.py             # Uses the cached links.txt, no window opens
    python find_days.py --refresh   # Opens a window to sign in and rebuild links.txt
    python find_days.py --months 2  # Check 2 months ahead (default: 3)
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime
from urllib.parse import parse_qs, urlparse
from playwright.async_api import async_playwright

SITES_URL = "https://sites.google.com/view/english-chat-student-center/Scheduling?authuser=0"
LINKS_FILE = "links.txt"
OUTPUT_FILE = "available.txt"
DATA_FILE = os.path.join("site", "data.json")
PROFILE_DIR = ".profile"          # Keeps the Google session between runs
MAX_CONCURRENT = 5
MONTHS = 3

MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December")
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday",
                 "Friday", "Saturday", "Sunday")

LINK_SELECTOR = """els => els
    .filter(e => e.href.includes('calendar.google.com') || e.href.includes('calendar.app.google'))
    .map(e => ({name: (e.innerText||e.textContent||'').trim(), url: e.href}))
    .filter(v => v.name.length > 0)
"""


# ---------- Links: cached file or fresh scrape ----------

def load_links():
    """Read the volunteers cached in links.txt. Returns [] if there is no file."""
    if not os.path.exists(LINKS_FILE):
        return []

    volunteers, seen = [], set()
    with open(LINKS_FILE, encoding="utf-8") as f:
        for line in f:
            name, sep, url = line.strip().partition("\t")
            if not sep or not url or url in seen:
                continue
            seen.add(url)
            volunteers.append({"name": name, "url": url})
    return volunteers


def save_links(volunteers):
    with open(LINKS_FILE, "w", encoding="utf-8") as f:
        for v in volunteers:
            f.write(f"{v['name']}\t{v['url']}\n")


def unwrap_safelink(url):
    """Recover the real calendar URL from an Outlook safelinks wrapper.

    A few roster entries were pasted from Outlook, which rewrites links through
    its redirector. Two reasons not to keep the wrapper: it sends students
    through a third-party redirect instead of straight to the calendar, and its
    tracking parameters carry the sending staff member's email address, which
    has no business in a public repository or on a public page.
    """
    if "safelinks.protection.outlook.com" not in url:
        return url
    try:
        real = parse_qs(urlparse(url).query).get("url", [None])[0]
        return real or url
    except ValueError:
        return url


async def collect_links(page):
    """Scroll the whole page and return the unique calendar links on it."""
    for _ in range(30):
        await page.evaluate("window.scrollBy(0, 800)")
        await page.wait_for_timeout(120)
    await page.wait_for_timeout(2000)

    seen, unique = set(), []
    for v in await page.eval_on_selector_all("a", LINK_SELECTOR):
        # Unwrap before deduping: the same calendar can appear both wrapped
        # and bare, and the wrappers differ from each other in tracking noise.
        url = unwrap_safelink(v["url"])
        if url not in seen:
            seen.add(url)
            unique.append({"name": v["name"], "url": url})
    return unique


async def sync_links(playwright, cached):
    """Re-read the volunteer list headlessly, with no Google session.

    The site turned out to be publicly readable, so the list can be refreshed
    on every run instead of relying on a snapshot that silently goes stale when
    the center adds or removes volunteers.

    Falls back to the cached list if the page is unreachable or returns
    implausibly few links, so one bad page load can never wipe the board.
    """
    try:
        browser = await playwright.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900},
                                        locale="en-US")
        page = await ctx.new_page()
        await page.goto(SITES_URL, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)

        if "accounts.google.com" in page.url or "signin" in page.url.lower():
            print("[!] The volunteer page now requires a sign in. Keeping the cached list.")
            print("    Run 'python find_days.py --refresh' locally to rebuild links.txt.")
            await browser.close()
            return cached, False

        found = await collect_links(page)
        await browser.close()
    except Exception as e:
        print(f"[!] Could not re-read the volunteer list ({type(e).__name__}). Keeping the cached list.")
        return cached, False

    if not found:
        print("[!] The volunteer page returned no links. Keeping the cached list.")
        return cached, False

    # A page that half-loaded is worse than a slightly old list.
    if cached and len(found) < len(cached) / 2:
        print(f"[!] Only {len(found)} links found vs {len(cached)} cached - looks like a "
              f"partial load. Keeping the cached list.")
        return cached, False

    old = {v["url"]: v["name"] for v in cached}
    new = {v["url"]: v["name"] for v in found}
    added = [new[u] for u in new if u not in old]
    removed = [old[u] for u in old if u not in new]

    if added or removed:
        print(f"[+] Volunteer list changed: {len(added)} added, {len(removed)} removed")
        for n in added:
            print(f"      + {n}")
        for n in removed:
            print(f"      - {n}")
    else:
        print(f"[*] Volunteer list unchanged ({len(found)} volunteers)")

    return found, bool(added or removed)


async def refresh_links(playwright):
    """Open a visible browser so the user can sign in and collect all the links."""
    context = await playwright.chromium.launch_persistent_context(
        PROFILE_DIR,
        headless=False,
        no_viewport=True,
        args=["--start-maximized"],
    )
    page = context.pages[0] if context.pages else await context.new_page()

    print("[*] Opening volunteers page...")
    await page.goto(SITES_URL, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(2000)

    if "accounts.google.com" in page.url or "signin" in page.url:
        print("\n[!] You need to sign in to Google.")
        print("    Sign in using the window that just opened.")
        print("    Waiting for the volunteers page...")
        # No Enter needed: we poll until the links show up (up to 5 minutes)
        for _ in range(150):
            await page.wait_for_timeout(2000)
            if await page.eval_on_selector_all("a", LINK_SELECTOR):
                break
        else:
            print("[!] Timed out waiting for sign in.")

    print("[*] Loading all volunteers (scrolling)...")
    unique = await collect_links(page)
    await context.close()

    print(f"[+] {len(unique)} volunteers found\n")
    return unique


# ---------- Date labels ----------

def normalize_day(label, month_header):
    """Turn an aria-label + month header into {'date': '2026-07-29', 'label': ...}.

    The label already carries the month in some views, so it wins over the
    header (which can lag behind when the 'Next month' click doesn't land).
    'date' is None when the label can't be parsed; 'label' is always usable.
    """
    header_month = header_year = ""
    m = re.search(r"\b([A-Z][a-z]+)\s+(\d{4})\b", month_header or "")
    if m:
        header_month, header_year = m.group(1), m.group(2)

    lm = re.search(r"\b(" + "|".join(MONTH_NAMES) + r")\b", label)
    month = lm.group(1) if lm else header_month

    dm = re.search(r"\b(\d{1,2})\b", label)
    day = dm.group(1) if dm else ""

    wm = re.search(r"\b(" + "|".join(WEEKDAY_NAMES) + r")\b", label)
    weekday = wm.group(1) if wm else ""

    if not (day and month):
        return {"date": None, "label": label.strip()}

    year = int(header_year) if header_year else datetime.now().year

    # The header can sit on a different month than the label around a year
    # boundary: "December 2026" + "January 3" really means January 2027.
    if header_month and month != header_month:
        gap = MONTH_NAMES.index(month) - MONTH_NAMES.index(header_month)
        if gap < -6:
            year += 1
        elif gap > 6:
            year -= 1

    try:
        iso = datetime(year, MONTH_NAMES.index(month) + 1, int(day)).strftime("%Y-%m-%d")
    except ValueError:
        iso = None

    out = f"{month} {int(day)}, {year}"
    if weekday:
        out = f"{weekday}, {out}"
    return {"date": iso, "label": out}


# ---------- Availability check (public, headless) ----------

async def get_available_days(semaphore, browser, volunteer, idx, total, months):
    async with semaphore:
        name = volunteer["name"]
        url = volunteer["url"]
        available, seen = [], set()
        error = None

        ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, locale="en-US")
        page = await ctx.new_page()

        try:
            # calendar.app.google is a short URL that redirects to calendar.google.com
            await page.goto(url, wait_until="networkidle", timeout=30000)
            await page.wait_for_timeout(2000)

            for month_offset in range(months):
                if month_offset > 0:
                    nb = page.locator('button[aria-label="Next month"]')
                    if await nb.count() == 0:
                        break
                    await nb.click()
                    await page.wait_for_timeout(1000)

                # Read the current month from the header
                current_month = await page.evaluate("""() => {
                    const all = document.querySelectorAll('div,h1,h2,h3,span,td,th');
                    for (const el of all) {
                        const t = (el.childNodes[0] && el.childNodes[0].nodeType === 3)
                            ? el.childNodes[0].textContent.trim()
                            : (el.innerText || '').trim();
                        if (/^[A-Z][a-z]+ \\d{4}$/.test(t)) return t;
                    }
                    const m = document.body.innerText.match(
                        /\\b(January|February|March|April|May|June|July|August|September|October|November|December) \\d{4}\\b/
                    );
                    return m ? m[0] : '';
                }""")

                # Dates without "no available times" = they have availability
                btns = await page.query_selector_all("button[data-grid-cell='true'], button.nUt0vb")
                for btn in btns:
                    label = await btn.get_attribute("aria-label") or ""
                    if label and "no available times" not in label.lower():
                        day = normalize_day(label, current_month)
                        key = day["date"] or day["label"]
                        if key not in seen:
                            seen.add(key)
                            available.append(day)

        except Exception as e:
            error = type(e).__name__
        finally:
            await page.close()
            await ctx.close()

        if error:
            status = f"(error: {error})"
        elif available:
            status = f"({len(available)} days)"
        else:
            status = "(no availability)"
        print(f"  [{idx:>3}/{total}] {name:<30} {status}", flush=True)
        for d in available:
            print(f"              > {d['label']}")

        available.sort(key=lambda d: d["date"] or "9999")
        return {"name": name, "url": url, "days": available, "error": error}


# ---------- Main ----------

def parse_args():
    parser = argparse.ArgumentParser(description="Shows the available days for each volunteer.")
    parser.add_argument("--months", type=int, default=MONTHS,
                        help=f"How many months ahead to check (default: {MONTHS})")
    parser.add_argument("--refresh", action="store_true",
                        help="Open a browser to sign in and rebuild links.txt")
    parser.add_argument("--sync-links", action="store_true",
                        help="Re-read the volunteer list headlessly before checking "
                             "(keeps the cached list if the page cannot be read)")
    parser.add_argument("--concurrency", type=int, default=MAX_CONCURRENT,
                        help=f"Calendars checked in parallel (default: {MAX_CONCURRENT})")
    return parser.parse_args()


async def main():
    args = parse_args()
    start = datetime.now()

    async with async_playwright() as p:
        volunteers = [] if args.refresh else load_links()

        if volunteers and args.sync_links:
            print(f"[*] Re-reading the volunteer list ({len(volunteers)} cached)...")
            volunteers, changed = await sync_links(p, volunteers)
            if changed:
                save_links(volunteers)
        elif volunteers:
            print(f"[*] Using {len(volunteers)} volunteers from {LINKS_FILE} (no sign in needed)")
        else:
            if not args.refresh:
                print(f"[!] No {LINKS_FILE} found, a sign in is needed the first time.")
            volunteers = await refresh_links(p)
            if not volunteers:
                print("[!] No volunteers found. Make sure you signed in correctly.")
                return
            save_links(volunteers)

        # Check calendars in parallel (headless, public)
        browser = await p.chromium.launch(headless=True)
        semaphore = asyncio.Semaphore(args.concurrency)
        total = len(volunteers)
        print(f"[*] Checking {total} calendars ({args.months} months)...\n")

        tasks = [
            get_available_days(semaphore, browser, v, i + 1, total, args.months)
            for i, v in enumerate(volunteers)
        ]
        results = await asyncio.gather(*tasks)
        await browser.close()

    # Summary
    with_avail = [r for r in results if r["days"]]
    failed = [r for r in results if r["error"]]
    elapsed = int((datetime.now() - start).total_seconds())

    print(f"\n{'='*60}")
    print(f"VOLUNTEERS WITH AVAILABILITY: {len(with_avail)}/{len(volunteers)}")
    print(f"{'='*60}")
    for r in with_avail:
        print(f"\n{r['name']}:")
        for d in r["days"]:
            print(f"  - {d['label']}")

    print(f"\n[*] Time: {elapsed}s ({elapsed//60}m {elapsed%60}s)")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"Volunteers with availability: {len(with_avail)}/{len(volunteers)}\n\n")
        for r in with_avail:
            f.write(f"{r['name']}:\n")
            for d in r["days"]:
                f.write(f"  - {d['label']}\n")
            f.write("\n")
    print(f"[+] Saved: {OUTPUT_FILE}")

    # Machine-readable feed for the website
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "months_checked": args.months,
        "total_volunteers": len(volunteers),
        "with_availability": len(with_avail),
        "errors": len(failed),
        "volunteers": with_avail,
    }
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"[+] Saved: {DATA_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
