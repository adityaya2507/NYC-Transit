# MU-01 — Independent audit summary

**Status:** Prepared by Muse for team review.  
**Audit date:** 20 December 2026  
**Repository baseline:** `7f51d9b` for the application audit; coordination documents subsequently landed on `main` at `e745910`.  
**Production baseline reported in `docs/HANDOFF.md`:** `7f51d9b`.

> **Publication note:** This is the public version. It intentionally omits exploit details, sensitive reproduction steps and precise locations for unremediated security issues. Those details should remain in a private channel until fixes are merged and deployed. Public entries below describe the required hardening outcome, not how to abuse the current system.

## Executive summary

NYC Transit Hub is a mature Django application rather than a superficial prototype. It already includes timetable routing, live subway information, bus and LIRR schedule integration, Staten Island Ferry information, multi-provider place search, walking directions, journey navigation, accessibility settings, offline support, Web Push, six languages and a substantial automated test suite.

The main risks are correctness and trust at decision points:

1. **Accessibility safety:** step-free routing and elevator-outage handling need a dedicated safety pass. Claude owns this work.
2. **Live-data correctness:** cancelled/skipped services, live/scheduled merging, departure-board filtering and freshness labels need regression coverage.
3. **Transfer realism:** transfer allowances should reflect station size, vertical movement, platform relationship, mode and step-free needs.
4. **Search trust:** exact address matches, branch disambiguation, autocomplete selection and provider degradation need stronger guarantees.
5. **Journey coherence:** loading, timeout, retry, walking totals, arrival arithmetic and stale-route states need end-to-end invariants.
6. **Security and privacy hardening:** several defence-in-depth improvements are required; details are deliberately generalised in this public summary.
7. **Offline reliability:** precache failures and stale-data labelling should never fail silently.
8. **Provider and hosting ceilings:** donated public endpoints and the free hosting tier are suitable for a small beta, not unrestricted growth.
9. **Documentation trust:** privacy/terms publication, attribution and documentation consistency need completion before promotion.

The isolated test run passed **362 Django tests** and **76 Node tests**. That is a strong baseline, but the audit found important behaviours not covered by the current suite.

## Recommended sequence

### 1. MU-01 — Publish this audit and reconcile the board

- Add the sanitised audit to `docs/audit-muse-2026-12.md`.
- Reconcile every finding with `docs/BUGS.md` and `docs/TASKS.md`.
- Keep sensitive security detail out of the public repository.
- Record test evidence in `docs/TEST_RESULTS.md` and the handoff in `docs/HANDOFF.md`.

### 2. Security remediation

Muse-owned hardening work should cover, at outcome level:

- stricter validation and ownership checks for user-registered notification endpoints;
- deployment-aware handling of forwarded client information;
- separation of public liveness from detailed diagnostics;
- tighter browser security policy where practical;
- fail-closed production configuration;
- authentication, rate-limit and notification fan-out resilience;
- CI least-privilege permissions and pinned actions (existing MU-05);
- dependency and supply-chain review.

Acceptance criteria should be written as defensive invariants and regression tests. Public PR descriptions should describe the hardening and tests without providing an exploitation recipe for the pre-fix behaviour.

### 3. Search reliability

Existing board tasks MU-02, MU-03 and MU-04 should be treated as one reliability programme:

- **MU-02:** rerun and extend the 157-query search benchmark; make accuracy thresholds fail the suite rather than only report them.
- **MU-03:** remove duplicate provider requests and bring Photon, Nominatim, tile and walking-router usage within provider policies.
- **MU-04:** fix exact-address ranking, branch/address display, ambiguous-result handling, autocomplete selection stability and degraded-provider behaviour.

Search acceptance criteria should include exact house-number/street preference, visible branch addresses, no silent auto-pick of an approximate result, stable keyboard selection after asynchronous reordering, one provider request per debounced query where applicable, and short-lived caching of degraded partial results.

## Findings register (public wording)

