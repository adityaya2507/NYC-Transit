## Browser run: before (http://127.0.0.1:8000)

First request (wakes the server): 16 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 1 | [1, 1, 1] | 0 | 200 |
| `/api/status/` | 566 | [703, 566, 7] | 1 | 200 |
| `/api/map/` | 5 | [52, 5, 5] | 255 | 200 |
| `/api/stations/` | 1 | [1, 1, 1] | 114 | 200 |
| `/api/arrivals/?station=317` | 1 | [400, 1, 1] | 1 | 200 |
| `/api/trains/` | 1639 | [1639, 1876, 15] | 487 | 200 |
| `/api/trip/?from=317&to=338` | 258 | [258, 284, 74] | 4 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 67 | [341, 67, 67] | 4 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | False | 25803 | None | 159 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 404 | False | 25801 | None | 0 | 1 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | False | 25802 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | False | 25800 | None | 116 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | False | 25803 | None | 2 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | False | 25801 | None | 981 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | False | 25801 | None | 1 | 0 |  | 0 | 1 (color-contrast) |
| profile | chromium | desktop | light | 404 | False | 25801 | None | 0 | 1 |  | 0 | 0 |
| home | chromium | phone | light | 200 | False | 25801 | None | 82 | 0 |  | 0 |  |
| plan | chromium | phone | light | 404 | False | 25802 | None | 0 | 1 |  | 0 |  |
| status | chromium | phone | light | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | False | 25800 | None | 115 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | False | 25801 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | False | 25801 | None | 976 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 404 | False | 25802 | None | 0 | 1 |  | 0 |  |
| home | chromium | desktop | dark | 200 | False | 25800 | None | 82 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 404 | False | 25801 | None | 0 | 1 |  | 0 |  |
| status | chromium | desktop | dark | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | False | 25801 | None | 115 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | False | 25801 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | False | 25801 | None | 999 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | False | 25800 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 404 | False | 25802 | None | 0 | 1 |  | 0 |  |
| home | chromium | phone | dark | 200 | False | 25800 | None | 159 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 404 | False | 25801 | None | 0 | 1 |  | 0 |  |
| status | chromium | phone | dark | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | False | 25801 | None | 115 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | False | 25801 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | False | 25802 | None | 997 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 404 | False | 25803 | None | 0 | 1 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ❌ | 30059 | Page.wait_for_selector: Timeout 30000ms exceeded.
Call log:
  - waiting for locator(".trip-option, .option-card, [data-trip-option]") to be visible
 |
| step-free | chromium | ✅ | 489 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 337 | 1 Van Cortlandt Park-242 St 1 min |
| offline | chromium | ✅ | 6825 | offline notice shown |
| large-text | chromium | ✅ | 2843 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 31686 | slow 3G: load 5806 ms, ready=False after 25800 ms |
| reduced-motion-dark | chromium | ✅ | 3559 | ok |

Accessibility (axe) findings:
- stops: **color-contrast** (serious) Elements must meet minimum color contrast ratio thresholds — `.lirr.wide[aria-label="LIRR Babylon Branch"] > .bullet-label`

Console errors seen:
- `Failed to load resource: the server responded with a status of 404 (Not Found)`