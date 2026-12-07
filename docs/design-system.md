# Design system

NYC Transit Hub's look is meant to feel like a calm, premium transit product rather than a
generic dashboard: a night-blue brand with an electric "signal" blue, the three route
colours of the logo as accents, and the MTA's own line colours wherever a line appears.

## Brand

| Asset | File | Notes |
| --- | --- | --- |
| Logo mark | `myapp/static/myapp/brand/logo-mark.svg` | Three routes (red, green, blue) meeting at an interchange: the "hub". |
| Favicon | `brand/favicon.svg` (+ `icons/favicon-64.png`) | Lighter background in dark browser chrome. |
| App icons | `icons/icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `apple-touch-icon.png`, `badge-96.png` | Rendered from the logo; the badge is a white silhouette for notifications. |
| Wordmark | `_header.html` | "NYC" in a white tag, then "Transit Hub" in wide Archivo. |

## Tokens (`site.css`, top of file)

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--night` | `#0B1220` | same | header, hero, brand surfaces |
| `--page` / `--surface` / `--surface-2` / `--surface-3` | `#F3F4F8` / `#FFF` / `#F0F2F7` / `#E7EAF2` | `#070B14` / `#0F1626` / `#141D31` / `#1B2640` | layering |
| `--ink` / `--muted` | `#0B1220` / `#566074` | `#EAF0FF` / `#9AA6BF` | text |
| `--accent` | `#2346E0` | `#8EA6FF` | links, primary actions, focus |
| `--good` / `--planned` / `--bad` | green / amber / red | lighter equivalents | service states |
| `--live` | `#12A15C` | `#4FD08A` | data from the MTA's live feeds |
| `--estimate` | violet | violet | estimated (not reported) values |
| `--radius` / `--radius-sm` | 18 / 12 px | | cards / rows |
| `--ease`, `--fast`, `--slow` | `cubic-bezier(.2,.8,.2,1)`, 0.15 s, 0.35 s | | motion |

Theme: light by default, dark follows the device, and riders can pick either in
**Display and accessibility** (stored on the device; applied before the first paint by
`_head.html`, kept in sync by `a11y.js`, which also fires a `themechange` event the map
listens to). `prefers-reduced-motion` turns every animation off.

## Type

Archivo (variable width and weight). Display text uses the wide axis (`font-stretch`
105–118%) at 780–860 weight; reading text is normal width at 400–650. The font loads
without blocking the first paint (`media="print"` swap), with a system-font fallback.

## Icons

Lucide (ISC) for general icons in `vendor/lucide/`, plus our own set in `brand/icons/`
(house, activity, board, briefcase, chart, cloud-off, compass, elevator, history, hub, moon,
settings, signal, sparkle, sun, user…), drawn on the same 24 px grid with 2 px strokes.
`icon(name)` in `components.js` picks the right folder.

## Components

| Component | Where | Notes |
| --- | --- | --- |
| Header + tab bar | `_header.html` | Desktop: top nav. Phones: the same links become a bottom tab bar. Tablets: logo-only brand. |
| Sub-navigation | `_subnav_status.html` | Segmented control inside a section (Line status / Every stop). |
| Hub card | `.hub-card` | The rounded surface used on Home, Profile and the Status reliability card. |
| Line bullet | `bullet(route)` | Official MTA colours; express (6X/7X) as a diamond. |
| Service meter | `.hub-meter` | Proportional good / planned / problem bar. |
| Departure row | `.departure` | Bullet, destination, next two times (first one in live green). |
| Card error | `.card-error` | What went wrong, in plain words, with a **Try again** button. |
| Switch | `.switch[role=switch]` | Profile preferences. |
| Timeline | `.journey-steps.timeline` | Journey mode: rail in the line's colour, live vs timetable times. |
| Skeletons | `.skeleton-*` | Shown while a card loads; every card has a timeout, so none stays forever. |

## Live vs estimated

Anything shown as **live** comes straight from an MTA feed and is green with a pulsing dot.
Timetable times say **Timetable estimate** / **Scheduled**. Train positions on the map are
always labelled *estimated* (the subway feeds have no GPS), and go hollow when their feed
is late. A copy served from the offline cache says so (`X-From-Cache`).
