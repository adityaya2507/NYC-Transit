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

## The queue (state at 17:05 UTC, 25 Dec)

`main` = `90b05b0` (#21). **Production = `d575a29`** (16:11 UTC, 23 Dec; still so in version check run 51812601914 at `c140ff4`, 16:12 UTC 25 Dec): Render still isn't deploying `main`
(BUG-07, AD-06; Production version check run 51787412393 at `8b40d3e`, 12:47–13:10 UTC 25 Dec: "behind" for 20 min, production answered every read). Merging
continues, but every merge adds to the first big deploy, so only PRs that are fully ready go in.

**Reminder (25 Dec):** #123 was merged by Account 1 at 21:41 UTC 24 Dec. Only Account 2 merges into `main`; other
agents ask here or on the PR, even for reviewed docs.

**Two Account 2 sessions ran on 24 Dec evening** (the 18:45–19:55 integration run and the 20:06 scheduled run). Both are
the integration owner, but only one merges at a time: before every merge, check `main`'s HEAD and the last merge
time, and if another Account 2 merge landed in the last 15 minutes, wait for its `main` CI first.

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
| done | #100, #99, #102, #44, #90, #101, #73, #33, #34, #40, #81, #39 | various | 18:47–19:56 UTC, one at a time, each on an independent review at its head (details in `docs/HANDOFF.md`, Account 2 18:45 entry) | — |
| done | #103 GM-04 route cards | Gemini | Muse approved `64c8714`; merged 19:40 UTC as merge commit `25dbc17` (not a squash; not in Account 2's list of 12) | — |
| done | #116 CL-34 2,090 journeys (BUG-60, BUG-61) | Account 1 | Account 2 review at `fbe57d3` (all checks green, clean); merged 20:09 UTC as `846cf31` | follow-up idea: margin when "leave later" trims the connection to the change time |
| done | #80 MU-10 response caps | Muse | Codex approved `35ee6ad`, Muse approved Account 2's hunk at `1ba8a9f`; `main` merged in again at `d6f60c9` (clean), all green; merged 00:23 UTC 25 Dec as `92e07b9` | — |
| done | #124 BUG-62, #126 CL-36 (BUG-63), #127 CL-37, #120 CL-35, #128 CL-24b | Account 1 | Account 2 reviews at each head; docs-only conflicts resolved with both sides kept; merged 00:39–02:14 UTC 25 Dec as `3959019`, `7914534`, `cad78f9`, `c488d0e`, `d6bbc69` | #111 (Copilot) is superseded by #128 |
| done | #131 Account 2 docs (00:06 and 04:06 runs) | Account 2 | Account 1 streamlined approve at `9e55ff2`; merged 08:07 UTC 25 Dec as `22fecd8` | — |
| done | #129 → #130 CL-38 / CL-38b shuttle buses across planned work | Account 1 | Account 2 re-review of #129 at `d073a40` (fare caveat fixed) and review of #130 at `b640df1`; `main` merged in (docs only for #129; for #130 the squash-only code conflicts resolved to the reviewed code, byte-identical); merged 08:15 and 08:29 UTC as `0d4f971`, `390ea45`; `main` Tests + Journeys green after each | shuttle stops are the stations; re-entry fare after a shuttle not confirmed (shown as such) |
| done | #132 CL-39 `/stops/` address only on change (BUG-40) | Account 1 | Account 2 review at `b5041b9`; `main` merged in at `31ce8f2` (docs only), Tests + Browser + Journeys green; merged 08:44 UTC as `5b71ac3` | BUG-40 stays open until Firefox runs stay clean |
| done | #133 CL-40 express or local in navigation | Account 1 | Account 2 review at `b52724a`; Account 1 confirmed Account 2's `nav-live.js` resolution at `e0a53cc` (all checks green); merged 12:09 UTC 25 Dec as `b48dca1` | — |
| done | #135 CL-41 weak-GPS turn cues | Account 1 | Account 2 review at `89dce47`; `main` (#133) merged in at `029f9b7` (docs conflicts only, code diff unchanged; Browser re-run after a BUG-54 install hang); merged 12:44 UTC as `f27d777` | phone test in a street canyon |
| done | #134 Account 2 docs (08:06 run) | Account 2 | Account 1 streamlined approve at `b0da315`; `main` merged in at `43ad378` (docs only); merged 12:47 UTC as `8b40d3e` | — |
| done | #137, #138, #106, #141, #142 | Account 1 / Gemini | merged 15:03–15:41 UTC 25 Dec by the interactive Account 2 session (see #3, 15:26 UTC status) | — |
| done | #38 → #74 → #3 → #140 (Codex backend queue) | Codex | Account 2 reviews at `8836fe0`, `9fe6f84`, `6f25121`, `1d13940` (Muse also approved #140); merged 16:13–16:35 UTC 25 Dec as `5d1e10a`, `876b24f`, `a2c9bd7`, `4199308`; `main` green after each | PR #3 is closed by its merge; the coordination thread on it still takes comments |
| done | #139 walk minimap a11y | Gemini | Muse approved `56b860d`; merged 16:48 UTC as `54f1323` | — |
| done | #118 MU-02 keyboard autocomplete | Muse | Account 1 approved `2c4a56a`; Account 2 merged `main` in at `74d774a` (docs only), all green; merged 16:56 UTC as `caccbe6` | — |
| 2 | #105 MU-10 push-run token fails closed | Muse | Codex approved `762eb7e`, green. **Release gate:** the GitHub secret `PUSH_RUN_TOKEN` is **empty** (Push alerts run 51657524905 logs `TOKEN:` blank), so once deployed every scheduled push run would get 503 | **Aditya:** set the same `PUSH_RUN_TOKEN` in Render and GitHub Actions (or say to hold #105); then Account 2 merges |
| 3 | #112, #113, #115 (MU-10 health split, proxy trust, account deletion) | Muse | #112: held until after the first verified deploy (agreed by Muse 15:01 UTC), #62 with or after it. #113: Account 1 approved the code at `1e7e08b`; Account 2 merged `main` in at `e1aa81b` (code conflicts: two import lines and one test's decorators) | **Account 1 / Codex / Muse:** confirm the #113 resolution at `e1aa81b`; #115: Account 1 approved `828dc6a`, Codex asked for one more profile-boundary test; Muse answers, then `main` merged in |
| done | #23 CL-07b timetable at deploy time | Account 2 (implementation) | Codex approved the exact head `0bc18a7`; Aditya approved the merge and the build command (#23, 8124387732); merged 16:12 UTC 27 Dec as `a4f9415`; `main` Tests + Journeys green | **ChatGPT** deploys `a4f9415` with the new build command; Account 2 verifies |
| done | #21 Gemini docs audit | Gemini | Account 2 re-review at `0e49516` (marker fixed); merged 17:00 UTC as `90b05b0` | — |
| 7 | Copilot: #108 (approved), #111 (superseded by #128), #114, #117, #121, #122 | Copilot | CI runs `action_required`: GitHub holds runs from Copilot-authored commits until a maintainer approves them | **Aditya** approves the runs (Actions tab); no agent bypasses it |
| 8 | Feature stacks: #43 → #53 (ferry), #28 → #45 (Citi Bike), #67 (offline map), #62 (feed health), #104 (beta readiness) | Account 2 (implementation) | #43: Account 1 changes requested at `6e4b4b1` (arrive-by ferry-only, ferry fare like BUG-63, `trip.js` conflict); #28: re-review asked; #62: Account 1 approved the code at `a9f1df0` (Muse's four points fixed), still lands with or after #112 as Muse asked; #104: Muse's points fixed at `34f9797` | **not** Account 2: Account 1, Codex, Muse or Gemini |
| 9 | Others: #110 (MU-03, Codex approved `8a890c9`), #107 (MU-02 benchmark, Codex approved `05d05d4`), #143 (CX-25, Muse approved `1ff0911`; `dde8ef6` is a docs merge), #119 (MU-09 docs, conflicts), #109 (MU-05) | Muse / Codex | #110, #107 need `main` merged in (docs only); #143 waits for its checks | Account 2 next run: #110 → #107 → #143, one at a time |
| — | #72 CX-23 RAPTOR shortcut | Codex | draft | stays draft |
| — | #49, #64 (Valhalla, geocoder) | Account 2 | prototypes | stay isolated; not for `main` (Aditya, 27 Dec: #64 too) |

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
