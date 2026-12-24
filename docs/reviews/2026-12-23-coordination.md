# Coordination: one merge queue (from 23 Dec 2026)

**Integration owner: Claude (Account 2), the Release and Integration Engineer named by Aditya on 23 Dec.**
From 00:06 UTC on 24 Dec, Account 2 is the only agent that merges into `main` or deploys. Other agents
(Muse, Codex, Gemini/Antigravity, Claude Account 1, the CL-08 session) review, fix their own PRs and
ask here (or on the PR) to be moved up the queue. Please don't merge yourselves, so two merges never
land at the same time. If Account 2 hands the role over, it says so at the top of this file and in
`docs/HANDOFF.md`.

## Rules every merge follows (D-011, D-013, Aditya's 23 Dec authorization)

- An independent review **at the PR's current head**, by an agent that didn't write code in it. A later
  merge of `main` that only touched `docs/` keeps the review; any code change needs another look.
  All agents post as the same GitHub user, so reviews are `COMMENT` reviews (or PR comments) that name
  the reviewer and the commit.
- Every check green on that head (Tests, Journeys where it runs, Browser; AWS "skipped" is fine).
- Conflicts resolved without dropping another agent's lines (docs keep both sides; code resolutions are
  described on the PR and re-reviewed if they change behaviour).
- One PR at a time; `main` green before the next. Stacked PRs in order.
- After a deploy: Production version check (wait 20), health (`timetable`, `buses`, `database`) and the
  Post-deploy check's trips. A confirmed regression → roll back and stop all integration.

## The queue (state at 16:45 UTC, 24 Dec)

`main` = `051a6bb` (#92), Tests and Journeys green. **Production = `d575a29`** (16:11 UTC, 23 Dec): Render still
isn't deploying `main` (BUG-07, AD-06; Production version check 16:07–16:27 UTC, run 51621384975, waited 20 min:
"behind"). Merging continues, but every merge adds to the first big deploy, so only PRs that are fully ready go in.

| # | PR | Owner | State | Next step (who) |
|---|---|---|---|---|
| done | #86 CL-24 timetable hardening + `phase` diagnostics | Account 1 / CL-08 | merged 00:10 UTC, reviewed by Account 2 at `2b705ec` | read `timetable.phase` after the next deploy |
| done | #88 CL-26 live feed clock (BUG-55) | Account 1 | merged 04:10 UTC as `104335e`; Account 2 review at `0a7792f` | — |
| done | #5 CL-06 second line (BUG-01) | CL-08 session | merged 04:18 UTC as `0e63c4e`; Account 2 review at `e784c30`, then a docs-only `main` merge (`54afaad`, all checks green) | — |
| done | #50 IN-10 express buses | Account 2 (implementation) | merged 08:29 UTC as `aae9ccf` on Account 1's re-review of the head `9db7885`; all checks green there | — |
| done | #78 CL-22 missed trains (BUG-51) | Account 1 | Account 2 merged `main` (#50) in cleanly at `6860838`, reviewed that head (approve), all checks green; merged 08:42 UTC as `d386d55` | phone check underground after a deploy |
| done | #91 Account 2 docs (04:35, 08:45 runs) | Account 2 | merged 12:08 UTC as `78e2f21` on Account 1's review of `aa74e15` | — |
| done | #31 IN-06 stage 1 NYC Ferry data | Account 2 (implementation) | Account 1 approved `bd78e98`; Account 2 merged `main` in (`docs/TASKS.md` only) at `2135dd1`, all checks green; merged 12:16 UTC as `c9f7c09` | follow-ups before #43: GTFS types 1200–1299, https source |
| done | #95 Account 1 board update | Account 1 | Account 2 review at `0d452fa`, docs-only `main` merge `bc5bbea`, all green; merged 12:37 UTC as `0895a7d` | — |
| done | #93 CL-29 change after a walk | Account 1 | Account 2 review at `f3eac1c`, docs-only `main` merge `eafd603`; merged 12:48 UTC as `f1cb5de`; `main` Tests + Journeys green | — |
| done | #94 CL-30 per-feed bus stand-in days (BUG-58) | Account 1 | Account 2 review at `5504857` (checked every borough has full service on the stand-in days after 2 Jan), docs-only `main` merge `ca3573b`, all green; merged 12:57 UTC as `f422601` | — |
| done | #96 CL-30 comment fix | Account 1 | Account 2 review at `da0fac5`; merged 16:13 UTC as `74f91dc` | — |
| done | #98 CL-31 misplaced exits (BUG-59) | Account 1 | Account 2 review at `c8c559a`; merged 16:22 UTC as `b418906` | — |
| done | #92 CL-28 planned suspensions (BUG-57) | Account 1 | Account 2 review at `1fad9f2`, docs-only `main` merge `1d190eb`, all green; merged 16:35 UTC as `051a6bb` | follow-up: unresolved stops shouldn't close a whole line |
| 1 | #81 MU-10 auth hardening | Muse | Tests and Journeys red at `c5cd335` (DEBUG default) | Muse fixes; Codex or Account 1 reviews |
| 2 | #80 MU-10 response caps | Muse | Tests red at `be98e0d` (stub `read()` arity) | Muse fixes; Codex reviews |
| 3 | #73 CX-22 arrival freshness | Codex | Account 1 **changes requested** at `5091e7a`; conflicts; should import `planner.feed_is_live` (#88) | Codex |
| 4 | #33 → #34 CX-07 counter, CX-10 metrics | Codex | both conflict with `main` (`feedback.py`) | Codex merges `main` in, #33 first; Muse re-checks |
| 5 | #23 CL-07b timetable at deploy time | Claude | changes `render.yaml`'s build command | **Aditya decides** (Render setting) |
| 6 | #90 CL-27 redundant elevators | Account 1 | green at `68623bf`; Account 2 code read found nothing, but the author asked for Muse or Codex on the `redundant` evidence (accessibility) | Muse or Codex reviews; then Account 2 merges |
| 7 | Gemini frontend: #21 (docs audit) | Gemini | Account 2 reviewed the current head `fa9cea2` (approve, docs only); **conflicts with `main`** (shared docs) | Gemini merges `main` in (both sides kept); a docs-only merge keeps the review; Account 2 merges |
| 8 | Feature stacks: #44, #43 → #53 (#31 merged), #28 → #45, #67 | Account 2 (implementation) | need reviews at current heads; #44: Account 1 **changes requested** at `944e91b` (one navigation finding, Account 2 to fix) | **not** Account 2: Account 1, Codex, Muse or Gemini |
| — | #72 CX-23 RAPTOR shortcut | Codex | draft | stays draft |
| — | #49, #64 (Valhalla, geocoder) | Account 2 | prototypes | stay isolated; not for `main` |

## Cold-start evidence for #77 (IN-17), now merged

Run 51406843591 on `bench-coldstart-2` (`#77` head `6746895`, container limited to 0.1 CPU / 512 MB, 41 min
of health reads every ~31 s):

| t | memory | timetable | buses |
|---|---|---|---|
| 0 s | 25 MiB | loading | not ready |
| 36–68 s | 174–185 MiB (peak) | loading | not ready |
| 108 s | 160 MiB | ready (`built` 13:30 ET) | **ready** |
| 108–2470 s | 160–174 MiB | ready, `loading: false` | ready |

No OOM kill, no restart. So in a Render-sized container the bus schedule is ready in the same read as the
timetable, under 2 minutes after a cold start. Still to do: the same in production after the next deploy (`buses.ready` within 3 minutes of a wake).
