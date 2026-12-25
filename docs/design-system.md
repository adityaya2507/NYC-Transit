# Design system

NYC Transit Hub uses a calm, map-first, transit-native visual language inspired by Apple Maps, Transit, and Citymapper: neutral layered surfaces let official MTA line colours carry meaning, tabular numerals keep live countdowns steady, and light/dark modes share a single token contract.

## Brand

| Asset | File | Notes |
| --- | --- | --- |
| Logo mark | `myapp/static/myapp/brand/logo-mark.svg` | Three routes (red, green, blue) meeting at an interchange: the "hub". |
| Favicon | `brand/favicon.svg` (+ `icons/favicon-64.png`) | Adapts cleanly across light/dark browser chrome. |
| App icons | `icons/icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `apple-touch-icon.png`, `badge-96.png` | Rendered from the logo; badge is a white silhouette for notifications. |
| Wordmark | `_header.html` | `"NYC Transit Hub"` with crisp single spacing (icon-only below `360px`). |

## Tokens (`myapp/static/myapp/site.css`, top of file)

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--page` / `--surface` / `--surface-2` / `--surface-3` | `#F4F5F7` / `#FFFFFF` / `#F1F2F4` / `#E8EAED` | `#0D0E10` / `#17191C` / `#1F2125` / `#2A2D32` | Surface elevation hierarchy |
| `--ink` / `--muted` / `--faint` | `#15171A` / `#5E6570` / `#676E78`\* | `#ECEDEF` / `#A1A6AE` / `#8E95A0`\* | Text hierarchy (AA ≥ 4.5:1) |
| `--accent` / `--accent-soft` | `#0A5BD7` / `#E8F0FD` | `#5A9BFF` / `#15263F` | Primary actions, links, focus rings |
| `--good` / `--planned` / `--bad` | `#187A3E` / `#935600` / `#C2261A` | `#46C27A` / `#F2B544` / `#FF6B5E` | Service status semantics |
| `--live` / `--estimate` | `#157A3C` / `#6A4FD8` | `#46C27A` / `#B3A2FF` | Live MTA feed vs timetable/position estimate |
| `--walk` / `--bus` | `var(--accent)` / `#0B7A75` | same | Multi-modal route styling |
| `--radius-xs` / `-sm` / `-md` / `-lg` | `6px` / `8px` / `12px` / `16px` | same | Controls, rows, cards, sheets (`20px`/`24px` home bento & hero) |
| `--ease`, `--fast`, `--slow` | `cubic-bezier(.2,.8,.2,1)`, `0.15s`, `0.3s` | same | Unified motion curve and durations |

\*WCAG AA `--faint` values land in `gemini/gm-01-plan-mobile-ux` (PR `#22`): light `5.15:1` (`#FFFFFF`) / `4.60:1` (`#F1F2F4`); dark `5.83:1` (`#17191C`) / `5.34:1` (`#1F2125`).

## Stylesheet architecture

| File | Scope |
| --- | --- |
| `site.css` | Global tokens, header/tab bar, base controls, line bullets, shared map/trip/sheet primitives |
| `home.css` | Homepage (`/`) architectural hero, floating search card, Bento dashboard, 2×2 visitor tips, feature cards |
| `nav.css` | Turn-by-turn navigation screen, walking cards, map context popups, autocomplete option layout, navigation settings dialog |
| `lines.css` / `line.css` | Status overview (`/lines/`), planned work calendar, line detail & reliability charts |
| `stations.css` | Stations directory (`/stations/`) and station detail page (`/station/<id>/`) |

Keeping page-specific layers in modular files lets parallel frontend work evolve cleanly without monolithic `site.css` conflicts.

## Type

Platform-native sans stack (`-apple-system, BlinkMacSystemFont, "Inter", "Segoe UI Variable Text", "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`) with `font-variant-numeric: tabular-nums` for countdowns and ETAs. Three weights only (`400`, `500`, `600`). Non-blocking Google Fonts load for Inter fallback.

Scale: `--fs-caption` (`12px`), `--fs-footnote` (`13px`), `--fs-subhead` (`14px`), `--fs-body` (`15px`), `--fs-callout` (`16px` — prevents iOS input zoom), `--fs-headline` (`17px`), `--fs-title3` (`20px`), `--fs-title2` (`24px`), `--fs-title1` (`28px`), `--fs-large` (`34px`).

## Icons & Themes

- **Icons:** Lucide (ISC) under `vendor/lucide/`, plus custom brand icons under `brand/icons/` (24px grid, 2px stroke). Always rendered via `icon(name)` in `components.js`.
- **Theme:** Light default, automatic system preference, or explicit rider choice (`Appearance` in `Accessibility and display`, applied pre-paint by `_head.html` and synced via `a11y.js` + `themechange` event). Dual light/dark `<meta name="theme-color">` matches `--page` (`#F4F5F7` / `#0D0E10`).
- **Reduced motion:** `@media (prefers-reduced-motion: reduce)` disables all transitions, animations, pulsing live dots, and schematic train motion.

## Live vs estimated

- **Live** data straight from MTA feeds uses green (`--live`) with a pulsing dot.
- **Timetable / estimated** values are explicitly labelled (`Timetable estimate`, `Scheduled`, `Bus times estimated`).
- **Train positions** are always labelled *estimated* (MTA subway feeds have no GPS) and turn hollow when a feed goes stale.
- **Offline cache** responses carry an explicit offline/saved-copy notice (`X-From-Cache`).

## Key reusable components

| Component | Where | Notes |
| --- | --- | --- |
| Header + bottom tab bar | `_header.html` | Desktop top nav; mobile 5-tab bar with safe-area padding; `z-index: 1200` keeps a11y popover above map |
| Sub-navigation | `_subnav_status.html` | Segmented pill tabs inside Status; fade-edge horizontal scroll on phones |
| Hero search card | `home.html` + `home.css` | Floating From → To rail-pin card, 40px swap button, Walking/Step-free toggles, prominent CTA |
| Hub / Bento card | `.hub-card` | `20px` rounded surface used across Home, Profile, Status |
| Line bullet | `bullet(route)` | Official MTA colours; `6X`/`7X` express diamonds; pill badges for buses/LIRR/ferry |
| Service meter | `.hub-meter` | Proportional good / planned / problem bar (`10px` rounded on Home) |
| Departure row | `.departure` | Bullet, destination, next two tabular-nums countdowns |
| Skeletons & card errors | `.skeleton-*`, `.card-error` | Bounded-timeout shimmer skeletons; plain-language error card with retry action |
| Bottom sheet | `#map-panel` + `#sheet-handle` | Peek/half/full detents, `34px` grab handle, flick velocity, `pointercancel` cleanup, header drag |
