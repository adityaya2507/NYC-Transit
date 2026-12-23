# LIRR fares (IN-16)

Checked 23 Dec 2026. Code: `myapp/fares.py` (`LIRR_ZONES`, `LIRR_ZONE_PEAK`, `LIRR_ZONE_OFF_PEAK`, `lirr_price`).
Tests: `myapp/test_lirr_zone_fares.py`.

## Sources
- **Prices:** "MTA/Long Island Rail Road Station Fares, effective January 4, 2026" (https://www.mta.info/document/194866):
  one-way peak and off-peak for every pair of zones 1, 3, 4, 7, 9, 10, 12, 14. "For trips within Zones 4-14, Peak and
  Off-Peak fares cost the same." Read from the PDF's text; the table is symmetric, which confirms the row/column reading.
- **Stations by zone:** "Long Island Rail Road – Proposed Fares, Zones & Stations" (https://www.mta.info/document/186866),
  the 2026 fare-change materials. That document is the proposal, but its proposed prices equal the adopted chart's
  (Zone 1–4 $13.50 / $10.00, Zone 3–4 $9.00 / $6.75), and the fare change didn't move stations between zones.
- **Within the city:** CityTicket $7.25 peak / $5.25 off-peak for any one-way LIRR trip in Brooklyn, Queens and Manhattan
  (2026 fares press release; already in `fares.py`). Where the chart is lower (Zone 3 to Zone 3: $6.00 / $4.50), the
  lower fare is shown. Far Rockaway (Zone 4, in Queens) keeps the city price to city stations.

## What changed for riders
- **Jamaica is Zone 3.** It was listed in Zone 1, so Jamaica to Nassau Zone 4 showed $13.50 / $10.00 instead of
  $9.00 / $6.75.
- Every LIRR station the planner uses now has a price (Nassau and Suffolk included), except the Hillside yard stop.
  Before, only city trips and Zone 1 ↔ Zone 4 had one.

## Limits
- Peak is judged from the ride's own time and direction (`lirr_peak`); for rides that don't touch a city terminal this
  is an approximation, and only matters for trips touching Zones 1 or 3 (outer zones cost the same at any time).
- One-way tickets only; no monthly, weekly, senior or on-board (higher) fares.
- Re-check when the MTA announces the next fare change (the 2026 chart is the latest found on 23 Dec 2026).
