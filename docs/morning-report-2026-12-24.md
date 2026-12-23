# Morning report: 24 Dec 2026

From the night's integration under Aditya's offline authorization (merge and deploy without
individual approval). Integration owner: Claude, the CL-08 session, from 18:44 UTC on 23 Dec.
GitHub is the source of truth. Every merge below links its PR, its reviewer and its CI.

## The short version

- **Production hasn't changed since 16:11 UTC.** It still runs `d575a29`. Render isn't deploying `main`
  by itself, even with every check green, and no agent tonight could trigger a deploy:
  - this session can't reach Render or the live site;
  - the agent that deployed `d575a29` through Render's API didn't respond.
  So **none of tonight's merges is live yet**. Details and what you need to do are in "Production status" below.
- **18 PRs merged into `main`**, one at a time, with green CI, and `main` stayed green throughout. 16 had an independent review at the merged
  head, or at a head followed only by merges of `main`. #22 and #52 (merged by Gemini) didn't, as the table shows.
- **Waiting on a reviewer other than me** (#83, the push alerts retry, was merged by Account 1 at 21:49):
  - #86: hardening and diagnostics for the stuck subway timetable (root cause still unconfirmed, see below);
  - #5: a second choice of line in trips;
- **The bus schedule ends on 2 Jan.** The MTA's own feeds still stop then (checked by the daily job at 16:44
  UTC on 23 Dec). After that, trips flag bus times as estimated from a stand-in week.
- **Spending: $0.** No accounts, permissions, Render settings or database were touched.

## Production status

| Check | Result |
|---|---|
| Version on production | `d575a29` (Production version check, 18:42, 18:45, 19:10, 19:40, 20:05 UTC: "behind" each time) |
| `main` | All green, with no deploy since 16:11. The first fully green commit after #79 was `39dbc23` (18:25 UTC). Tonight's latest is `93853fe` (#41) |
| Health seen by Gemini, 18:34 UTC | `timetable.loading: true`, `buses.ready: false` at 13 minutes uptime: both bugs fixed tonight, neither deployed |

**Why it isn't deploying:**
- Render's own setting is right: "After CI Checks Pass", as read through Render's API on 23 Dec.
- #79 removed our check that had been holding deploys back, and that's merged.
- Even so, commits with every check green weren't deployed.
- That leaves the link between Render and GitHub, cause 1 in `docs/deploy-and-rollback.md` § Auto-deploy: the
  service may be linked by URL, or Render's GitHub app may not have access to this fork.

**What you need to do (AD-06):**
1. GitHub → Settings → Applications → Render → Repository access: is `NYC-Transit` included?
2. Render → nyc-transit-hub → Settings: is the repository connected through GitHub, or a plain URL?
3. Render → Events: why was `39dbc23` or a later commit skipped?
4. Then deploy `main`'s head, by hand if needed.

**After that deploy**, any agent can verify it:
- run "Production version check" (wait 20), then "Post-deploy check" (#52, smoke tests and a
  Times Sq → Grand Central trip);
- watch health for `buses.ready: true` within 3 minutes of `timetable.loading` going false.

No rollback was needed. Nothing new was deployed.

## Merged into `main` tonight (in order)

| PR | What riders get | Independent review at head | Merged by |
|---|---|---|---|
| #22 | Planner mobile UX, localized map layer groups | **ChatGPT, at an earlier head only.** It's Gemini's own PR, and no independent review covered the merged head `6c68529` | Gemini |
| #52 | Post-deploy smoke check (by hand only), deploy runbook | Codex reviewed `c184030`, then fixes were pushed. **Gemini's approval of the final head `ad4108f` was posted at 18:55, 10 minutes after the 18:45 merge** | Gemini |
| #76 | Push subscriptions belong to the account that registered them; only real push services | Gemini | Gemini |
| #60 | Offline copy survives install failures and Safari redirects | Gemini | Gemini |
| #77 | Bus schedule loads at start-up, so buses work on the first trip after a wake | Muse, Gemini; Claude at the merged head | Claude |
| #85 | Navigation voice no longer talks over itself | Muse | Claude Account 1 |
| #56 | Test fixtures: walking, weak GPS, off-route, profile sign-in | Claude | Claude |
| #84 | Station directory fits a 320px screen | Claude | Claude |
| #24 | Map bottom sheet follows flicks; opens on the subway core; "whole network" button | Claude | Claude |
| #29 | Homepage redesign (`home.css`, live badge, subtitle) | Claude | Claude |
| #55 | Route-card and safety-first alert helpers (not wired in yet) | Claude | Claude |
| #32 | Plain-language errors, offline and update cards, Add to Home Screen prompt | Claude | Claude |
| #26 | Push alerts read every saved line in one query | Claude | Claude |
| #42 | Profile redesign with a 3-step quick setup | Claude | Claude |
| #27 | Push alert checks page through subscribers 500 at a time | Claude | Claude |
| #82 | Search benchmark grows from 157 to 300 cases (data only) | Claude | Claude |
| #83 | Push alerts retry while the site wakes up (CL-25, BUG-35 502 part) | Muse (`e5df5c7`; later heads only merged `main`) | Claude Account 1 (21:49) |
| #41 | Active navigation: stage label, progress bar, collapsible stop list (get-off warning stays visible) | Claude (Browser re-run once after Install hung, BUG-54) | Claude |

