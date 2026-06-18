"""
BotVolunter - Shows the available days for each volunteer.

Usage:
    python find_days.py             # Opens a window to sign in to Google
    python find_days.py --months 2  # Check 2 months ahead (default: 3)
"""

import asyncio
import sys
from datetime import datetime
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

SITES_URL = "https://sites.google.com/view/english-chat-student-center/Scheduling?authuser=0"
MAX_CONCURRENT = 5
MONTHS = 3


# ---------- Phase 1: Get links (requires login) ----------

async def get_links_with_login(playwright):
    """Open a visible browser so the user can sign in and collect all the links."""
    browser = await playwright.chromium.launch(
        headless=False,
        args=["--start-maximized"],
    )
    context = await browser.new_context(no_viewport=True)
    page = await context.new_page()

    # Go straight to the volunteers page
    print("[*] Opening volunteers page...")
    await page.goto(SITES_URL, wait_until="domcontentloaded", timeout=30000)

    # Check whether already logged in
    await page.wait_for_timeout(2000)
    current_url = page.url

    if "accounts.google.com" in current_url or "signin" in current_url:
        print("\n[!] You need to sign in to Google.")
        print("    Sign in using the window that just opened.")
        print("    Press Enter here once you are on the volunteers page...")
        input()
    else:
        print("[*] You already have an active session.")
        print("    If you see the full list of volunteers, press Enter to continue...")
        input()

    # Scroll to load everything
    print("[*] Loading all volunteers (scrolling)...")
    for _ in range(30):
        await page.evaluate("window.scrollBy(0, 800)")
        await page.wait_for_timeout(120)
    await page.wait_for_timeout(2000)

    links = await page.eval_on_selector_all("a", """els => els
        .filter(e => e.href.includes('calendar.google.com') || e.href.includes('calendar.app.google'))
        .map(e => ({name: (e.innerText||e.textContent||'').trim(), url: e.href}))
        .filter(v => v.name.length > 0)
    """)

    await browser.close()

    seen, unique = set(), []
    for v in links:
        if v["url"] not in seen:
            seen.add(v["url"])
            unique.append(v)

    print(f"[+] {len(unique)} volunteers found\n")
    return unique


# ---------- Phase 2: Check availability (public, headless) ----------

async def get_available_days(semaphore, browser, volunteer, idx, total):
    async with semaphore:
        name = volunteer["name"]
        url  = volunteer["url"]
        available = []

        ctx  = await browser.new_context(viewport={"width": 1280, "height": 900}, locale="en-US")
        page = await ctx.new_page()

        try:
            # calendar.app.google is a short URL that redirects to calendar.google.com
            await page.goto(url, wait_until="networkidle", timeout=30000)
            await page.wait_for_timeout(2000)

            for month_offset in range(MONTHS):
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
                        full_label = f"{label}, {current_month}" if current_month else label
                        available.append(full_label)

        except Exception:
            pass
        finally:
            await page.close()
            await ctx.close()

        status = f"({len(available)} days)" if available else "(no availability)"
        print(f"  [{idx:>3}/{total}] {name:<30} {status}", flush=True)
        if available:
            for d in available:
                print(f"              > {d}")

        return name, available


# ---------- Main ----------

async def main():
    global MONTHS
    if "--months" in sys.argv:
        try:
            MONTHS = int(sys.argv[sys.argv.index("--months") + 1])
        except (ValueError, IndexError):
            pass

    start = datetime.now()

    async with async_playwright() as p:
        # Phase 1: Get links with login
        volunteers = await get_links_with_login(p)

        if not volunteers:
            print("[!] No volunteers found. Make sure you signed in correctly.")
            return

        # Save links to avoid repeating if run again
        with open("links.txt", "w", encoding="utf-8") as f:
            for v in volunteers:
                f.write(f"{v['name']}\t{v['url']}\n")

        # Phase 2: Check calendars in parallel (headless, public)
        browser = await p.chromium.launch(headless=True)
        semaphore = asyncio.Semaphore(MAX_CONCURRENT)
        total = len(volunteers)
        print(f"[*] Checking {total} calendars ({MONTHS} months)...\n")

        tasks = [
            get_available_days(semaphore, browser, v, i+1, total)
            for i, v in enumerate(volunteers)
        ]
        results = await asyncio.gather(*tasks)
        await browser.close()

    # Summary
    with_avail = [(n, d) for n, d in results if d]
    elapsed = int((datetime.now() - start).total_seconds())

    print(f"\n{'='*60}")
    print(f"VOLUNTEERS WITH AVAILABILITY: {len(with_avail)}/{len(volunteers)}")
    print(f"{'='*60}")
    for name, days in with_avail:
        print(f"\n{name}:")
        for d in days:
            print(f"  - {d}")

    print(f"\n[*] Time: {elapsed}s ({elapsed//60}m {elapsed%60}s)")

    with open("available.txt", "w", encoding="utf-8") as f:
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"Volunteers with availability: {len(with_avail)}/{len(volunteers)}\n\n")
        for name, days in with_avail:
            f.write(f"{name}:\n")
            for d in days:
                f.write(f"  - {d}\n")
            f.write("\n")
    print(f"[+] Saved: available.txt")


if __name__ == "__main__":
    asyncio.run(main())
