# What we accept from the walking router (A4-03)

Claude Account 4, 29 Dec 2026. Offline, with made-up router answers. **The live router was not queried, so how often these happen is unknown.** No fix is included.

**Update, 30 Dec, `main` at `e8d8bf4`: #287 (Account 2) fixed W1, W2 and W3.** The same made-up answers, run again:

| # | Now |
|---|---|
| W1, W2 | Refused: no walk is shown across the water |
| W3 | Not shown as checked: the app gives an estimate |
| W4 | **Still open:** the 26 km route is accepted as a checked walk |

An end may still be up to 250 m from the point asked for (`MAX_SNAP_M`). A route that stopped 200 m short was accepted as checked.

The rest of this page describes the code before #287.

`walking.py` treats any `code: "Ok"` answer as a checked street route: solid line, turn-by-turn, cached for 7 days on the server and a day on the phone.

| # | Router answer | What we return | Severity (proposed) |
|---|---|---|---|
| W1 | A step with `mode: "ferry"` | A checked walk; the mode is dropped | P1 |
| W2 | The start moved 1,250 m to the nearest path (Governors Island to the Battery) | A checked walk whose line starts 1,287 m from the rider | P1 |
| W3 | The end moved 420 m | A checked walk that stops 404 m from the door | P1 |
| W4 | A 26 km route between points 2.3 km apart | A 333 min walk; the 5 km limit checks only the straight line | P2 |

**Why it matters for the water-crossing fix (#270):** its land check runs only when we estimate. When the router answers, W1 and W2 can still show a walk across water as checked.

- **W1 is plausible:** a published copy of OSRM's foot profile gives ferries a speed (`route_speeds = { ferry = 5 }`). Whether the public server we use does the same is unconfirmed.
- **W2 and W3 are detectable:** OSRM reports how far it moved each end in `waypoints[].distance`. We never read it.

## Two different checks

- **Endpoint land check (`landmass`):** are both ends on the same land? It knows nothing about streets.
- **Legal footpath check:** is this a path people may walk? We have none. We rely on OpenStreetMap through the router, and on `airtrain.no_walk` at JFK.

A pass on the first says nothing about the second, so "checked route" means "the router returned it", no more.

## Data that looks fine

- All 2,058 station entrances sit on a known land mass.
- Rounding points to 4 decimals moves an entrance by 3.9 m (median), 6.9 m at most. That is enough to reach the other side of a narrow street, but not the wrong block.

## Proposal (all in `walking.py`, no provider change)

1. Refuse a route with any step whose mode isn't walking.
2. Refuse, or label, a route when either end moved more than about 100 m. Pick the limit from real parks and piers.
3. Refuse a route longer than a set limit, or many times the straight line.
4. Don't cache refusals. Clear the cached answers at deploy (a restart does this on the server).

Controls it must keep: Brooklyn Bridge, George Washington Bridge, City Island, Wards Island footbridge, large parks, piers and ferry terminals.