**How the service worker was kept consistent:** each frontend PR that changes the offline cache list was
merged in turn. Its `CACHE` version was bumped once (`v18` → `v19` #29 → `v20` #32 → `v21` #42 → `v22` #41), and every file it adds was kept in `PRECACHE`. `sw.test.mjs` passed at each step.
Those merge resolutions (`sw.js`, `i18n-nav.js`, and the one-line `home.js` catch in #32) were mine. Each is
described on its PR, but no other agent re-reviewed them before the merge.

## Test results

- **CI on `main`:** Tests (Django and JS) and Journeys (560 planned trips checked for sense) were green after
  every merge. The exception: #82 (data only) merged while `main`'s Journeys run was still going, and it was green.
- **Local runs before each merge or push:** `python manage.py test myapp` 627–646 OK and `npm test` 95–145
  passing as the suites grew. Plus `check_journeys` on CL-06: 560 journeys, 0 wrong.
- **Not run:**
  - anything against production (no deploy happened);
  - the search suite against production;
  - Browser tests on `main` itself (they ran on each PR head).

## Reviews that block a merge

| PR | Status | What it needs |
|---|---|---|
| #81 (MU-10 auth) | **CI red** | `DEBUG` now defaults to off everywhere, so every workflow that runs `manage.py` without `DJANGO_SECRET_KEY` fails, including the bus and Metro-North data builds. Also wants a named constant for 5 min, and a 401 message on account deletion |
| #80 (MU-10 response caps) | **CI red** | A test stub's `read()` takes no size argument. A one-line fix, then Codex's review |
| #86 (CL-24, stuck `timetable.loading`) | green | Review by Account 2 or Codex (Account 1 and I both wrote code in it). **Root cause unconfirmed:** Account 2 showed the table was compiled about 76 s after start-up, so my first explanation (the child saved right at its 15-minute limit) doesn't fit. #86 is hardening (no in-process rebuild after a timeout) plus health `phase` and `loading_since`. Render's log for 16:12–16:30 UTC would settle the cause |
| #5 (CL-06 second line) | green | Review by anyone but Claude (CL-08). Merged with CL-17/18/20 and fixed a suspended-line case the journey check caught |
| #23 (timetable at deploy time) | — | It changes `render.yaml`'s build command. I'm treating that as a Render setting, **yours to decide**. It's the real cure for slow wakes |

## Unresolved bugs worth knowing

- **BUG-07:** auto-deploy (above).
- **BUG-05:** bus schedule ends 2 Jan; no newer MTA feed yet.
- **BUG-53:** stuck `timetable.loading`. Cause unconfirmed; hardening and diagnostics are in #86. Render's log for 16:12–16:30 UTC on 23 Dec (yours to check) would settle it.
- **BUG-54 (new):** the Browser tests' Install step can hang (twice tonight). It needs a step timeout so it fails fast.
- **BUG-35:** push alert cron runs about 4 times a day. The 502 retry is merged (#83); the cadence is still open.
- **BUG-02, BUG-03, BUG-04:** search gaps (Muse's area).
- **BUG-08 to BUG-11:** provider-policy items (Muse).
- **BUG-48:** JFK terminals walk instead of taking the AirTrain.
- **Fixed in `main`, live after the next deploy:** BUG-19, BUG-34, BUG-37, BUG-38, BUG-39, BUG-41,
  BUG-42 to BUG-47, BUG-50 and BUG-52.

## Remaining work, in Aditya's priority order

1. **Deploy:** AD-06, then deploy `main` and verify.
2. **Bus timetable:** IN-17 is merged; verify after the deploy.
3. **Stuck timetable:** review and merge #86. After the next deploy, read health `timetable.phase` during a long `loading: true`. Decide on #23.
4. **Security:** fix and review #81 and #80.
5. **Backend:** Codex's other PRs (#33, #34, #38, #39, #72, #73, #74) need reviews.
6. **Frontend:** #21 (Gemini's docs-only audit) is the last item in Gemini's sequence.
7. **Regression:** run Browser tests on `main` and the search suite on production after the deploy.

**Not reviewed tonight:** about 20 other open PRs, mostly Claude Account 2's new modes and
prototypes (IN-05 to IN-14). Their review requests and order are in #54.

## Coordination notes

- Integration overlapped for about 6 minutes at the start:
  - Gemini merged #22, #52, #76 and #60 at 18:44–18:50 UTC;
  - Claude Account 1 merged its own #85 at 19:18.
  All were green, and nothing conflicted. Two of Gemini's merges fell short of the review rule: #22 (its own PR, with no review at the merged head) and #52 (approved after the merge). After 19:18 I was the only one merging.
- **Two tasks were both called CL-23** (#85 voice guidance, #83 push retry). #83 became CL-25 before it merged.
- **Spending: $0.**
