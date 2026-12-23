# Metro-North fares: what the MTA publishes, and what NYC Transit Hub can safely use

Investigated 23 Dec 2026 for CL-09 (Aditya: keep the fare unknown until an official, reliable source
is integrated; never invent fares; never put railroad tickets in the OMNY total).

## What exists

| Source | What it gives | Machine-readable? |
|---|---|---|
| Metro-North GTFS (`gtfsmnr.zip`) | Stations and timetable. **No fare_attributes, no fare_rules; `zone_id` is blank for every stop** (checked on the 23 Dec build) | yes, but no fares |
| mta.info "Metro-North Railroad" fares page | Ticket types (one-way, weekly, monthly, day pass…) and the **peak definition**: weekday trains arriving NYC terminals 6–10 a.m. or leaving 4–8 p.m., plus (Metro-North only) weekday trains leaving Grand Central 6–9 a.m. Everything else, weekends and holidays is off-peak | no (web page) |
| mta.info fare PDFs effective 4 Jan 2026 (to/from Grand Central and Harlem-125 St, "intermediate" fares) | Zone-by-zone prices per ticket type: peak and off-peak one-way, onboard, senior, child, weekly, monthly | no (PDF tables) |
| mta.info 2025/2026 fare-change pages | **Every one-way ticket within New York City costs the CityTicket price**: $7.25 peak, $5.25 off-peak (since 4 Jan 2026). The app already uses this rule for the LIRR (`fares.LIRR_CITY_*`) | no (web page), but a single rule |

## What we can do without inventing anything

1. **In-city Metro-North trips (both ends in NYC): implementable from an official rule.** Same CityTicket
   price as the LIRR within the city, peak or off-peak by the official definition. This needs a list of
   which Metro-North stations are inside NYC. That has to come from an official source (the zone PDFs list
   the stations in the city zones), not from coordinates, and it should be checked into the repo with its
   source and date, like `LIRR_ZONE_*` in `fares.py`.
2. **Trips leaving the city: keep "Metro-North ticket, price not shown".** Zone prices exist only in PDFs.
   Hand-copying a zone table would be accurate on the day but goes stale silently at every fare change, and
   the stations' zones aren't in the GTFS. Only do this if Aditya accepts a maintained copy with a check date
   and a test that fails once the effective date is over a year old.
3. **Never** add any railroad price to the OMNY total. The trip shows "$3.00 + Metro-North ticket", as it
   does for the LIRR today.

## Status

- In code now (PR #17): Metro-North legs are `fare_paid: null`, the trip says "Metro-North ticket", and the
  OMNY total excludes it.
- Next: (1) above as a separate PR, once the station-to-city-zone list is taken from the official PDF.


## Update 23 Dec 2026: in-city fares implemented (CL-09d)

Official sources, checked 23 Dec 2026:

- **mta.info CityTicket page** (`/fares-tolls/lirr-metro-north/cityticket`): one-way CityTicket on one railroad within NYC
  without changing direction, **$7.25 peak / $5.25 off-peak**. On Metro-North, **a change of direction at Fordham or
  Harlem-125 St needs two tickets**. Onboard purchase carries a surcharge (not modelled; the app tells riders to use
  TrainTime or a machine).
- **"MTA Metro-North Railroad Intermediate Fares, effective January 4, 2026"** (`mta.info/document/194936`): Zone 2 is
  Yankees-E 153 St, Morris Hts, University Hts, Marble Hill, Spuyten Duyvil, Riverdale, Melrose, Tremont, Fordham,
  Botanical Garden, Williams Bridge, Woodlawn, Wakefield. **Zone 2 ↔ Zone 2 one-way: $3.50** (no peak price).

`fares.py` rules: both ends in Zone 2 → $3.50. Both ends in the city with one in Zone 1 (Grand Central, Harlem-125 St) →
CityTicket by period. Anything leaving the city → still "Metro-North ticket", no price. Each change of direction starts a
new ticket. `omny_total` keeps railroad tickets out of the OMNY figure.

Known approximation: peak is judged from the rider's own time at the city end (exact at Grand Central; within minutes at
Harlem-125 St). The leg says "(peak)" or "(off-peak)", so riders can see which price was used.

Holidays (mta.info/fares-tolls/lirr-metro-north and mta.info/fares-and-tolls/metro-north-railroad, checked 23 Dec
2026): "Off-peak fares are valid all day" on New Year's Day, Martin Luther King Jr. Day, Presidents Day, Memorial Day,
Independence Day, Labor Day, Thanksgiving, the day after Thanksgiving and Christmas, on **both** the LIRR and
Metro-North. `fares.railroad_off_peak_holidays(year)` computes these by rule (third Monday of January, etc.) and
`mnr_peak` / `lirr_peak` treat them as off-peak, using the New York date at the city end of the ride. The pages don't
mention observed weekdays when a holiday falls on a weekend (for example Independence Day 2027 is a Sunday), so only
the holiday's own date counts; a weekend date is off-peak anyway. Re-check if the MTA publishes an observed-day rule.

Zone 2 is not "the Bronx": Marble Hill is in Manhattan. The rider-facing text says "intermediate fare between city
stations north of Harlem-125 St". Re-check both sources at every fare change; `test_mnr_fares` pins the station names.
