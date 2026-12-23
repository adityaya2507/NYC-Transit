# Transport modes: what's really supported (audit, 10 Dec 2026)

Rule: a mode is "supported" only when the planner routes on it with real data and tests cover it.

| Mode | Status | Data | What's missing / next step |
|---|---|---|---|
| Subway | **Supported** (timetable + live) | MTA GTFS (supplemented) + GTFS-rt | — |
| Staten Island Railway | **Supported** | in the subway GTFS (route SI) | tested: St George → Tottenville (`test_routing_matrix`) |
| Local and SBS buses | **Supported** (scheduled) | MTA bus GTFS, 5 boroughs + MTA Bus Co, built offline | live times need an MTA Bus Time key (manual sign-up) |
| Express buses | **Fares only** | same GTFS | excluded from routing on purpose (premium fare); fare step-up rules are in `fares.py` |
| LIRR | **Supported** (scheduled) | LIRR GTFS, built offline | live LIRR predictions not used in planning yet (free feed; next step) |
| Staten Island Ferry | **Supported** (published pattern, labelled not live) | NYC DOT published headways | crossing drawn as a straight line; tested Tottenville → Coney Island |
| Walking | **Supported** | OSRM foot (OpenStreetMap) | estimates are labelled; never shown as verified |
| Metro-North | Data build only (CL-09 stage 1, Dec 2026) | free MTA GTFS (`gtfsmnr.zip`), compiled by `build_mnr_data` / `mnr-data.yml` | planner, fares (zones, peak/off-peak), Bronx stations, map layer (stages 2–3) |
| NYC Ferry | Not started | NYC Ferry publishes GTFS (check terms) | separate fare ($4.50 at last check, **verify**), no free transfer to MTA |
| AirTrain JFK | Not started | no GTFS found from the Port Authority; only published frequencies | without published per-trip times it would be invented: needs PANYNJ data; $8.50 fare at last check **verify** |
| PATH | Not started | PANYNJ publishes GTFS | its own fare; mainly NJ, relevant for WTC/33 St trips |
| Roosevelt Island Tram | Not started | no official GTFS; published frequency | MetroCard/OMNY fare, free transfer rules **verify** |
| Citi Bike | Not started | GBFS feed (free, station status) | bike routing + pricing; docks availability is live |
| Cycling | Not started | OSRM bike profile on the same public server | needs its own fair-use review |

Airport trips today: JFK is reached by subway/bus to the nearest stop and a walk (the AirTrain isn't
modelled, and the planner doesn't pretend it is); LaGuardia by the Q70/M60 buses (tested).
