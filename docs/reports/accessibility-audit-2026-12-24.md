# Accessibility data audit: 24 Dec 2026 (CL-35)

Every subway station the MTA lists as fully accessible was checked against our entrance data
(`myapp/data/exits.json`), the MTA elevator list (`myapp/data/elevators.json`) and the outage-matching
rules in `myapp/accessibility.py`. Repeat with `python scripts/accessibility_audit.py` (read-only, no network).

## Findings

| # | Finding | Count | Effect for riders | Action |
|---|---|---|---|---|
| 1 | Accessible, but no step-free entrance known (no elevator or ramp in the entrance data and no street elevator in the MTA list) | 7: 181 St (A), Canarsie-Rockaway Pkwy, Coney Island-Stillwell Av, Harlem-148 St, Middle Village-Metropolitan Av, Rockaway Park-Beach 116 St, St George | Trips through them are graded "step-free not verified" (CL-12), never "step-free". Honest, but these are big accessible terminals | Data gap (continues BUG-19). Fill from the MTA entrance dataset or by hand with sources |
| 2 | Accessible station whose listed elevators don't reach every line's platform | 1: Coney Island-Stillwell Av (elevators listed for the D only; F, N, Q also stop) | None today: an outage blocks the whole station, and boarding is allowed on any line | Check the MTA list; the station is fully accessible in reality |
| 3 | Accessible, with no elevator in the MTA list at all, so outages can only match by station name | 11 (mostly Staten Island Railway ramps, Avenue H, Park Pl) | Name matching only; works while names are unique | None |
| 4 | **One outage name matches two or three stations whose lines overlap** | 4 names: 36 St (D/N/R Brooklyn, M/R Queens), 7 Av (F/G, B/Q, B/D/E), Gun Hill Rd (2/5, 5), Pelham Pkwy (2/5, 5) | An outage at one blocks the other(s) too, so step-free riders get unneeded detours or "no step-free route". Errs safe, never sends anyone to a broken elevator | **BUG-62**: match by the outage's equipment number first when it's in the MTA list, then by name. After #90 (which changes the same function) |
| 5 | Not fully accessible, but with a street elevator listed | 6: 28 St (6), 49 St, 50 St (C/E), 86 St (4/5/6), Court Sq-23 St, Spring St (C/E) | Treated as not step-free (safe) | None. Partly accessible stations stay off step-free trips |

## Full output

```
subway stations 493 fully accessible 164

1) accessible, no known step-free entrance: 7
    146 181 St ['A'] Manhattan
    138 Canarsie-Rockaway Pkwy ['L'] Brooklyn
    58 Coney Island-Stillwell Av ['D', 'F', 'N', 'Q'] Brooklyn
    436 Harlem-148 St ['3'] Manhattan
    108 Middle Village-Metropolitan Av ['M'] Queens
    203 Rockaway Park-Beach 116 St ['A', 'H'] Queens
    501 St George ['SI'] Staten Island

2) accessible, some lines' platforms not reached by any listed elevator:
   1
    58 Coney Island-Stillwell Av lines ['D', 'F', 'N', 'Q'] no elevator for ['F', 'N', 'Q'] elevators for ['D']

3) accessible, no elevator in the MTA list at all (outages can only match by name): 11
    523 Arthur Kill ['SI']
    48 Avenue H ['Q']
    138 Canarsie-Rockaway Pkwy ['L']
    507 Dongan Hills ['SI']
    513 Great Kills ['SI']
    436 Harlem-148 St ['3']
    108 Middle Village-Metropolitan Av ['M']
    141 Park Pl ['FS']
    203 Rockaway Park-Beach 116 St ['A', 'H']
    501 St George ['SI']
    522 Tottenville ['SI']

4) outage name collisions (one outage name -> several stations with overlapping lines):
    36 St [('32', ['D', 'N', 'R']), ('272', ['M', 'R'])]
    7 Av [('240', ['F', 'G']), ('41', ['B', 'Q']), ('277', ['E', 'B', 'D'])]
    Gun Hill Rd [('421', ['2', '5']), ('444', ['5'])]
    Pelham Pkwy [('424', ['2', '5']), ('445', ['5'])]
   total 4

5) stations not marked accessible but with a street elevator listed:
   6
    404 28 St ['6'] Partially ADA accessible
    10 49 St ['N', 'R', 'W'] Partially ADA accessible
    162 50 St ['C', 'E'] Partially ADA accessible
    397 86 St ['4', '5', '6'] Partially ADA accessible
    274 Court Sq-23 St ['E', 'F'] Partially ADA accessible
    168 Spring St ['C', 'E'] Partially ADA accessible
```
