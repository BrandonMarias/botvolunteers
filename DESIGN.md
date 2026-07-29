# Design system — Volunteer Availability board

## The world: a departures board

The surface is a station departures board, not a directory of people. The data
is a list of things leaving soon that you can still catch, it changes on a fixed
cycle, and it is read standing up on a phone in a hurry. That is a departures
board, and the grammar comes from there: a dark header rail carrying live
status, amber as the signal that something is boardable, dense scannable rows
under sticky day headers, and tabular numerals throughout.

What it refuses: the volunteer-directory card grid. Photos, bios, ratings, and
same-size cards would make this a page about 246 people. It is a page about
which days are open.

## Color

Restrained: cool paper ground, ink structure, one amber signal.

Light is the default and not by habit — students open this outdoors on Android
phones in daylight. Dark mode follows `prefers-color-scheme` for evening use.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--ground` | `#eef1f4` | `#0a1318` | Page behind the board |
| `--panel` | `#ffffff` | `#0f1f27` | Rows, panels |
| `--rail` | `#0c1a22` | `#061014` | Header rail (dark in both themes) |
| `--ink` | `#0c1a22` | `#e9f1f5` | Primary text |
| `--ink-2` | `#4a6675` | `#8aa9b8` | Secondary text — tinted from the ground hue, never gray |
| `--signal` | `#8a4b04` | `#f7b32b` | Availability text, meets 4.5:1 on its own panel |
| `--signal-fill` | `#f7b32b` | `#f7b32b` | Markers, counts, rail accents — never carries small text |
| `--line` | `#d5dde2` | `#1d3441` | Hairlines |

Amber only ever means "open slot". It is never decoration.

## Type

System stack (`-apple-system, Segoe UI, Roboto, …`). Operate mode, Mac and
Android audience, zero network requests — a downloaded display face would cost
render time on the exact devices this serves and buy nothing.

- All dates, counts, and numerals use `font-variant-numeric: tabular-nums`.
- Scale steps: 0.75 / 0.8125 / 0.9375 / 1.0625 / 1.5 / 2rem. Weights 400/600/700.
- Volunteer names are the largest thing in a row; metadata is smaller and
  `--ink-2`.

## Structure

- **Rail** — dark, full-bleed, sticky. Title, live status sentence, freshness.
- **Controls** — search field and a By date / By volunteer segmented switch.
- **Board** — sticky day headers (weekday, date, open count) over volunteer rows.
- **Row** — whole row is one tap target, minimum 56px, name left, `Book` right.

## Rules

- Minimum tap target 56px; the board is used one-handed on a phone.
- Every state is designed: loading, error, stale data, empty board, empty
  search. The empty board is the normal resting state and gets real copy that
  explains the 30-minute cycle, never an apology or a shrug icon.
- Freshness is always visible and always relative ("checked 12 minutes ago").
  Data older than 90 minutes is explicitly flagged as stale in the rail.
- No external requests of any kind — no fonts, no CDNs, no analytics. The page
  is one HTML file plus `data.json`.
- Motion: one authored moment, a staggered row reveal on load and on filter
  change, exponential ease-out from a visible default. Disabled entirely under
  `prefers-reduced-motion`.