| Area | Public finding | Suggested owner |
|---|---|---|
| Step-free routing | Step-free entrance and elevator-outage behaviour requires a safety-focused correction and golden tests. | Claude |
| Realtime data | Cancelled trips, skipped stops, live/scheduled cutoffs and board filtering need correctness fixes and fixtures. | Claude, Muse tests |
| Transfers | Flat transfer allowances can produce unrealistic connections; station/platform/mode-aware allowances are needed. | Claude |
| Entrances/exits | Entrance choice should account for line, platform, direction, restrictions and walking geometry. | Claude |
| Planner UX | Slow route requests need progress, timeout, retry/cancel and stale-response protection. | Claude/Muse tests |
| Journey arithmetic | Walking time, distance, exit time, waiting time and arrival time must reconcile. | Claude/Muse tests |
| Search ranking | Exactness and ambiguity need explicit handling; wrong branch/address auto-picks must be prevented. | Muse |
| Search providers | Duplicate requests, policy-sensitive fallback behaviour and degraded-result caching need correction. | Muse |
| Arrive-by/calendar | Deadline, next-service-day, holiday and daylight-saving cases need explicit handling and tests. | Claude |
| Planned work | Stop-level suspensions and skipped stops should affect routing or be clearly demoted/labelled. | Claude |
| Bus/LIRR | Coverage limits, schedule freshness, live-data status and fare completeness should be explicit. | Claude |
| Walking | Street names, manoeuvre semantics, entrance endpoints, map framing and recovery from estimated routes need improvement. | Claude/Muse tests |
| Map preview | Route preview should reduce unrelated clutter and avoid geometry that implies false connections. | Claude |
| Offline | Precache failure, stale responses, saved-plan age and tile limitations must be visible and recoverable. | Muse/Claude |
| Privacy | Deletion, clear-device-data, retention, privacy policy and terms need to match implemented behaviour. | Muse |
| Security | Defence-in-depth hardening is required across notification registration, diagnostics, proxy handling, browser policy, configuration, authentication and rate limits. Details withheld publicly until remediation. | Muse |
| Providers/licensing | OSM tiles, Photon, Nominatim, OSRM, Overpass and GeoSearch usage need policy-safe limits and a scale plan. | Muse + Claude |
| Performance | Cold starts, planner CPU, payload size and polling bandwidth need budgets and measurements. | Claude/Muse |
| Modes/coverage | Metro-North, PATH, NYC Ferry, Citi Bike, AirTrain and Tram remain coverage gaps; do not invent times where no reliable feed exists. | Claude |
| Product gaps | Cross-device sync, commute-grade alerts, true offline planning and native capabilities are later-phase work. | Team |
| Documentation | README/docs contradictions, attribution/About information, root licence and brand guidance need reconciliation. | Muse |
| CI/supply chain | Workflow permissions, action pinning, dependency review and test gates need strengthening. | Muse |
| Regression coverage | Search, routing invariants, entrances, realtime edge cases, calendar cases and map framing need CI gates. | Muse |

## Existing board mapping

- **BUG-08 / MU-03:** duplicate Photon requests.
- **BUG-09 / MU-03:** Nominatim policy-sensitive autocomplete fallback.
- **BUG-10 / CL-03 + MU-03:** OSM tile scale and policy.
- **BUG-11 / CL-04 + MU-03:** walking-router restrictions.
- **BUG-12 / MU-05:** GitHub Actions permissions.
- **BUG-13 / MU-06:** documentation contradictions.
- **BUG-02 / MU-02 + MU-04:** missing businesses and search coverage.
- **BUG-03 / MU-04:** intermittent “No places found”.
- **BUG-04 / MU-04:** address-dash formatting.
- **BUG-05 / CL-02:** bus timetable expires **2027-01-02**; Claude owns the refresh.
- **Step-free safety:** Claude owns the routing correction; Muse can add regression tests once the interface and expected behaviour are agreed.

## Board additions from MU-01

The following Muse tasks were added to `docs/TASKS.md` by this audit write-up:

1. **MU-10 — Security remediation programme:** defensive invariants and tests, with sensitive detail kept private until deployed. This is Muse's next task after MU-01.
2. **MU-11 — Regression invariants:** realtime correctness, journey coherence, offline reliability and search/provider budgets, coordinated with the component owners.
3. **MU-12 — Privacy/terms publication:** behaviour-accurate deletion/clear/retention wording, attribution and About information.

Search reliability follows security remediation through MU-02, MU-03 and MU-04.

## Test evidence from the audit

- Django system check: passed.
- Migration drift check: no changes detected.
- Temporary SQLite migrations: passed.
- Django tests: **362 passed**.
- Node tests: **76 passed**.
- Static collection: passed.
- Tests ran in an isolated disposable environment with dummy credentials, temporary SQLite, mocked/disabled external services and networking disabled during test execution.
- No production credentials, production database or production deployment were accessed or changed.

## Limitations

- Physical iPhone/Android behaviour, VoiceOver/TalkBack, real-street walking and bus-riding alerts still need device testing.
- Console-only settings such as branch protection, Firebase restrictions and hosting configuration require owner verification.
- Live findings should be rechecked against the deployed commit before fixes are closed.
- Provider terms and prices must be rechecked before any scale or purchasing decision; no paid service is approved by this audit.
