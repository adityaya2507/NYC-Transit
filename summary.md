## Browser run: manual (http://127.0.0.1:8000)

First request (wakes the server): 18 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 2 | [2, 2, 2] | 0 | 200 |
| `/api/status/` | 238 | [282, 238, 7] | 1 | 200 |
| `/api/map/` | 9 | [93, 9, 9] | 400 | 200 |
| `/api/stations/` | 2 | [2, 2, 2] | 114 | 200 |
| `/api/arrivals/?station=317` | 1 | [1, 1, 1] | 1 | 200 |
| `/api/trains/` | 14 | [51, 14, 13] | 452 | 200 |
| `/api/trip/?from=317&to=338` | 222 | [555, 222, 221] | 6 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 161 | [325, 161, 161] | 5 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 856 | None | 218 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | True | 843 | None | 44 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 861 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | True | 828 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 880 | None | 2 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 938 | None | 47 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 844 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 818 | None | 1 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 845 | None | 218 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 846 | None | 43 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 877 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 829 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 876 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 894 | None | 44 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 838 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 816 | None | 0 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 848 | None | 218 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 847 | None | 43 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 867 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 829 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 872 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 883 | None | 45 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 841 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 815 | None | 0 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 847 | None | 218 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 838 | None | 42 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 857 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 832 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 889 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 899 | None | 43 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 839 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 817 | None | 0 | 0 |  | 0 |  |
| home | chromium | tablet | light | 200 | True | 862 | None | 216 | 0 |  | 0 |  |
| plan | chromium | tablet | light | 200 | True | 851 | None | 42 | 0 |  | 0 |  |
| status | chromium | tablet | light | 200 | True | 868 | None | 0 | 0 |  | 0 |  |
| stations | chromium | tablet | light | 200 | True | 839 | None | 0 | 0 |  | 0 |  |
| station | chromium | tablet | light | 200 | True | 877 | None | 1 | 0 |  | 0 |  |
| explore | chromium | tablet | light | 200 | True | 908 | None | 42 | 0 |  | 0 |  |
| stops | chromium | tablet | light | 200 | True | 818 | None | 0 | 0 |  | 0 |  |
| profile | chromium | tablet | light | 200 | True | 815 | None | 0 | 0 |  | 0 |  |
| home | webkit | phone | light | 200 | True | 1646 | None | 221 | 0 |  | 0 |  |
| plan | webkit | phone | light | 200 | True | 870 | None | 362 | 0 |  | 0 |  |
| status | webkit | phone | light | 200 | True | 885 | None | 141 | 0 |  | 0 |  |
| stations | webkit | phone | light | 200 | True | 863 | None | 196 | 0 |  | 0 |  |
| station | webkit | phone | light | 200 | True | 997 | None | 260 | 0 |  | 0 |  |
| explore | webkit | phone | light | 200 | True | 1069 | None | 353 | 0 |  | 0 |  |
| stops | webkit | phone | light | 200 | True | 844 | None | 125 | 0 |  | 0 |  |
| profile | webkit | phone | light | 200 | True | 838 | None | 195 | 0 |  | 0 |  |
| home | firefox | desktop | light | 200 | True | 841 | None | 268 | 0 |  | 0 |  |
| plan | firefox | desktop | light | 200 | True | 890 | None | 45 | 0 |  | 0 |  |
| status | firefox | desktop | light | 200 | True | 875 | None | 0 | 0 |  | 0 |  |
| stations | firefox | desktop | light | 200 | True | 843 | None | 0 | 0 |  | 0 |  |
| station | firefox | desktop | light | 200 | True | 845 | None | 1 | 0 |  | 0 |  |
| explore | firefox | desktop | light | 200 | True | 876 | None | 46 | 0 |  | 0 |  |
| stops | firefox | desktop | light | 200 | True | 839 | None | 0 | 0 |  | 0 |  |
| profile | firefox | desktop | light | 200 | True | 842 | None | 0 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 1384 | chosen + 1 other ways; 2 steps; summary: 20 min Fastest $3.00 Leave 5:39 PM · arrive 5:59 PM N No changes Live times Start navigation |
| update-notice | chromium | ✅ | 3935 | A new version of the app is ready. Reload Later |
| map-layers | chromium | ✅ | 1649 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | chromium | ✅ | 219 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 355 | 3 Harlem-148 St Now 5:39 PM |
| offline | chromium | ✅ | 6844 | offline notice shown |
| large-text | chromium | ✅ | 2840 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 9448 | slow 3G: load 6829 ms, ready=True after 997 ms |
| reduced-motion-dark | chromium | ✅ | 3550 | ok |
| trip | webkit | ✅ | 2052 | chosen + 0 other ways; 2 steps; summary: 20 min Fastest $3.00 Leave 5:46 PM · arrive 6:05 PM Q No changes Live times Brighton Beach-bound B and Stillwell Av-bou |
| update-notice | webkit | ✅ | 4546 | A new version of the app is ready. Reload Later |
| map-layers | webkit | ✅ | 2196 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | webkit | ✅ | 354 | 1 step-free options, all boarding/alighting stations accessible |
| station-board | webkit | ✅ | 838 | 3 Harlem-148 St Now 5:39 PM |
| offline | webkit | ✅ | 3186 | skipped: WebKit's test driver can't load pages while offline |
| large-text | webkit | ✅ | 3397 | no horizontal overflow at larger text + high contrast |
| reduced-motion-dark | webkit | ✅ | 3845 | ok |