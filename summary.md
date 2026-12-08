## Browser run: live-dec8 (https://nyc-transit-hub-bwtw.onrender.com)

First request (wakes the server): 775 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 181 | [181, 191, 157] | 0 | 200 |
| `/api/status/` | 86 | [1353, 80, 86] | 1 | 200 |
| `/api/map/` | 99 | [449, 99, 97] | 255 | 200 |
| `/api/stations/` | 58 | [78, 58, 56] | 114 | 200 |
| `/api/arrivals/?station=317` | 51 | [44, 70, 51] | 1 | 200 |
| `/api/trains/` | 196 | [150, 306, 196] | 453 | 200 |
| `/api/trip/?from=317&to=338` | 202 | [1862, 202, 201] | 5 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 193 | [295, 112, 193] | 3 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 1612 | None | 163 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | True | 2115 | None | 1 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 1595 | None | 1 | 0 |  | 0 | 1 (select-name) |
| stations | chromium | desktop | light | 200 | True | 889 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 1603 | None | 1 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 1604 | None | 46 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 1597 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 839 | None | 1 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 1099 | None | 163 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 1106 | None | 43 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 1592 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 889 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 2105 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 1644 | None | 42 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 887 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 884 | None | 0 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 1600 | None | 163 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 1112 | None | 44 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 1592 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 997 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 1596 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 1593 | None | 45 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 887 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 838 | None | 0 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 1603 | None | 163 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 2095 | None | 43 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 1597 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 888 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 1600 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 1653 | None | 42 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 887 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 886 | None | 0 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 3077 | 2 options; first: 22 min Fastest Departs in 2 min · 6:25 PM arrival · $3.00 4 stops N 1 advisory Planned work on this route at that time |
| step-free | chromium | ✅ | 362 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 1330 | 2 Gun Hill Rd Now 6:04 PM |
| offline | chromium | ✅ | 7455 | offline notice shown |
| large-text | chromium | ✅ | 3440 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 8457 | slow 3G: load 7476 ms, ready=True after 822 ms |
| reduced-motion-dark | chromium | ✅ | 3839 | ok |

Accessibility (axe) findings:
- status: **select-name** (critical) Select element must have an accessible name — `.lx-sort`