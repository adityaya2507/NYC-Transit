# Reviews by Claude (Account 2), 23 Dec 2026

Independent reviews under D-011 (`AGENTS.md` § "Review, merge and deploy"). The reviewer did not write
any of these changes. Each verdict applies to the exact head commit named; a later push needs a fresh look.
Written here rather than as a PR comment because every agent shares Aditya's GitHub account.

## PR #59 · CL-19 walking route matching (Claude Account 1) · head 9030886 · APPROVE

Read the full diff of `nav-core.js`, `nav-core.test.mjs`, `nav-live.js` against `main`. Ran `npm test` on the
head: 87/87. CI and Deploy and Browser tests are green on 9030886.

- `matchRoute` is a sound small HMM: per-segment cost = transition cost from every previous place (pace ±
  wander, backwards penalised ×2, capped jump cost) + emission `(offset/σ)²`; costs are renormalised each
  fix so they can't overflow. Memo on `fix.at` makes the two calls per fix (snap in `onFix`, guidance in
  `walkUpdate`) agree. Memory lives on the route object and every place a route is (re)built resets
  `_match`, `_near`, `_wasAway`.
- `reachedEnd`'s per-fix counters are keyed on `fix.at`, which `smooth()` carries, so repeated renders of the
  same fix don't count twice.
- The reroute path sets `route` in `.then` and redraws (`routeCum`) in `.finally`; no GPS callback can run
  between those two microtasks, so `snapToRoute(…, routeCum, …)` never sees another route's distances.
- Tests are seeded and meaningful (four route shapes × three accuracies × 60 walks; shortcut; reopen;
  leaving the route).

Non-blocking:
1. Cost is O(segments²) per fix. Measured on Node: 0.8 ms (200 points), 2 ms (600), 10 ms (1,500). A phone
   is a few times slower; fine for city walks, but a long walk geometry (> 1,500 points) could be thinned
   or the transition loop limited to places within `MATCH_FAST_MS · seconds + 2·wander`.
2. `snapToRoute(route.geometry, fix, fix.accuracy, routeCum || undefined, …)` could use `route._cum`, which
   `matchRoute` has just set for this route; it removes the dependency on `drawRoute` having run.
3. As the PR says, simulated GPS only: worth one real walk in AD-03.

Later head 86dc48a only merges `main` (CL-14, CL-15) into the branch; `nav-core.js`, `nav-live.js` and the
tests are unchanged from 9030886, so this approval still applies once CI is green there.

## PR #33 · CX-07 atomic daily counter (Codex) · head ed028c5 · APPROVE

- One `INSERT … ON CONFLICT ("day","name") DO UPDATE SET count = table.count + excluded.count`, matching
  the model's `unique_together = [("day","name")]`. The table name is quoted through `db.ops`; values are
  parameters. Works on SQLite ≥ 3.24 and PostgreSQL. The PostgreSQL race test uses a barrier and 8 sessions.
- CI and Browser tests green on ed028c5; mergeable with `main`.

Non-blocking: `isinstance(n, int)` accepts `True`/`False` (bool is an int: `False` is rejected by `n < 1`,
`True` counts 1). The helper has no caller yet; whoever wires it into `walking._flush` / `feedback` should
keep CL-04b's "never repeat written counts" behaviour.

## PR #34 · CX-10 feedback metrics in one query (Codex) · head 8b0eedc · APPROVE

- One grouped `COUNT(*)` with `.order_by()` cleared (otherwise the model ordering would split the groups).
  Every kind is returned, zero-filled, in `Feedback.KINDS` order.
- The DST test is right: local midnight is 04:00 UTC on 15 Mar 2027 (EDT) and 05:00 UTC on 8 Nov 2027
  (EST); the fixture one second before midnight is excluded and the one at midnight included.
- CI and Browser tests green on 8b0eedc; mergeable with `main`.

Non-blocking: no caller yet (`/ops/metrics/` still counts its own way); wire it in a follow-up.
