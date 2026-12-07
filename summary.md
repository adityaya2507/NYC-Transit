## Browser run: after (http://127.0.0.1:8000)

First request (wakes the server): 24 ms

| API | median ms | runs ms | KB | status |
|---|---|---|---|---|
| `/api/health/` | 3 | [3, 3, 3] | 0 | 200 |
| `/api/status/` | 256 | [256, 334, 11] | 1 | 200 |
| `/api/map/` | 9 | [82, 9, 8] | 255 | 200 |
| `/api/stations/` | 2 | [2, 2, 2] | 114 | 200 |
| `/api/arrivals/?station=317` | 1 | [1, 1, 1] | 1 | 200 |
| `/api/trains/` | 23 | [23, 62, 23] | 492 | 200 |
| `/api/trip/?from=317&to=338` | 107 | [403, 107, 107] | 4 | 200 |
| `/api/trip/?from=11&to=40&step_free=1` | 90 | [180, 89, 90] | 3 | 200 |

| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | chromium | desktop | light | 200 | True | 922 | None | 124 | 0 |  | 0 | 0 |
| plan | chromium | desktop | light | 200 | True | 960 | None | 46 | 0 |  | 0 | 0 |
| status | chromium | desktop | light | 200 | True | 878 | None | 1 | 0 |  | 0 | 0 |
| stations | chromium | desktop | light | 200 | True | 854 | None | 1 | 0 |  | 0 | 0 |
| station | chromium | desktop | light | 200 | True | 909 | None | 1 | 0 |  | 0 | 0 |
| explore | chromium | desktop | light | 200 | True | 890 | None | 48 | 0 |  | 0 | 0 |
| stops | chromium | desktop | light | 200 | True | 826 | None | 1 | 0 |  | 0 | 0 |
| profile | chromium | desktop | light | 200 | True | 853 | None | 1 | 0 |  | 0 | 0 |
| home | chromium | phone | light | 200 | True | 887 | None | 124 | 0 |  | 0 |  |
| plan | chromium | phone | light | 200 | True | 871 | None | 50 | 0 |  | 0 |  |
| status | chromium | phone | light | 200 | True | 875 | None | 1 | 0 |  | 0 |  |
| stations | chromium | phone | light | 200 | True | 898 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | light | 200 | True | 910 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | light | 200 | True | 986 | None | 49 | 0 |  | 0 |  |
| stops | chromium | phone | light | 200 | True | 825 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | light | 200 | True | 827 | None | 0 | 0 |  | 0 |  |
| home | chromium | desktop | dark | 200 | True | 887 | None | 124 | 0 |  | 0 |  |
| plan | chromium | desktop | dark | 200 | True | 877 | None | 49 | 0 |  | 0 |  |
| status | chromium | desktop | dark | 200 | True | 869 | None | 1 | 0 |  | 0 |  |
| stations | chromium | desktop | dark | 200 | True | 843 | None | 0 | 0 |  | 0 |  |
| station | chromium | desktop | dark | 200 | True | 916 | None | 1 | 0 |  | 0 |  |
| explore | chromium | desktop | dark | 200 | True | 904 | None | 46 | 0 |  | 0 |  |
| stops | chromium | desktop | dark | 200 | True | 897 | None | 0 | 0 |  | 0 |  |
| profile | chromium | desktop | dark | 200 | True | 831 | None | 0 | 0 |  | 0 |  |
| home | chromium | phone | dark | 200 | True | 881 | None | 124 | 0 |  | 0 |  |
| plan | chromium | phone | dark | 200 | True | 881 | None | 48 | 0 |  | 0 |  |
| status | chromium | phone | dark | 200 | True | 869 | None | 1 | 0 |  | 0 |  |
| stations | chromium | phone | dark | 200 | True | 851 | None | 0 | 0 |  | 0 |  |
| station | chromium | phone | dark | 200 | True | 901 | None | 1 | 0 |  | 0 |  |
| explore | chromium | phone | dark | 200 | True | 1004 | None | 47 | 0 |  | 0 |  |
| stops | chromium | phone | dark | 200 | True | 848 | None | 0 | 0 |  | 0 |  |
| profile | chromium | phone | dark | 200 | True | 823 | None | 0 | 0 |  | 0 |  |
| home | chromium | tablet | light | 200 | True | 907 | None | 123 | 0 |  | 0 |  |
| plan | chromium | tablet | light | 200 | True | 874 | None | 49 | 0 |  | 0 |  |
| status | chromium | tablet | light | 200 | True | 872 | None | 1 | 0 |  | 0 |  |
| stations | chromium | tablet | light | 200 | True | 849 | None | 0 | 0 |  | 0 |  |
| station | chromium | tablet | light | 200 | True | 904 | None | 1 | 0 |  | 0 |  |
| explore | chromium | tablet | light | 200 | True | 894 | None | 49 | 0 |  | 0 |  |
| stops | chromium | tablet | light | 200 | True | 847 | None | 0 | 0 |  | 0 |  |
| profile | chromium | tablet | light | 200 | True | 827 | None | 0 | 0 |  | 0 |  |
| home | webkit | phone | light | 200 | True | 1158 | None | 127 | 0 |  | 0 |  |
| plan | webkit | phone | light | 200 | True | 1002 | None | 226 | 0 |  | 0 |  |
| status | webkit | phone | light | 200 | True | 933 | None | 115 | 0 |  | 0 |  |
| stations | webkit | phone | light | 200 | True | 882 | None | 126 | 0 |  | 0 |  |
| station | webkit | phone | light | 200 | True | 1047 | None | 177 | 1 |  | 0 |  |
| explore | webkit | phone | light | 200 | True | 1253 | None | 225 | 0 |  | 0 |  |
| stops | webkit | phone | light | 200 | True | 871 | None | 87 | 0 |  | 0 |  |
| profile | webkit | phone | light | 200 | True | 860 | None | 115 | 0 |  | 0 |  |
| home | firefox | desktop | light | 200 | True | 882 | None | 215 | 0 |  | 0 |  |
| plan | firefox | desktop | light | 200 | True | 944 | None | 49 | 0 |  | 0 |  |
| status | firefox | desktop | light | 200 | True | 903 | None | 1 | 0 |  | 0 |  |
| stations | firefox | desktop | light | 200 | True | 869 | None | 0 | 0 |  | 0 |  |
| station | firefox | desktop | light | 200 | True | 896 | None | 1 | 0 |  | 0 |  |
| explore | firefox | desktop | light | 200 | True | 925 | None | 49 | 0 |  | 0 |  |
| stops | firefox | desktop | light | 200 | True | 856 | None | 0 | 0 |  | 0 |  |
| profile | firefox | desktop | light | 200 | True | 836 | None | 0 | 0 |  | 0 |  |

