## Browser run: cl-21-head (http://127.0.0.1:8000)

First request (wakes the server): 18 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 2 | [2, 2, 2] | 0 | 200 |
| `/api/status/` | 175 | [365, 9, 175] | 2 | 200 |
| `/api/map/` | 107 | [108, 11, 107] | 400 | 200 |
| `/api/stations/` | 2 | [2, 2, 2] | 114 | 200 |
| `/api/arrivals/?station=317` | 1 | [1, 1, 1] | 1 | 200 |
| `/api/trains/` | 17 | [55, 17, 16] | 487 | 200 |
| `/api/trip/?from=317&to=338` | 275 | [680, 273, 275] | 4 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 236 | [417, 236, 225] | 3 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 881 | None | 217 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | True | 922 | None | 48 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 868 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | True | 860 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 930 | None | 2 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 951 | None | 50 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 821 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 826 | None | 1 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 844 | None | 217 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 857 | None | 45 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 869 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 831 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 856 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 918 | None | 47 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 840 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 816 | None | 0 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 881 | None | 217 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 907 | None | 49 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 866 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 836 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 1017 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 969 | None | 45 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 821 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 818 | None | 0 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 860 | None | 217 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 847 | None | 44 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 870 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 830 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 890 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 898 | None | 44 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 847 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 816 | None | 0 | 0 |  | 0 |  |
| home | chromium | tablet | light | 200 | True | 848 | None | 215 | 0 |  | 0 |  |
| plan | chromium | tablet | light | 200 | True | 850 | None | 47 | 0 |  | 0 |  |
| status | chromium | tablet | light | 200 | True | 875 | None | 0 | 0 |  | 0 |  |
| stations | chromium | tablet | light | 200 | True | 839 | None | 0 | 0 |  | 0 |  |
| station | chromium | tablet | light | 200 | True | 854 | None | 1 | 0 |  | 0 |  |
| explore | chromium | tablet | light | 200 | True | 929 | None | 47 | 0 |  | 0 |  |
| stops | chromium | tablet | light | 200 | True | 827 | None | 0 | 0 |  | 0 |  |
| profile | chromium | tablet | light | 200 | True | 816 | None | 0 | 0 |  | 0 |  |
| home | webkit | phone | light | 200 | True | 1064 | None | 220 | 0 |  | 0 |  |
| plan | webkit | phone | light | 200 | True | 876 | None | 362 | 0 |  | 0 |  |
| status | webkit | phone | light | 200 | True | 906 | None | 141 | 0 |  | 0 |  |
| stations | webkit | phone | light | 200 | True | 925 | None | 196 | 0 |  | 0 |  |
| station | webkit | phone | light | 200 | True | 928 | None | 259 | 0 |  | 0 |  |
| explore | webkit | phone | light | 200 | True | 962 | None | 353 | 0 |  | 0 |  |
| stops | webkit | phone | light | 200 | True | 841 | None | 125 | 0 |  | 0 |  |
| profile | webkit | phone | light | 200 | True | 841 | None | 195 | 0 |  | 0 |  |
| home | firefox | desktop | light | 200 | True | 874 | None | 267 | 0 |  | 0 |  |
| plan | firefox | desktop | light | 200 | True | 949 | None | 46 | 0 |  | 0 |  |
| status | firefox | desktop | light | 200 | True | 871 | None | 0 | 0 |  | 0 |  |
| stations | firefox | desktop | light | 200 | True | 863 | None | 0 | 0 |  | 0 |  |
| station | firefox | desktop | light | 200 | True | 937 | None | 1 | 0 |  | 0 |  |
| explore | firefox | desktop | light | 200 | True | 895 | None | 47 | 0 |  | 0 |  |
| stops | firefox | desktop | light | 200 | True | 836 | None | 0 | 0 |  | 0 |  |
| profile | firefox | desktop | light | 200 | True | 860 | None | 0 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 1667 | chosen + 0 other ways; 4 steps; summary: 3 min Fastest $3.00 Leave 3:07 PM · arrive 3:10 PM R N Q W ▸ B 1 transfer Live times Uptown B D trains are running with |
| update-notice | chromium | ✅ | 4008 | A new version of the app is ready. Reload Later |
| map-layers | chromium | ✅ | 1778 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | chromium | ✅ | 408 | 1 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 390 | 2 Wakefield-241 St 2 min 3:07 PM |
| offline | chromium | ✅ | 6869 | offline notice shown |
| large-text | chromium | ✅ | 2918 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 8847 | slow 3G: load 6829 ms, ready=True after 1097 ms |
| reduced-motion-dark | chromium | ✅ | 3588 | ok |
| trip | webkit | ✅ | 2395 | chosen + 0 other ways; 4 steps; summary: 3 min Fastest $3.00 Leave 3:07 PM · arrive 3:10 PM R N Q W ▸ B 1 transfer Live times Uptown B D trains are running with |
| update-notice | webkit | ✅ | 4661 | A new version of the app is ready. Reload Later |
| map-layers | webkit | ✅ | 2438 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | webkit | ✅ | 409 | 1 step-free options, all boarding/alighting stations accessible |
| station-board | webkit | ✅ | 929 | 2 Wakefield-241 St 1 min 3:06 PM |
| offline | webkit | ✅ | 3237 | skipped: WebKit's test driver can't load pages while offline |
| large-text | webkit | ✅ | 3457 | no horizontal overflow at larger text + high contrast |
| reduced-motion-dark | webkit | ✅ | 3899 | ok |