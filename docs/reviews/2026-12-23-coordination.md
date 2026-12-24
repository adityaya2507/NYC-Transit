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

## The queue (state at 00:30 UTC, 24 Dec)

`main` = `2e9d893` (#86). **Production = `d575a29`** (16:11 UTC, 23 Dec): Render isn't deploying `main`
(BUG-07, AD-06). Merging continues, but every merge adds to the first big deploy, so only PRs that are
fully ready go in.

| # | PR | Owner | State | Next step (who) |
|---|---|---|---|---|
| done | #86 CL-24 timetable hardening + `phase` diagnostics | Account 1 / CL-08 | merged 00:10 UTC 24 Dec, reviewed by Account 2 at `2b705ec` | read `timetable.phase` after the next deploy |
| 1 | #81 MU-10 auth hardening | Muse | Tests and Journeys red at `c5cd335` (DEBUG default) | Muse fixes; Codex or Account 1 reviews |
| 2 | #80 MU-10 response caps | Muse | Tests red at `be98e0d` (stub `read()` arity) | Muse fixes; Codex reviews |
| 3 | #73 CX-22 arrival freshness | Codex | green; Muse approve, Account 1 **changes requested** at `5091e7a`; conflicts with `main` | Codex |
| 4 | #33 → #34 CX-07 counter, CX-10 metrics | Codex | green; Muse "approvable in substance" at the heads; both conflict with `main` (`feedback.py`) | Codex merges `main` in, #33 first; Muse re-checks |
| 5 | #23 CL-07b timetable at deploy time | Claude | changes `render.yaml`'s build command | **Aditya decides** (Render setting) |
| 6 | #5 CL-06 second line | CL-08 session | green at `7d02540`; Muse's request-changes was at `ad2edb4` | Muse re-reviews at the head |
| 7 | #88 CL-26 live feed clock, #78 CL-22 missed trains | Account 1 | green, no review yet | Codex or Muse |
| 8 | Gemini frontend: #21 (docs audit) | Gemini | green; reviewed at an older head `02b6257` | re-check at `fa9cea2` (docs-only rule) |
| 9 | Feature stacks: #50, #44, #31 → #43 → #53, #28 → #45, #67 | Account 2 (implementation) | green, need reviews at current heads; #50 was approved by Account 1 at `0ce1576` (now `d6eb963`) | **not** Account 2: Account 1, Codex, Muse or Gemini |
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
timetable, under 2 minutes after a cold start. Still to do: the same in production after the next deploy.
