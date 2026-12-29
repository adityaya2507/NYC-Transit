## Browser run: manual (http://127.0.0.1:8000)

First request (wakes the server): 16 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 1 | [1, 1, 1] | 0 | 200 |
| `/api/status/` | 224 | [246, 224, 6] | 1 | 200 |
| `/api/map/` | 1 | [80, 1, 1] | 400 | 200 |
| `/api/stations/` | 1 | [2, 1, 1] | 114 | 200 |
| `/api/arrivals/?station=317` | 1 | [22, 1, 1] | 1 | 200 |
| `/api/trains/` | 13 | [15, 13, 13] | 536 | 200 |
| `/api/trip/?from=317&to=338` | 200 | [573, 200, 191] | 6 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 207 | [343, 198, 207] | 4 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 883 | None | 250 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | True | 918 | None | 50 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 858 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | True | 997 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 942 | None | 2 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 950 | None | 53 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 834 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 817 | None | 1 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 861 | None | 238 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 816 | None | 51 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 851 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 828 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 869 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 845 | None | 51 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 840 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 813 | None | 0 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 852 | None | 250 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 863 | None | 53 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 907 | None | 0 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 831 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 816 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 886 | None | 52 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 817 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 820 | None | 0 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 842 | None | 238 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 848 | None | 49 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 851 | None | 0 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 829 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 866 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 847 | None | 49 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 819 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 814 | None | 0 | 0 |  | 0 |  |
| home | chromium | tablet | light | 200 | True | 863 | None | 236 | 0 |  | 0 |  |
| plan | chromium | tablet | light | 200 | True | 894 | None | 49 | 0 |  | 0 |  |
| status | chromium | tablet | light | 200 | True | 852 | None | 0 | 0 |  | 0 |  |
| stations | chromium | tablet | light | 200 | True | 832 | None | 0 | 0 |  | 0 |  |
| station | chromium | tablet | light | 200 | True | 881 | None | 1 | 0 |  | 0 |  |
| explore | chromium | tablet | light | 200 | True | 845 | None | 51 | 0 |  | 0 |  |
| stops | chromium | tablet | light | 200 | True | 836 | None | 0 | 0 |  | 0 |  |
| profile | chromium | tablet | light | 200 | True | 815 | None | 0 | 0 |  | 0 |  |
| home | webkit | phone | light | 200 | True | 852 | None | 254 | 0 |  | 0 |  |
| plan | webkit | phone | light | 200 | True | 1466 | None | 420 | 0 |  | 0 |  |
| status | webkit | phone | light | 200 | True | 880 | None | 152 | 0 |  | 0 |  |
| stations | webkit | phone | light | 200 | True | 877 | None | 226 | 0 |  | 0 |  |
| station | webkit | phone | light | 200 | True | 985 | None | 288 | 0 |  | 0 |  |
| explore | webkit | phone | light | 200 | True | 930 | None | 413 | 0 |  | 0 |  |
| stops | webkit | phone | light | 200 | True | 843 | None | 139 | 0 |  | 0 |  |
| profile | webkit | phone | light | 200 | True | 841 | None | 229 | 0 |  | 0 |  |
| home | firefox | desktop | light | 200 | True | 853 | None | 300 | 0 |  | 0 |  |
| plan | firefox | desktop | light | 200 | True | 896 | None | 50 | 0 |  | 0 |  |
| status | firefox | desktop | light | 200 | True | 875 | None | 0 | 0 |  | 0 |  |
| stations | firefox | desktop | light | 200 | True | 851 | None | 0 | 0 |  | 0 |  |
| station | firefox | desktop | light | 200 | True | 844 | None | 1 | 0 |  | 0 |  |
| explore | firefox | desktop | light | 200 | True | 1181 | None | 50 | 0 |  | 0 |  |
| stops | firefox | desktop | light | 200 | True | 832 | None | 0 | 0 |  | 0 |  |
| profile | firefox | desktop | light | 200 | True | 829 | None | 0 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 1448 | chosen + 1 other ways; 2 steps; summary: 20 min Fastest $3.00 Leave 9:51 PM · arrive 10:11 PM N No changes Live times Start navigation |
| trip-typical | chromium | ✅ | 2176 | typical times: 2 options compared, one opened, no page errors |
| update-notice | chromium | ✅ | 4482 | A new version of the app is ready. Reload when ready for the latest improvements. Reload |
| map-layers | chromium | ✅ | 1723 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | chromium | ✅ | 246 | 2 step-free options, all boarding/alighting stations accessible |
| offline-step-free | chromium | ✅ | 6917 | ordinary saved plan refused for step-free; step-free saved plan shown with the elevator note; no ordinary answer redrawn after a failed step-free search |
| station-board | chromium | ✅ | 451 | 1 Van Cortlandt Park-242 St 2 min 9:49 PM |
| station-board-unavailable | chromium | ✅ | 390 | Live train times aren't available right now. Try again |
| offline | chromium | ✅ | 6860 | offline notice shown |
| large-text | chromium | ✅ | 3021 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 10234 | slow 3G: load 8146 ms, ready=True after 990 ms |
| reduced-motion-dark | chromium | ✅ | 3511 | ok |
| trip | webkit | ✅ | 2797 | chosen + 1 other ways; 2 steps; summary: 20 min Fastest $3.00 Leave 9:51 PM · arrive 10:11 PM Q No changes Live times Start navigation |
| trip-typical | webkit | ✅ | 2804 | typical times: 2 options compared, one opened, no page errors |
| update-notice | webkit | ✅ | 4935 | A new version of the app is ready. Reload when ready for the latest improvements. Reload |
| map-layers | webkit | ✅ | 2329 | ferry layer: 2 terminals, kept after reload; legend has walk/bus/ferry/entrance rows |
| step-free | webkit | ✅ | 301 | 2 step-free options, all boarding/alighting stations accessible |
| offline-step-free | webkit | ✅ | 8545 | ordinary saved plan refused for step-free; step-free saved plan shown with the elevator note; no ordinary answer redrawn after a failed step-free search |
| station-board | webkit | ✅ | 883 | 1 Van Cortlandt Park-242 St 2 min 9:49 PM |
| station-board-unavailable | webkit | ✅ | 858 | Live train times aren't available right now. Try again |
| offline | webkit | ✅ | 3213 | skipped: WebKit's test driver can't load pages while offline |
| large-text | webkit | ✅ | 3475 | no horizontal overflow at larger text + high contrast |
| reduced-motion-dark | webkit | ✅ | 3945 | ok |