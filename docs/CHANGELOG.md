# Changelog

What changed for users, newest first. Add a line under "Unreleased" with your PR. When Aditya
deploys, move those lines under the deployed commit and date.

## Unreleased
- BUG-110: Skip a pricier backup line when a cheaper option matches or beats its departure, arrival, walking and transfers. (#336)
- CL-93 (docs only): door-to-door trips with buses on checked like CL-72 on `main` and the routing queue; the planner misses no trip 5+ min quicker that it could have found, except one fewer-rides trip; the queue is quicker on 23 of 125 journeys and slower on one (BUG-112, filed).
- Tests: added an offline replay for duplicate status refreshes and history snapshots (CX-17, #329).
- CL-92 (docs only): overnight trips (01:30–04:40) checked like CL-72 on `main`, on the routing queue and with #281's fare fix; by CL-72's thresholds no quicker trip is missed from the rider's own station; on the queue the quickest arrival and the cheapest fare are never worse at night (one quicker, five cheaper).
- Fixed: the live train map, line pages and the health check no longer treat a live feed of unknown age (no timestamp, or stamped ahead of our clock) as fresh; a line's station board falls back to the timetable when its feed is over 5 minutes old, a line whose feed is too old to draw says its trains are unknown rather than "0", and a copy of a feed from one MTA server that's older than the one we have no longer replaces it (CX-18, BUG-114).
- Fixed: the planned-work calendar no longer shows an answer built from older alerts after they change (BUG-113). Memory: the server's line, calendar, timetable-day and Bus Time caches keep the most-used answers and drop old ones by age and size, instead of emptying all at once at a fixed count (CX-16).
- Faster when many people arrive at once: requests that need the same alerts, line diagram or planned-work calendar at the same moment share one database read or build instead of each doing it (CX-14). After a restart, eight requests for the A line's page together built its diagram once, not eight times (1.9 s down to 0.26 s on this machine).
- [CX-53 offline checks](cx53/README.md) — All 240 cache and worker checks passed. The same PostgreSQL session recovered after 20 slow reads and 20 deliberate cancellations.

- Fixed: on the night the clocks go back, a line's hourly reliability chart shows both 1 AM hours, each with its own samples, instead of merging them into one (CL-97, CX-42).
- Fixed: line reliability no longer joins two separate disruptions into one long one when that line went unrecorded between them; a line's own gap of over 30 minutes ends its disruption, whatever other lines were recorded (CL-96, CX-43).
- Fixed: a trip near a bus gets its quickest option back. Amsterdam Av/W 161 St to Yellowstone Blvd/65 Av (Sat 17:45) offers A > F > Q23 in 65.8 min again: a quicker trip that walks along the street between two stations (a second fare) is no longer lost because a slower way to that station via a bus stop got there first. It is offered when it saves the usual 20 minutes over a one-fare trip, or is simply sooner than another trip that pays twice. On the 2,150 test journeys, 30 leave-at trips arrive sooner (median 4 min, up to 24) and 3 arrive-by trips can leave later; one arrives 1.5 min later because a trip from the rider's own station now replaces one from the next station; no cheapest fare goes up (CL-95, BUG-112)
- Fixed: a trip that starts or ends near a bus gets its quickest one-fare option back. Amsterdam Av/W 161 St to Yellowstone Blvd/65 Av (Sat 17:45) offers C > E > R for $3 in 72.0 min again (it had only $3 in 76.8): a trip that changes to or from a bus twice (C > M5 > R, $6) is no longer taken for a one-fare trip. Trips also no longer walk along the street to board, one stop earlier, the same train they could change to inside the station (D to 7 Av, walk to 50 St, E back through 7 Av for $6 is now the D > E change at 7 Av for $3). The quicker A > F > Q23 there (65.8 min) is still missing: CL-95 (BUG-112, CL-94)
- Trip planning does less work for the same answers: once a trip to the destination is known, the search no longer rides a train that is already too late to beat it, or boards one that leaves too late (CL-91). Whether that makes plans quicker isn't settled: two paired replays measured 1% and 2.6% off the median.
- Trip planning does less work with the same answers: the search stops scanning a line once nothing further along it can be boarded, and asks once per line name whether a line may be used. Whether that makes plans quicker isn't settled: one paired replay measured 8% off the median, Codex's samples were mixed (CL-90).
- Trip planning does a little less work, with the same answers: a request no longer runs the same search twice (a one-ride trip's "without its first line" and "without its last line" searches were one search). 433 fewer searches across the 2,150 test journeys, in 398 of them (CL-89).
- Trip planning is quicker again (a further 7% off the median and 12% off the slowest 5% on the test matrix), with the same answers: the search skips stops it passes before boarding any train where there is nothing to board from.
- Trip planning is a little quicker (median about 7% less time per trip on the test matrix), with exactly the same answers: the search no longer asks twice whether each stop it passes can be used, or at all when nothing is excluded, and a step-free trip looks each station up once (CL-88).
- Fixed: a trip no longer loses its cheapest fare when a quicker trip that pays twice turns up. Bushwick to Staten Island offers the $3 J, ferry and SIR again beside the $6 and $10.25 ones, and Washington Heights to Staten Island keeps the $6 trip by ferry instead of only $7.25 and $9 ones. When an express bus is quickest, the regular-fare way is searched more widely: Washington Heights to Parkchester gets the $3 B, 4, 2 and Q44 again, and Jamaica to Inwood the $6 Q80, F and 1 (BUG-111, CL-87).
- Fixed: a trip now sets off on the latest subway train that still makes its connection, of any line between the same two stations. At 05:10 from Intervale Av to Woodlawn, it takes the 2 at 05:23:30 rather than the 5 at 05:20, for the same 4 and the same 06:00 arrival (CL-86).
- Fixed: overnight, trips no longer ride past a station and back to change trains where the two lines use linked platforms (149 St-Grand Concourse, Canal St). Intervale Av → Woodlawn changes at 149 St instead of riding the 5 to 138 St and the 4 back; Broadway Junction → Astoria at 01:30 changes to the N at Canal St for $3 instead of walking out to Cortlandt St for $6 (CL-85, BUG-109).
- Staten Island trips from the subway catch the earlier boat: the short walk from Bowling Green (4/5) to the ferry is no longer treated as paying a second fare, so the planner stops sending riders the long way round to Whitehall St for a later boat. Up to 30 minutes sooner, at the same $3 (CL-75, BUG-99, #292).
- A trip that costs a second fare is no longer shown first when a one-fare trip gets there less than 5 minutes later, whatever the reason for the second fare (before, only a walk along the street between two stations counted). The dearer trip is still offered, second (CL-82).
- Fixed: during planned work with shuttle buses, a long trip (Manhattan to the south shore of Staten Island with the SIR closed, say) no longer shows the closed stretch as running; it rides the shuttle bus across it (CL-84, BUG-108).
- The planner no longer offers a trip that only costs more: F > N changing out on the street to Prince St for $6 next to the same F > N changing inside Herald Sq for $3, at the same times. A dearer trip that saves walking, or boards another line, still shows (BUG-100, CL-77).
- Fixed: during planned work with shuttle buses, a long trip (Manhattan to the south shore of Staten Island with the SIR closed, say) no longer shows the closed stretch as running; it rides the shuttle bus across it (CL-84, BUG-108).
- CL-83 (docs only): trips during planned suspensions, with and without shuttle buses, checked against an independent search; no option rides a closed stretch when the independent search finds another way; one defect filed (BUG-108).
- CL-80 (docs only): arrive-by and step-free trips checked like CL-72 against independent searches; step-free clean, one arrive-by defect filed (BUG-107).
- CL-72 (docs only): every option the planner shows checked against the others and an independent search; three route-quality defects filed (BUG-99, BUG-100, BUG-101).
- Fixed: the same trip search could show different options depending on which server process answered it; ties between equally quick trains are now broken the same way every time (BUG-104).
- Trips from a station joined to a differently-named one take the passage inside: 74 St-Broadway to 5 Av/53 St now walks through to the E at Jackson Hts (arrives 6 min sooner) instead of riding the 7 one stop and walking outside, and Lexington Av/53 St to the 6 walks through to 51 St for one fare instead of two (CL-71, BUG-97).
- Trips from a station now also start from the station a short walk away when that's clearly better: 34 St-Penn Station to Parkside Av offers the Q from 34 St-Herald Sq in one ride, and Junius St to Broadway Junction the L from Livonia Av for one fare instead of two. The trips from your own station are still shown (CL-79, BUG-101).
- Fixed: arrive-by trips now leave as late as they can (the Q from Herald Sq at 17:11, not 17:05, to be at Parkside Av by 17:45), and a trip with one change fewer that leaves a few minutes earlier is offered too (Gun Hill Rd -> Queensboro Plaza: the 2 and the 7). BUG-107, CL-81.
- Faster arrive-by trips: the search for the latest departure no longer repeats work it has already done, so those answers come about a quarter sooner; the trips offered are the same (CL-78).
- Trips from or to a place served by buses look at more bus stops: the nearest stop of every route within 900 m, not just the nearest 12 within 650 m. In a check of 110 such trips, 14 got there sooner (median 7 min, up to 31 min on Staten Island) and none later (CL-73).
- Fixed: a walking route that hides a ferry ride, or starts or ends far from where you asked (Governors Island to the Battery), is no longer shown as a walk. Across water the app says it couldn't plan the walk; on land it shows a labelled estimate (A2-23).
- Fixed: the app no longer offers a walk between JFK terminals or from a terminal out to the street, even when the walking router suggests one or is down (C09).
- JFK Airport: trips to and from the terminals take the AirTrain to Howard Beach, Sutphin Blvd-Archer Av or Jamaica instead of walking the airport's roads to the cargo area or to Laurelton. A trip that is only the AirTrain (between terminals, or to Jamaica or Howard Beach) is shown as just that (CL-70, BUG-48).
- Fixed: when walking directions are unavailable, navigation no longer draws a straight line that could cross the water beside a bridge (City Island, Fort Lee). It says so, keeps the destination and entrance, and lets you try again (BUG-98).
- Fares: from the Staten Island Railway over the ferry, the subway in Lower Manhattan is the free transfer wherever you board. New Dorp → Midtown on the SIR and the 4 was shown as $6; it's $3 (CL-74, BUG-102).
- Arrival boards can retry after a background refresh thread fails to start. Cached data keeps its original age.
- Compare trip options before opening step-by-step navigation. Retry long walks when bus times are unavailable.
- CX-52 checks now detect lost early arrivals on two step-free trips. (#343)
- CX-52 offline benchmark (#341) now attributes wrapped route searches to their caller and counts expected no-walk refusals.
- [CX-52 offline checks](cx52/README.md) — Three passes of 300 journeys had matching option digests and no checker failures. Two step-free cases per pass returned no answer. Six replay tests passed.

- CX-06 prevents rolled-back and superseded alert rows from repopulating the local cache.

- Fixed: changes between levels at W 4 St-Wash Sq and 145 St (for example F to E, or C to D) no longer say "Same platform" (BUG-92).
- Step-free trips between two neighbouring stations no longer ride away and back to where they started; you get a real alternative or the walk (BUG-89).
- The health check answers at once even when an MTA feed is slow; feed ages it has no copy of yet are reported as unknown (A2-18).
- Tests: the browser run's station board no longer fails when the MTA's 1/2/3 feed stalls; a new check makes sure the board shows "unavailable" with Retry and no old trains when live times are missing. No change for riders.
- Fixed: a database that stops answering no longer freezes the whole site; pages that don't need it keep working (BUG-94).
- Right after the site wakes up (before real times load), the planner no longer offers a "trip" that walks to a station and then rides zero stops there: Jay St-MetroTech → DeKalb Av step-free showed "walk to DeKalb Av, then the B from DeKalb Av to DeKalb Av, 0 min" as a step-free option. Every ride now goes at least one stop. That planner is now checked on the same 2,150 journeys as the timed one (BUG-84, CL-60).
- After the bus schedule runs out on 2 Jan 2027, estimated bus times on Mondays to Wednesdays come from an ordinary school week, not the lighter holiday week of 28–30 Dec; and a bus after midnight late on 2 Jan is marked as an estimate (A2-02, BUG-87, BUG-88).
- Fixed: the planner no longer gets stuck on "Finding the best way…" when it answers with typical times (right after the site wakes), with more than one way to go (BUG-90).
- Citi Bike on the map (IN-09): a "Citi Bike docks" layer shows docks with live bikes, e-bikes and free docks from
  Citi Bike's official feed. A dock whose report is old shows "No live count" instead of a stale number.
- Fixed: bus options could vanish for good after a deploy, with far trips waiting 25 s, because the bus schedule's load was stuck; it now starts again by itself (BUG-91).
- CX-49 records offline journey timings and bus-load recovery checks. No runtime change.
- An empty download no longer erases arrivals or resets their age. A valid feed reporting no trains still clears the board.
- Changing from the F, B, D or M at 42 St-Bryant Pk to a Times Sq line (1/2/3, N/Q/R/W, the shuttle, or the A/C/E at Port Authority) now uses the free passage inside the station between 6 am and midnight, for one fare, instead of a walk along the street and a second fare. It counts about 8 minutes for the passage and the change. Late at night, and on step-free trips (the passage has no elevator), trips go along the street as before. A one-fare trip on the same lines as a quicker one that pays twice is now shown too (BUG-86, CL-62).
- MU-07 makes the health rate-limit test run offline with mocked feed loaders. Serving behaviour is unchanged.
- CX-05 · Share concurrent history reads for the same window.
- Added isolated cache consistency checks and repeated the offline request benchmark. No serving changes.

- Faster first trips after the site wakes (CL-07b, D-009 B): the subway timetable is compiled during each deploy,
  so trips use real times straight away instead of typical times for 1–2 minutes after every wake.
- CX-48 reduces memory used by the offline request benchmark. Serving behavior is unchanged.

- R19: place search now honours provider rate limits (a 429 is not retried and pauses that provider), malformed provider answers can no longer break search or hide a healthy provider's results, and when part of search is down the warning shows beside any results and Enter no longer auto-picks the top hit — arrow keys or a tap choose explicitly. New mocked provider-outage tests cover GeoSearch, Photon, Nominatim, Overpass and the browser fallback.
- Place search: station names now answer from a local station list even when search providers are down, a shop search no longer returns the nearby park or neighbourhood instead of the shop, Queens hyphenated addresses are recognised in space/dash/joined forms, and more misspellings are corrected (Batch E / MU-04).
- Fixed: a house address ("620 Atlantic Avenue") is no longer answered with a nearby subway station when search providers are down or find nothing, and a Queens address typed without its hyphen ("3710 Ditmars Blvd") is still found in full search, not only while typing (QA3-19).

- CX-47 checks station catalog revalidation and connection reuse through local Gunicorn.

- CX-46 adds an offline check for overlapping notification jobs. Delivery behavior is unchanged.

- CX-45 compares offline push retries before and after saving delivery progress. No delivery behavior changed.

- CX-44 adds offline checks for push retries across restarts. Delivery behavior is unchanged.

- CX-43 adds an offline check for gaps in disruption history. Chart behavior is unchanged.

- CX-42 adds an offline reliability chart replay. The repeated November hour remains unresolved.

- Added an isolated PostgreSQL check for competing saves, subscription changes and counter rollbacks (CX-41).

- Added an offline response-size check and made local p95 reporting independent of sample count (CX-40).

- Added local comparisons of station and map read performance across main revisions (CX-39).
- Browsers can revalidate the bundled station list without downloading an unchanged list again (CX-36).
- Added a local memory and timeout drill for repeated timetable and feed replacement (CX-38).

- Added a local rehearsal for database upgrades from the legacy favorites schema (CX-37).

- Added an opt-in local PostgreSQL test for staff dashboard query plans and timing overhead (CX-20).
- Internal tests now check query counts and account separation on favorites and account export. The offline benchmark reports queue wait separately (CX-21).

- Search quality is now measured against 769 real queries (up from 519), after checking 250 more candidate searches offline — businesses, chain branches, landmarks, Queens hyphenated addresses, misspellings and station forms across all five boroughs (MU-02 stage 2).
- Trips across the harbor are priced at one fare where the MTA's tariff says so. A Staten Island local bus, the SIR to St George, the ferry, and then the subway at a Lower Manhattan station (Bowling Green, Wall St, Fulton St, South Ferry, Rector St, Broad St, Whitehall St) or the M15, M20 or M55 now cost $3.00, not $6.00. The same goes for the other way: the subway or a Manhattan local bus, the ferry, the SIR from St George, and a Staten Island local bus. Source: NYCT tariff, Special Transfer Rules, Appendix IV (BUG-85, CL-61).
- A trip to an address near a bus stop no longer ends with a walk that seems to start at that bus stop. Before, it could leave out the walk from the station to the stop: Upper East Side to Woodhaven showed 1.7 minutes from the Rockaway Blvd/90 St stop, but arrived 5.4 minutes after the A, and the walking distance and walking limit missed the rest. Now the last walk starts at the station, with its exit, and counts all of it (BUG-83, CL-59).
- In navigation, when your phone can see the sky during a ride (elevated lines, buses) and two GPS fixes in a row show you well past your stop, or heading away from where you boarded, it says so ("You may have gone past Atlantic Av-Barclays Ctr. If so, get off at the next stop and find another way."), aloud once, and "Find another way" plans from where the GPS last saw you. An old fix from before the tunnel never counts. Near your stop, the "Off the train?" hint now shows on subway rides too (BUG-82, CL-58).
- Right after the site wakes up (before real times load), trips between Staten Island and the rest of the city work again. Before, St George → Times Sq, Tottenville → Times Sq and the trip back all said "No subway route found", because that planner had no Staten Island Ferry. It now crosses on the ferry (25 minutes, free), and the wait for a boat is half the published gap at the time you asked for: 7.5 minutes in the weekday rush, 15 minutes otherwise. "Avoid ferry" still leaves it out (BUG-81, CL-57, PR #163).
- NYC Ferry on the map: a layer with the routes and landings; tap a landing for its next boats (published timetable). Boats that have left drop off, an open popup refreshes, and times are hidden when they can't be refreshed.
- Right after the site wakes up (before real times load), a trip from or to a place far from the subway now takes the local bus near it instead of a long walk. From 84-42 250th St, Bellerose to Clark St: the Q43 to the J or F, about 105 minutes, not a 98-minute walk to Jamaica-179 St (167 minutes). The wait counts the usual gap between buses around the time you asked for, and only buses running then are used. "Avoid buses" still leaves them out (BUG-69, CL-55).
- After getting off a bus or an NYC Ferry boat and walking into the subway, the change no longer says "Wait at the Jamaica-179 St bus stop": it tells you to go to the platform for your train. "Wait at the bus stop" (or ferry landing) is said only when the next ride leaves from one (BUG-80, CL-56).
- Step-free trips no longer try to use an NYC Ferry landing that is blocked that day only to have the trip thrown away at the end: the search now keeps off it from the start, so it can find the best trip the rider can actually use instead (CL-54, BUG-79).
- A trip's walking distance no longer counts the MTA's minimum time for a change as metres walked. Changing at Lexington Av/63 St to 59 St shows the 280 m you walk, not 320 m, and the elevator time on step-free trips no longer adds metres either. So a trip isn't marked as walking more than your limit when it doesn't. Trip times are unchanged (BUG-75, CL-53).
- When a trip that walks along the street between two stations (and so pays a second $3.00) was quickest, the trip planner could hide every trip staying inside the fare gates, so all the choices cost $6.00. A one-fare trip is now always offered beside it when one gets there within the usual slowness limit, and it comes first unless the two-fare trip saves at least 5 minutes. On the 2,150 test journeys, 150 that showed only two-fare trips now also show a one-fare one. Changing from Lexington Av/63 St to the 4/5/6 at 59 St along the street is now priced as the free transfer it is ($3.00, not $6.00) (BUG-71, BUG-72, CL-49).
- Right after the site wakes up (before real times load), a trip from or to a place near an LIRR station but far from the subway (Bellerose, the JFK terminals) no longer says "No subway route found": it plans with the nearest subway stations, and the JFK trip shows the A and the AirTrain. With the LIRR turned on, nearby LIRR stations are still offered (CL-52, BUG-78)
- Changing from the M or Q at Lexington Av/63 St to the 4/5/6 or N/R/W at 59 St (and from Livonia Av to Junius St) now allows the MTA's 5 minutes for the walk along the street, not the 3.7 to 4.4 minutes of walking alone, so a planned connection there isn't one you're likely to miss (BUG-70, CL-48).
- Trips that start on a bus (eastern Queens, say) now also show the best one taking a different train after the bus, for when the first one is delayed: from Bellerose to Clark St, Q43 → F → 14 St → 2/3 next to Q43 → J/Z → A/C. It never needs a second fare when a one-fare choice exists (BUG-68, CL-46).
- Changing from the M or Q at Lexington Av/63 St to the 4/5/6 or N/R/W at 59 St (and from Livonia Av to Junius St) now allows the MTA's 5 minutes for the walk along the street, not the 3.7 to 4.4 minutes of walking alone, so a planned connection there isn't one you're likely to miss (BUG-70, CL-48).
- CX-34 · Added an optional local PostgreSQL check for session reuse, cleanup and reconnects.
- CX-31 · Added offline regression tests for old train, bus and alert records left in memory after refresh.
- Documented offline journey-planning CPU measurements for the five-borough test matrix (CX-29).
- Step-free trips can use NYC Ferry: with step-free on, a ferry trip between landings NYC Ferry marks step-free is offered instead of being silently dropped. Landings without step-free access are still avoided (CL-50, BUG-74).
- At stations with several lines (W 4 St, 125 St, Herald Sq) or behind trains that skip your stop, navigation, journey mode and the trip cards now still find your own live train, instead of falling back to the timetable time because other trains filled the list (BUG-67, CL-45).
- Documented the effect of viewport filtering on train map response size and parse time (CX-32).
- Reliability history reuses recent rows without extra database reads and picks up completed local measurements immediately (CX-03 / CX-04).
- Offline performance checks now finish timing all requests before validating their response bodies (CX-28).
- Simultaneous station-list requests share the first catalog load after startup or a refresh (CX-27).
- NYC Ferry in trip planning: when the ferry is clearly quicker (or you ask for it), trips can ride NYC Ferry's
  boats on their published timetable, with the ferry ticket ($5.00, free changes between ferry routes within
  2 hours) shown on its own, apart from the subway fare.
- Metro-North fares inside the city: trips between Grand Central or Harlem-125 St and the Bronx show the CityTicket
  price ($7.25 peak, $5.25 off-peak), and Bronx-to-Bronx trips the $3.50 fare. Trips beyond the city still say
  "Metro-North ticket" with no price.
- Search quality is now measured against 519 real queries (up from 300), including businesses, borough-qualified
  neighbourhoods, misspellings and out-of-area searches that should find nothing, with pass/fail accuracy and
  latency thresholds so a search regression can't ship unnoticed (MU-02).
- Place search no longer asks the OpenStreetMap Photon service twice for every query — the browser
  only asks directly when our server's lookup is degraded, halving load on a donated service (MU-03).
- Navigation, journey mode and the commute card no longer time your wait on a live train that won't stop where you get off (it skips the stop, ends before it or runs to another branch). They use the next train that does (BUG-66, CL-44).

- Deleting your account now deletes all of it: the server record, your sign-in account, and the saved places, trip history and preferences on this device. If your sign-in is too old, nothing is deleted and your alerts stay on until you sign in again and confirm (MU-10).

- Waiting for a bus with no live time: navigation and journey mode now wait 6 minutes past the timetable time, not 3, before saying "Looks like the Q36 has left", since buses often run a few minutes behind their published times. Trains unchanged; a live bus time always wins (CL-43).
- Arriving on weak GPS: the last walking cue now says the place is close and to look for its entrance or address ("Arrive at 30 Rockefeller Plaza: it's close by. The GPS is weak, so look for the entrance or the address."), instead of the turn advice to check the street sign (CL-42).
- Added a separate Christmas trip comparison for Bellerose to Clark St with transfer and fare checks (CX-35).
- Station boards now hide expired predictions if a refresh stalls or fails at the cache deadline (CX-33).
- CX-30 · Added offline checks for map responses after a failed rebuild, a data replacement and a large JSON response.
- CX-19 · Repeated map requests reuse the static station and line data until its source files change.
- Walking navigation on weak GPS (worse than ±30 m, as between tall buildings): turns are now said by their street ("Coming up: turn right onto West 44th Street", then "... around here. The GPS is weak, so check the street sign.") with no distance and no vibration, instead of "Turn right" at a moment the phone can't place. In simulated walks with ±40 to ±80 m fixes, 9 to 29% of those cues had come more than 40 m before the real corner. Good GPS is unchanged (CL-41).
- Navigation now says whether your train runs express or local, as the trip card already did: on the boarding step ("The A runs express here: it skips 6 stations (B, C stops at every one)"), in the spoken "Take the A train" cue, and on journey mode's boarding card. Only where the MTA's published stopping patterns show a difference (CL-40).
- The "Every stop" page no longer rewrites its own address when it opens with nothing to change; it changes the address only when you pick another line. Aimed at the Firefox Browser-test flake where `/stops/` never finished loading (BUG-40, CL-39). Riders see no difference.
- Shuttle buses for planned work are offered in the first minutes after the site wakes too, when trips use typical times (CL-38b).
- Planned work with free shuttle buses: a trip can now take the shuttle bus across the closed stretch (train to the last open station, shuttle bus, train again), instead of going far around it. The card and navigation say where the shuttle stop is, that it's free, and that its times are estimates (CL-38). Navigation also says "Wait at the bus stop" instead of "Go to the other platform" at a change to a bus (BUG-65), and a trip's ride summary names the bus again ("Q36 bus → F train", not "Bus → F train", BUG-64).
- Timetable builds: a table the child build saved right before its time limit is kept, and an older table is never mistaken for it. The check now compares the file itself (a new file was renamed into place) instead of its timestamp with the clock, which could trail by a few milliseconds and failed CI now and then (CL-24b, `claude/cl-24b-mtime-slack`).
- When a trip says to leave later instead of waiting at a change, it now leaves 2 minutes of spare time at that change (on top of the change time or walk), so a train running a minute or two late still makes the connection. Arrival times don't change (CL-37).
- A trip that rides the subway, then the LIRR or Metro-North, then the subway again now shows the second subway fare ($3 more): leaving the subway for a railroad ride doesn't give a free transfer back in (BUG-63, CL-36). Subway-to-bus and bus-to-bus transfers across the railroad stay free.
- Step-free trips: one broken elevator at Gun Hill Rd or Pelham Pkwy no longer also blocks the other station of the same name. Outages are matched by the elevator's equipment number first, then by name (BUG-62, `claude/bug-62-outage-equipment`).
- Trips no longer tell you to set off early and then wait a long time for a connection: the earlier trains are the latest that still make it (BUG-61). Trips no longer ride past a station both trains stop at, walk, and come back through it (BUG-60). Journey checks grow from 600 to 2,090 (CL-34).
- Behind-the-scenes hardening: the site now only trusts proxy forwarding headers in the deployment
  that actually sits behind that proxy (MU-10). Rate limits and the admin sign-in guard behave
  exactly as before in production.
- Place search keyboard fixes (MU-02): Escape now really closes the suggestions, pressing Enter twice can't pick twice, confirming composed text (IME) no longer picks a suggestion, and arrow keys move through suggestions in the order shown.

- On a trip to or from the JFK terminals, navigation and journey mode now show the AirTrain step as "Take the AirTrain
  to the terminals" (or "to Howard Beach-JFK Airport") with how often it runs, instead of "walk to Terminal 4" or "go
  to the other platform" (CL-32, on top of #44).
- Trips to or from the JFK terminals now say what the AirTrain costs ($8.75, paid at Jamaica or Howard Beach), that
  it's free between terminals and runs every 5–15 minutes, apart from the subway fare. Only the options that use the
  AirTrain say so, and they show an AirTrain step instead of an hour's walk from Howard Beach or Jamaica (15 minutes
  planned, marked not timed: the ride time isn't published). Options that reach the terminals by bus get no note.
- The first trips after the site wakes up (planned with typical times while the timetable loads) also go around planned
  suspensions now: no option rides "no [1] trains between 125 St and 191 St", and a whole-line planned suspension
  closes the line, unless nothing else gets there (CL-33).
- Planned work: a suspension whose stations we can't match no longer closes its whole line in the trip planner; the alert still shows on the trip (CL-28b).
- Step-free trips: when one elevator is out but the MTA lists an identical one beside it that works (for example the five street elevators at 72 St on the Q, or 181 St's three on the A), the station stays usable instead of being avoided. If every twin is out, or the elevators aren't identical, the station is avoided as before (CL-27, BUG-56).
- Trips planned for a time with planned work go around it: when the MTA says there are no trains on part of a line (the usual weekend "no [1] trains between 125 St and 191 St"), no option boards, leaves or rides through those stations on that line, unless nothing else gets there. A whole-line planned suspension now closes the line too (BUG-57, CL-28).
- A station's exit list and the entrance a walk heads for no longer include another station's exits: Herald Sq
  showed Union Sq's stairs at Broadway & 14th St, and Union St (R) an elevator in Greenpoint (CL-31, BUG-59).
- Bus times on days the bundled schedule doesn't reach come from each borough's own usual day, so Staten Island
  keeps its buses and a feed's half-empty first day is never used (CL-30, BUG-58).
- Navigation's missed-connection warning uses the right slack when a change has both a walk between platforms
  and a passage inside one station: the passage is no longer counted twice or left out (CL-29).
- Buses are only boarded and left where the MTA's timetable says they stop: express buses pick up only in the
  outer boroughs, let off only in Manhattan (and the reverse going home), and never stop on highways like the NJ
  Turnpike or the Gowanus Expressway (IN-10 review).
- Express buses (BM, BxM, QM, SIM, X) can now be part of a trip, at the express fare, with a regular-fare choice
  shown beside them.
- Trips never use a suspended line when walking to a nearby station avoids it (CL-06, PR #5).
- Trip planner: when the fastest line isn't the only one, a second line is offered. From Clark St to
  W 42nd St you now see the 2/3 and the A/C (a 5-minute walk to High St), not just the 2 (CL-06, PR #5).
- Station boards omit predictions with no timestamp, over five minutes old or more than one minute ahead. Fresh feeds still appear when other feeds are missing.
- Trips use live train times only when the MTA feed's own timestamp is recent: a feed dated more than a minute ahead of our clock, or not dated at all, now counts as unavailable (the trip says "scheduled") instead of live. Same for the LIRR and Metro-North cancellation feeds (BUG-55, CL-26).
- When the subway timetable build runs long on the small server, the site no longer starts the whole build again inside the web server (which kept it slow and "loading" for over an hour). It uses the table the build already saved, or keeps typical times and retries (BUG-53, CL-24) Health also says which step a running build is in (`phase`, `loading_since`), so a long `loading` explains itself.
- Saved-line alerts: the check that runs from GitHub retries while the site wakes up (up to 5 tries in 6 minutes),
  instead of giving up on the first "502" (BUG-35, CL-25, PR #83).
- Navigation's voice no longer talks over itself: the entrance side is said before the boarding announcement instead of being cut off, a turn interrupts anything less urgent, "rerouting" never cuts off a turn, the same sentence isn't said twice in a row, and speech recovers if the browser pauses or loses it. An entrance straight ahead is said properly in English (CL-23, BUG-52).
- The bus schedule loads as the server starts, so the first trip after the site wakes up can use buses, and health says the schedule is ready (IN-17).
- Deploys: our production version check no longer runs on every push, where it held back Render's automatic deploy (IN-18).
- Docs: what we know about why Render doesn't auto-deploy (BUG-07). "After CI Checks Pass" is already
  on, so the next steps are read-only checks of the GitHub link and moving post-deploy checks off the push
  (`docs/deploy-and-rollback.md` § Auto-deploy, proposal D-006). No change for users. CL-08, PR #6.
- CX-11 — Reuse bundled station JSON and indexed ID and unambiguous name lookups until the station import clears the catalog.
- Step-free trips can use the four Staten Island Railway entrances the MTA lists as "Stair/Ramp" (Great Kills, Arthur Kill); before, they counted as stairs (CL-21).
- Staten Island Railway rides between stations other than St George and Tompkinsville now show as free, as they are.
- Navigation handles a missed train: the arrival time follows the next one you can catch, it warns when that may be too late for your connection and offers another way, and "Missed it?" underground plans from the station you're in (BUG-51, CL-22).
- LIRR trips to and from Nassau and Suffolk now show their ticket price (official 2026 zone fares). Jamaica to Nassau Zone 4 now shows $9.00 peak / $6.75 off-peak; it showed $13.50 / $10.00 by mistake (IN-16).
- Trip plans no longer offer a LIRR or Metro-North train that the MTA's live feed says is cancelled (BUG-41, CL-20). The LIRR and Metro-North schedule data are rebuilt from the MTA's current feeds (23 Dec) with each train's trip id.
- When the Metro-North feed is down, trips no longer say live subway data is missing, and the planner and line reliability figures stop downloading it for nothing (PR follow-up to #17).
- Step-free trips know the street elevator at 55 more stations (Union Sq, Grand Central, Fulton St, Jay St...) and say which corner it's on, instead of "not verified" (BUG-19, CL-16).

- Metro-North on the map: the Hudson, Harlem and New Haven lines and branches with their stations, behind a
  "Show Metro-North" switch. Tap a station for its lines, nearby subway, step-free status and the next trains (live).

- The footer credits the MTA for subway, LIRR and Metro-North data and says the site isn't affiliated
  with the MTA. The live-train map no longer downloads the Metro-North feed it doesn't show (PR #17).
- Metro-North fares inside the city: trips between Grand Central or Harlem-125 St and the city stations to the north
  (the Bronx and Marble Hill) show the CityTicket price ($7.25 peak, $5.25 off-peak), and trips between those stations
  the $3.50 intermediate fare. Trips beyond the city still say "Metro-North ticket" with no price.
- LIRR and Metro-North fares are off-peak all day on the MTA's railroad holidays (New Year's Day, MLK Day, Presidents
  Day, Memorial Day, Independence Day, Labor Day, Thanksgiving and the day after, Christmas); they used to show the
  peak price on those mornings and evenings.
- Metro-North in trip planning (CL-09 stage 2): trips to and from Metro-North stations, and Metro-North
  offered like the LIRR when it's clearly quicker, changing at Grand Central, Harlem-125 St or Marble Hill.
  The card says "Metro-North ticket" with no price: the MTA's Metro-North data has no fares. Appears once
  the built data (`mnr-out-*` branch) is merged.
- NYC Ferry data build (IN-06 stage 1): compiles NYC Ferry's official GTFS (routes, landings, timetable and the fares
  the feed publishes). No change riders can see yet.

- CX-13 — Added an isolated PostgreSQL backup and restore rehearsal.
- Docs: incident levels and a troubleshooting runbook (`docs/runbooks/incidents.md`, IN-82) and a shared release checklist (`docs/runbooks/release-checklist.md`, IN-73).
- Late-evening trips now use the trains, buses and ferries that leave after midnight. Before, some trips planned around 23:30–00:00 found no route or one up to half an hour too slow (BUG-39, CL-15).
- CX-12 — Added offline performance and query regression checks.
- Offline copy: installing the app keeps every page it can reach even if one fails; a deploy or cold-start error shows the last saved page (marked as not live) instead of an error; planned trips no longer pile up copies of the planner page; redirected pages are no longer kept, which Safari refuses to show (IN-60).
- Cancelled trains and stops a train skips are no longer shown on boards or used in trips, as soon as the MTA's live feed says so (BUG-38, CL-14).

- CX-15 — Measured connection reuse and snapshot cleanup in docs/connection-drill.md.
- Ops: `/ops/metrics/` shows how often walking directions fall back to estimates; navigation arrivals and reroutes are now counted (CL-04b, PR #11).
- Metro-North data build (CL-09 stage 1, PR #15): compiles the MTA Metro-North GTFS (6 lines,
  112 stations) for the planner. No change riders can see yet.
- Trips, live trains and departure boards keep the right time on daylight-saving days (14 Mar and
  7 Nov 2027); they would have been an hour out all day (CL-13, PR #16).
- CX-07 — Validated counters now use one atomic insert or increment after #11. Validation remains outside persistence and errors propagate to the walking retry handler.
- CX-09 — Push checks read up to 500 devices at a time.
- CX-10 — The staff metrics view now groups feedback totals after #11. Staff checks, walk rates and latest 50 reports remain unchanged.
- CX-01 — Saved-line alerts now load route favorites once per group of users.
- CI: a read-only "Production version check" after every push to `main` says whether production
  runs that commit, an older one (deploy pending) or one outside `main` (CL-01, PR #12).
- Step-free trips warn that the street walk to or from a station may include steps, until the walking router can avoid them (BUG-32, PR into #2).
- Trips with buses say "Bus times estimated" once the MTA bus schedule we have runs out (CL-02, PR #4).
- After the bus schedule runs out, estimated bus times come from an ordinary week, not from Christmas or New Year's Day (BUG-34, PR #4).
- Buses (CL-02): `/api/health/` says how many days the bus schedule has left (`buses.days_left`,
  `expiring`, `expired`); bus legs whose times come from a stand-in week are marked
  `schedule_outdated`; a daily GitHub job publishes the next MTA bus schedule for review as soon as the MTA does.
- Step-free trips (CL-12): never use a station whose accessible elevator is out (now or scheduled
  during the trip), also from or to an address and on the typical-times planner. Never name a
  stairway as the entrance. Say "outages not checked" when the MTA feed is down or stale.
- Step-free trips are only labelled "Step-free" when verified (PR #2 review): otherwise "Step-free
  not verified" (outages unknown, or no known elevator/ramp entrance) or "Not step-free" (a station
  you picked can't be used without stairs now), with a line saying why. Verified trips come first.
- Docs: [Codex backend backlog](CODEX_BACKLOG.md) with local measurements. No application changes.
- Walking directions keep your place on routes that double back or go around a block, instead of jumping ahead and skipping turns (BUG-46, CL-19).
- Changing trains now takes as long as the MTA says at each station (1 minute across the platform, 3 at most stations, up to 7 where it's a long walk), and longer on step-free trips. Some trips show a later, more honest arrival (BUG-45, CL-18).
- "Arrive by" trips always get there on time, suggest the latest departure, never tell you to leave in the past, and say so when it's too late (BUG-43, CL-17).
- Trips start and end at the station you picked, not a same-named one a few blocks away, and show the walk when they use one (BUG-42).
- Free passages inside a station (Port Authority - Times Sq, 51 St - Lexington Av/53 St) are used as free changes; Herald Sq no longer lists Union Sq's exits (BUG-47).
- Docs: multi-agent coordination files (AGENTS.md, docs/TASKS.md, BUGS.md, DECISIONS.md, HANDOFF.md,
  TEST_RESULTS.md, CHANGELOG.md, ROADMAP.md).
- Docs: Gemini frontend, mobile UX, and map audit + 4-app benchmark + proposed `GM-01`–`GM-12`
  backlog (`docs/GEMINI_BACKLOG.md`); awaiting review, no app code changed.
- Fixed: after the walking router recovers, the app gets real street directions again without reloading the page. An estimated straight-line walk is no longer kept.
- Fixed mobile overflow and clipping on the Accessibility menu, `/map/` bottom sheet, `/plan/` options, and `/lines/` pages (`320px`/`390px`), enlarged mobile tap targets to `44px` (including Nav Settings close), and removed duplicate `Live times` pills on route comparison cards.
- Rider clocks, trip times, arrivals, line charts, planned work calendars, and profile trip history now use New York time (`America/New_York`, DST-aware) regardless of device timezone (PR #244).
- Fixed: on an earlier train than planned, navigation's "get off" alert now comes before your stop. It could come minutes after it.
- Fixed: navigation picks up properly after a subway ride, a reload underground or a lost connection, and a trip you ended stays ended.
- Fixed: when bus times are only estimates, as they will be after the bus schedule ends on 2 Jan 2027, navigation shows "Bus around 8:40 (estimated)" and no longer says the bus is 2 minutes away or has left (A4-05).
- Fixed: navigation no longer picks one of Apple's robotic or novelty voices ("Albert", "Eddy") when the phone has a natural one, for example on a phone set to English (India) (A4-06).
- Fixed: navigation speaks with the device's own voice at normal speed again, as it did at first. The voice the app picks itself, a little slower, is now a choice in navigation settings, "Clear and slower" (A4-07).

## 7f51d9b · deployed (live on 2026-12-20)

Session B release (details in `docs/final-report-2.0.md`): route preview with walking drawn as
blue dots; trip assistant (plain-English requests); routing preferences (no buses / LIRR / ferry,
max walking); commute card both ways; offline last plans; step-free outage notes; Staten Island
Ferry layer; next stops while riding; express/local steps; feedback form; security pass (CSP
enforced, /admin/ guarded); start-up timetable build in a child process.

## Before 7f51d9b

Buses, LIRR and ferry in the planner, live buses on the map, fares, walking kept in the app,
search improvements, line dashboards, analytics, planned work, profile and data export, PWA,
rate limiting: see `git log` and `docs/progress-2.0.md`.
