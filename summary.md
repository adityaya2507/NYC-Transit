## Browser run: after-live (https://nyc-transit-hub-bwtw.onrender.com)

First request (wakes the server): 376 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 229 | [216, 230, 229] | 0 | 200 |
| `/api/status/` | 705 | [34534, 705, 517] | 1 | 200 |
| `/api/map/` | 147 | [532, 147, 147] | 255 | 200 |
| `/api/stations/` | 341 | [359, 341, 125] | 114 | 200 |
| `/api/arrivals/?station=317` | 324 | [324, 117, 935] | 1 | 200 |
| `/api/trains/` | 524 | [524, 831, 279] | 493 | 200 |
| `/api/trip/?from=317&to=338` | 1388 | [2968, 1388, 1216] | 2 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 1112 | [1592, 1112, 897] | 1 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 20691 | None | 124 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | False | 25801 | None | 1 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 9626 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | True | 9629 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 1594 | None | 1 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 9151 | None | 48 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 1593 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 990 | None | 2 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 17171 | None | 123 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 2094 | None | 49 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 2095 | None | 1 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 1594 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 1594 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 1613 | None | 48 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 1593 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 1592 | None | 1 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 996 | None | 124 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 1592 | None | 49 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 1595 | None | 1 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 1593 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 1609 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 1607 | None | 49 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 9127 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 9126 | None | 1 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 17163 | None | 122 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 1592 | None | 50 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 1592 | None | 1 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 1594 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 1601 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 1594 | None | 46 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 1595 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 1591 | None | 1 | 0 |  | 0 |  |
| home | chromium | tablet | light | 200 | True | 999 | None | 122 | 0 |  | 0 |  |
| plan | chromium | tablet | light | 200 | True | 1113 | None | 49 | 0 |  | 0 |  |
| status | chromium | tablet | light | 200 | True | 1591 | None | 1 | 0 |  | 0 |  |
| stations | chromium | tablet | light | 200 | True | 1593 | None | 0 | 0 |  | 0 |  |
| station | chromium | tablet | light | 200 | True | 16166 | None | 1 | 0 | Loading alerts… | 0 |  |
| explore | chromium | tablet | light | 200 | True | 1624 | None | 49 | 0 |  | 0 |  |
| stops | chromium | tablet | light | 200 | True | 1594 | None | 0 | 0 |  | 0 |  |
| profile | chromium | tablet | light | 200 | True | 1594 | None | 1 | 0 |  | 0 |  |
| home | webkit | phone | light | 200 | True | 15727 | None | 138 | 0 |  | 0 |  |
| plan | webkit | phone | light | 200 | True | 1277 | None | 226 | 0 |  | 0 |  |
| status | webkit | phone | light | 200 | True | 1611 | None | 116 | 0 |  | 0 |  |
| stations | webkit | phone | light | 200 | True | 1622 | None | 126 | 0 |  | 0 |  |
| station | webkit | phone | light | 200 | True | 1636 | None | 177 | 0 |  | 0 |  |
| explore | webkit | phone | light | 200 | True | 1013 | None | 225 | 0 |  | 0 |  |
| stops | webkit | phone | light | 200 | True | 1635 | None | 88 | 0 |  | 0 |  |
| profile | webkit | phone | light | 200 | True | 1117 | None | 116 | 0 |  | 0 |  |
| home | firefox | desktop | light | 200 | True | 16732 | None | 214 | 0 |  | 0 |  |
| plan | firefox | desktop | light | 200 | True | 1153 | None | 47 | 0 |  | 0 |  |
| status | firefox | desktop | light | 200 | True | 1616 | None | 1 | 0 |  | 0 |  |
| stations | firefox | desktop | light | 200 | True | 1636 | None | 0 | 0 |  | 0 |  |
| station | firefox | desktop | light | 200 | True | 1622 | None | 1 | 0 |  | 0 |  |
| explore | firefox | desktop | light | 200 | True | 9196 | None | 49 | 0 |  | 0 |  |
| stops | firefox | desktop | light | 200 | True | 1619 | None | 0 | 0 |  | 0 |  |
| profile | firefox | desktop | light | 200 | True | 1615 | None | 1 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 4376 | 2 options; first: 20 min Fastest Train in 1 min · 11:47 PM arrival · $3.00 Live · train at 11:27 PM 5 stops Q |
| step-free | chromium | ✅ | 1049 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 1544 | 3 Harlem-148 St 1 min |
| offline | chromium | ✅ | 7433 | offline notice shown |
| large-text | chromium | ✅ | 3876 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 7697 | slow 3G: load 6715 ms, ready=True after 823 ms |
| reduced-motion-dark | chromium | ✅ | 3813 | ok |
| trip | webkit | ✅ | 5888 | 2 options; first: 20 min Fastest Train arriving now · 11:47 PM arrival · $3.00 Live · train at 11:27 PM 5 stops Q |
| step-free | webkit | ✅ | 3107 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | webkit | ✅ | 2506 | 3 Harlem-148 St Now |
| offline | webkit | ✅ | 4279 | skipped: WebKit's test driver can't load pages while offline |
| large-text | webkit | ✅ | 5077 | no horizontal overflow at larger text + high contrast |
| reduced-motion-dark | webkit | ✅ | 4703 | ok |