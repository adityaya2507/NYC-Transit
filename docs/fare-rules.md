# Fare rules: what the planner charges, and where each rule comes from

CL-74 (ChatGPT's sprint item 5 on #3). `myapp/fares.py` prices every trip; `myapp/test_fare_audit.py` checks 67
combinations against the rules below, each row naming its source. Checked 29 Dec 2026 by Claude (Account 1).
When a fare changes, update the constant in `fares.py`, this page and the table together.

| Rule | Value used | Source | Effective | Checked |
|---|---|---|---|---|
| Subway, local, Limited, Rush and Select bus fare | $3.00 | [MTA: subway and bus fares](https://www.mta.info/fares-tolls/subway-bus); NYCT Passenger Tariff | 4 Jan 2026 | 29 Dec 2026 |
| Express bus fare | $7.25 | same | 4 Jan 2026 | 29 Dec 2026 |
| Free transfers | one, within two hours: subway↔local bus, local bus↔local bus (another route), express→local or subway, express↔express (another route); local or subway→express pays the difference | [Passenger Tariff](https://www.mta.info/document/195636), Section V; MTA fares page | 4 Jan 2026 | 29 Dec 2026 |
| Leaving the subway and coming back | a new fare, unless it is the free transfer to a bus in between or one of the two out-of-system transfers | MTA fares page; [Special Transfer Rules](https://www.mta.info/document/195641), Appendix I | 4 Jan 2026 | 29 Dec 2026 |
| Out-of-system subway transfers | Lexington Av/59 St ↔ Lexington Av/63 St; Junius St ↔ Livonia Av; within two hours | Special Transfer Rules, Appendix I | 4 Jan 2026 | 29 Dec 2026 |
| Staten Island Railway fare | $3.00, collected only at St George and Tompkinsville | Passenger Tariff, Section III (SIR at the base fare); fare control: MTA (`fares.py` docstring) | 4 Jan 2026 | 29 Dec 2026 |
| **SIR ↔ subway** | **free transfer within two hours of the SIR or subway fare**: from St George over the ferry to any subway station is the one free transfer (BUG-102) | Passenger Tariff, Section VI | 4 Jan 2026 | 29 Dec 2026 |
| SIR ↔ local bus; express bus → SIR; SIR → express (step-up) | free; free; pays the difference | Passenger Tariff, Section VI | 4 Jan 2026 | 29 Dec 2026 |
| Staten Island bus → SIR → ferry → Lower Manhattan | the SIR, then a listed Lower Manhattan subway station or the M15, M20 or M55, free on the bus fare | Special Transfer Rules, Appendix IV(1) (CL-61) | 4 Jan 2026 | 26 Dec 2026 |
| Subway or Manhattan bus → ferry → SIR → Staten Island bus | the SIR from St George, then a listed Staten Island bus, free | Special Transfer Rules, Appendix IV(3) (CL-61) | 4 Jan 2026 | 26 Dec 2026 |
| Staten Island Ferry | free; uses no transfer | [NYC DOT](https://www.nyc.gov/html/dot/html/ferrybus/sif-traveler-info.shtml) | — | 29 Dec 2026 |
| NYC Ferry | its own ticket ($5.00, its GTFS); changes within 120 minutes free; no transfer to or from OMNY | NYC Ferry GTFS `fare_attributes.txt`; ferry.nyc ticket rules | 19 Oct 2026 | 23 Dec 2026 |
| LIRR and Metro-North inside the city | CityTicket $5.25 off-peak, $7.25 peak; their own ticket, no transfer to or from OMNY | `fares.py` (`LIRR_CITY_*`, `MNR_CITY_*`), `test_lirr_zone_fares.py`, `test_mnr_fares.py` | 4 Jan 2026 | 23 Dec 2026 |
| AirTrain JFK | $8.75 on entering or leaving at Jamaica or Howard Beach, free between terminals. Shown beside the OMNY fare; the whole fare when the trip is only the AirTrain (CL-70) | [Port Authority](https://www.jfkairport.com/transportation/airtrain); MTA JFK guide (`airtrain.py`) | — | 23 Dec 2026 |
| Replacement shuttle bus | free, and the train after it goes on as the same fare (not confirmed on an official page) | D-014 | — | 25 Dec 2026 |
| Weekly cap | $35 subway and local bus; $67 including express | MTA fares page | 4 Jan 2026 | 29 Dec 2026 |

**Not modelled:** reduced fares, Fair Fares, group express rides, courtesy passes, paper transfers, and the cap across
a rider's other trips. The weekly cap is reported, never applied to a single trip.