| scenario | engine | ok | ms | detail |
|---|---|---|---|---|
| trip | chromium | ✅ | 1182 | 2 options; first: 20 min Fastest Train arriving now · 11:36 PM arrival · $3.00 Live · train at 11:17 PM 5 stops Q |
| step-free | chromium | ✅ | 165 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | chromium | ✅ | 446 | 3 Harlem-148 St Now |
| offline | chromium | ✅ | 6921 | offline notice shown |
| large-text | chromium | ✅ | 2955 | no horizontal overflow at larger text + high contrast |
| slow-3g | chromium | ✅ | 7997 | slow 3G: load 6949 ms, ready=True after 834 ms |
| reduced-motion-dark | chromium | ✅ | 3711 | ok |
| trip | webkit | ✅ | 1848 | 2 options; first: 20 min Fastest Train arriving now · 11:36 PM arrival · $3.00 Live · train at 11:17 PM 5 stops Q |
| step-free | webkit | ✅ | 605 | 2 step-free options, all boarding/alighting stations accessible |
| station-board | webkit | ✅ | 1165 | 1 Van Cortlandt Park-242 St 1 min |
| offline | webkit | ✅ | 3401 | skipped: WebKit's test driver can't load pages while offline |
| large-text | webkit | ✅ | 3848 | no horizontal overflow at larger text + high contrast |
| reduced-motion-dark | webkit | ✅ | 4032 | ok |

Console errors seen:
- `[Report Only] Refused to connect to https://www.google.com/images/cleardot.gif because it does not appear in the connect-src directive of the Content Security Policy.`