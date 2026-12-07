## Browser run: before-live (https://nyc-transit-hub-bwtw.onrender.com)

First request (wakes the server): 244 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 146 | [118, 152, 146] | 0 | 200 |
| `/api/status/` | 385 | [363, 385, 484] | 1 | 200 |
| `/api/map/` | 186 | [186, 267, 164] | 255 | 200 |
| `/api/stations/` | 144 | [148, 144, 132] | 114 | 200 |
| `/api/arrivals/?station=317` | 259 | [391, 259, 149] | 1 | 200 |
| `/api/trains/` | 396 | [1526, 360, 396] | 483 | 200 |
| `/api/trip/?from=317&to=338` | 1314 | [2242, 1289, 1314] | 4 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 1190 | [1190, 993, 1216] | 4 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | False | 25802 | None | 88 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 404 | False | 25800 | None | 0 | 1 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | False | 25803 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | False | 25802 | None | 14 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | False | 25803 | None | 1 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | False | 25802 | None | 98 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | False | 25802 | None | 1 | 0 |  | 0 | 1 (color-contrast) |
| profile | chromium | desktop | light | 404 | False | 25801 | None | 0 | 1 |  | 0 | 0 |
| home | chromium | phone | light | 200 | False | 25801 | None | 88 | 0 |  | 0 |  |
| plan | chromium | phone | light | 404 | False | 25802 | None | 0 | 1 |  | 0 |  |
| status | chromium | phone | light | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | False | 25801 | None | 13 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | False | 25801 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | False | 25802 | None | 93 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | False | 25800 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 404 | False | 25801 | None | 0 | 1 |  | 0 |  |
| home | chromium | desktop | dark | 200 | False | 25800 | None | 88 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 404 | False | 25801 | None | 0 | 1 |  | 0 |  |
| status | chromium | desktop | dark | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | False | 25801 | None | 13 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | False | 25801 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | False | 25801 | None | 97 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 404 | False | 25801 | None | 0 | 1 |  | 0 |  |
| home | chromium | phone | dark | 200 | False | 25801 | None | 80 | 0 | Checking the subway… | 0 |  |
| plan | chromium | phone | dark | 404 | False | 25801 | None | 0 | 1 |  | 0 |  |
| status | chromium | phone | dark | 200 | False | 25802 | None | 0 | 0 | Checking the subway… | 0 |  |
| stations | chromium | phone | dark | 200 | False | 25801 | None | 13 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | False | 25801 | None | 1 | 0 | Loading alerts… | 0 |  |
| explore | chromium | phone | dark | 200 | False | 25803 | None | 0 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | False | 25801 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 404 | False | 25800 | None | 0 | 1 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ❌ | 30248 | Page.wait_for_selector: Timeout 30000ms exceeded.
Call log:
  - waiting for locator(".trip-option, .option-card, [data-trip-option]") to be visible
 |
| step-free | chromium | ✅ | 2627 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 1148 | 1 Van Cortlandt Park-242 St 1 min |
| offline | chromium | ✅ | 7223 | offline notice shown |
| large-text | chromium | ✅ | 3429 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 31960 | slow 3G: load 6070 ms, ready=False after 25801 ms |
| reduced-motion-dark | chromium | ✅ | 4100 | ok |

Accessibility (axe) findings:
- stops: **color-contrast** (serious) Elements must meet minimum color contrast ratio thresholds — `.lirr.wide[aria-label="LIRR Babylon Branch"] > .bullet-label`

Console errors seen:
- `Failed to load resource: the server responded with a status of 404 ()`