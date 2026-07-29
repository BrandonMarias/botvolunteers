# English Chat — Volunteer Availability

## What it is

A read-only public board showing which English Chat Student Center volunteers
currently have open conversation slots, and a direct link to book each one.

The data comes from 246 individual Google Calendar appointment pages listed on
the center's Google Site. Checking them by hand is impossible, so a scraper
(`find_days.py`) visits every calendar every 30 minutes and publishes the result
as `site/data.json`. The website is a static reader of that file.

## Who uses it

Students of the center — 200+ people practicing conversational English.

- Mostly non-technical. Many have never used anything but a browser and WhatsApp.
- Predominantly Android phones and Macs. Mobile is the primary surface, not a
  secondary breakpoint.
- Spanish-speaking learners of English. Interface copy is English (matching the
  source site and the volunteers' own calendars), kept at an A2/B1 reading level.
- They arrive with one of two questions: "I'm free Thursday, who can take me?"
  (dominant) or "when is this specific volunteer free?" (secondary).

## The task

Find an open slot and book it. Success is measured in seconds to a tapped
booking link, not in time on page.

## Constraints

- **No login, no install, no app.** A link that works when pasted into WhatsApp.
- **Static hosting.** GitHub Pages. No server, no database, no API at runtime —
  the page fetches one JSON file.
- **The data is frequently empty.** Volunteers open their calendars in bursts;
  long stretches have zero availability across all 246. An empty board is the
  normal resting state, not an error, and must be designed as such.
- **The data is always somewhat stale** (up to 30 minutes). The page must be
  honest about when it was last checked, and never imply a slot is guaranteed.
- Booking itself happens on Google Calendar. This site never handles bookings.

## Deliberately not doing

- Accounts, favorites, notifications, or reviews of volunteers.
- Showing times of day — the scraper only resolves availability to the day level.
- Ranking or recommending volunteers. All 246 are equal.

## Assumptions (inferred from the brief, not confirmed)

- Interface language is English. Flipping it to Spanish is a copy-only change.
- Volunteer names and booking links are public information, confirmed by the
  user as safe to publish on an open website.
