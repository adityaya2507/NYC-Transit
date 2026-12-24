## Browser run: head (http://127.0.0.1:8000)

First request (wakes the server): 24 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 2 | [3, 2, 2] | 0 | 200 |
| `/api/status/` | 214 | [227, 214, 10] | 1 | 200 |
| `/api/map/` | 13 | [145, 13, 12] | 400 | 200 |
| `/api/stations/` | 2 | [2, 2, 2] | 114 | 200 |
| `/api/arrivals/?station=317` | 2 | [2, 2, 1] | 1 | 200 |
| `/api/trains/` | 20 | [22, 20, 19] | 453 | 200 |
| `/api/trip/?from=317&to=338` | 359 | [948, 354, 359] | 6 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 254 | [383, 252, 254] | 5 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 951 | None | 231 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | True | 945 | None | 45 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 933 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | True | 847 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 943 | None | 2 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 907 | None | 44 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 853 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 830 | None | 1 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 990 | None | 231 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 1024 | None | 43 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 890 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 851 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 926 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 863 | None | 44 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 846 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 820 | None | 0 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 965 | None | 231 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 928 | None | 45 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 941 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 840 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 912 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 933 | None | 45 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 826 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 827 | None | 0 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 972 | None | 231 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 866 | None | 41 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 897 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 849 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 862 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 954 | None | 43 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 826 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 823 | None | 0 | 0 |  | 0 |  |
| home | chromium | tablet | light | 200 | True | 954 | None | 229 | 0 |  | 0 |  |
| plan | chromium | tablet | light | 200 | True | 877 | None | 43 | 0 |  | 0 |  |
| status | chromium | tablet | light | 200 | True | 1134 | None | 0 | 0 |  | 0 |  |
| stations | chromium | tablet | light | 200 | True | 845 | None | 0 | 0 |  | 0 |  |
| station | chromium | tablet | light | 200 | True | 1063 | None | 1 | 0 |  | 0 |  |
| explore | chromium | tablet | light | 200 | True | 975 | None | 43 | 0 |  | 0 |  |
| stops | chromium | tablet | light | 200 | True | 827 | None | 0 | 0 |  | 0 |  |
| profile | chromium | tablet | light | 200 | True | 825 | None | 0 | 0 |  | 0 |  |
| home | webkit | phone | light | 200 | True | 884 | None | 235 | 0 |  | 0 |  |
| plan | webkit | phone | light | 200 | True | 911 | None | 381 | 0 |  | 0 |  |
| status | webkit | phone | light | 200 | True | 1014 | None | 148 | 0 |  | 0 |  |
| stations | webkit | phone | light | 200 | True | 902 | None | 207 | 0 |  | 0 |  |
| station | webkit | phone | light | 200 | True | 1070 | None | 269 | 0 |  | 0 |  |
| explore | webkit | phone | light | 200 | True | 1181 | None | 373 | 0 |  | 0 |  |
| stops | webkit | phone | light | 200 | True | 851 | None | 133 | 0 |  | 0 |  |
| profile | webkit | phone | light | 200 | True | 850 | None | 207 | 0 |  | 0 |  |
| home | firefox | desktop | light | 200 | True | 886 | None | 281 | 0 |  | 0 |  |
| plan | firefox | desktop | light | 200 | True | 976 | None | 43 | 0 |  | 0 |  |
| status | firefox | desktop | light | 200 | True | 913 | None | 0 | 0 |  | 0 |  |
| stations | firefox | desktop | light | 200 | True | 868 | None | 0 | 0 |  | 0 |  |
| station | firefox | desktop | light | 200 | True | 859 | None | 1 | 0 |  | 0 |  |
| explore | firefox | desktop | light | 200 | True | 916 | None | 44 | 0 |  | 0 |  |
| stops | firefox | desktop | light | 200 | True | 845 | None | 0 | 0 |  | 0 |  |
| profile | firefox | desktop | light | 200 | True | 851 | None | 0 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 1885 | chosen + 1 other ways; 2 steps; summary: 19 min Fastest $3.00 Leave 7:15 PM · arrive 7:34 PM Q No changes Live times Start navigation |
| update-notice | chromium | ✅ | 4623 | A new version of the app is ready. Reload when ready for the latest improvements. Reload |
| map-layers | chromium | ✅ | 2015 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | chromium | ✅ | 672 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 539 | 3 Harlem-148 St 1 min 7:09 PM |
| offline | chromium | ✅ | 7015 | offline notice shown |
| large-text | chromium | ✅ | 3261 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 9965 | slow 3G: load 7885 ms, ready=True after 850 ms |
| reduced-motion-dark | chromium | ✅ | 3772 | ok |
| trip | webkit | ✅ | 2917 | chosen + 1 other ways; 2 steps; summary: 19 min Fastest $3.00 Leave 7:15 PM · arrive 7:34 PM Q No changes Live times Start navigation |
| update-notice | webkit | ✅ | 5692 | A new version of the app is ready. Reload when ready for the latest improvements. Reload |
| map-layers | webkit | ✅ | 3118 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | webkit | ✅ | 422 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | webkit | ✅ | 1239 | 3 Harlem-148 St Now 7:09 PM |
| offline | webkit | ✅ | 3546 | skipped: WebKit's test driver can't load pages while offline |
| large-text | webkit | ✅ | 4043 | no horizontal overflow at larger text + high contrast |
| reduced-motion-dark | webkit | ✅ | 4378 | ok |