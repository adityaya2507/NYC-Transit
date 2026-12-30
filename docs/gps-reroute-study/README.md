# When should walking navigation say "off route"? (N2)

Claude Account 4, 29 Dec 2026. Simulation only: **no phone traces. This is a proposal, not a shipped change.**

## Result

Keep the rule's 1.5x and 80 m limits, but feed them the accuracy the phone reports, not the blended one. Add the phone's heading as a second signal, trusted only after it has agreed with the route for about a minute ("reported + heading").

300 walks per seed, seeds 919 / 2027 (not used for tuning), reported accuracy ±50 m:

| Rule | Straight walk falsely rerouted | Around a corner, falsely | Wrong turn noticed, p50 s | p95 s |
|---|---|---|---|---|
| Today (blended accuracy) | 96 / 93% | 96 / 96% | 50 / 50 | 82 / 86 |
| Reported accuracy only | 16 / 16% | 16 / 19% | 88 / 88 | 122 / 124 |
| Codex's trend rule | 23 / 23% | 24 / 25% | 72 / 72 | 104 / 112 |
| **Reported + heading**, good heading | 16 / 16% | 20 / 22% | **42 / 46** | 94 / 104 |
| **Reported + heading**, poor heading | 22 / 22% | 21 / 26% | 88 / 90 | 122 / 124 |
| **Reported + heading**, no heading | 16 / 16% | 16 / 19% | 88 / 88 | 122 / 124 |

Today's times flatter it: 75 / 71% of its wrong-turn walks had already rerouted by mistake before the turn, and are left out.

## By accuracy: straight walk falsely rerouted, then wrong turn p50 (s)

| Reported | Today | Reported only | + heading, good | + heading, poor |
|---|---|---|---|---|
| ±5 m | 0 / 0%, 30 / 30 | 0 / 0%, 30 / 30 | 0 / 0%, 20 / 20 | 0 / 0%, 30 / 30 |
| ±20 m | 15 / 16%, 40 / 40 | 15 / 16%, 40 / 40 | 15 / 16%, 28 / 30 | 18 / 17%, 40 / 40 |
| ±40 m | 89 / 87%, 48 / 46 | 13 / 15%, 74 / 74 | 13 / 15%, 36 / 40 | 19 / 21%, 74 / 74 |
| ±50 m | 96 / 93%, 50 / 50 | 16 / 16%, 88 / 88 | 16 / 16%, 42 / 46 | 22 / 22%, 88 / 90 |
| ±100, ±160 m | 100 / 100%, not meaningful | 0%, never noticed | 0%, never noticed | 0%, never noticed |

## Weaknesses, all measured

- **Walking straight past a turn:** heading doesn't help. ±50 m: p50 84 / 82 s, the same as reported-only. Your heading still matches the street you came from.
- **A parallel street 80 m away at ±50 m:** never noticed within 200 s in 5 / 6% with good heading, 15 / 14% without. Today it is 0%, but at the price above.
- **Worse than ±80 m:** nothing is ever noticed. That is the documented limit; the page must say that GPS is too weak.
- **If the phone overstates its accuracy by 1.5x:** 75-81% of straight walks reroute falsely at ±20 and ±50 m, whatever the heading. Real traces matter most here.
- About 15% false reroutes remain even at ±20 m.

## Method

- The app's own `filterFix`, `smooth`, `matchRoute` and `offRouteCheck` from the local safety-release merge (these functions are the same on `main` `6651878`). One fix every 2 s, 1.3 m/s.
- GPS error is correlated over 40 s (also checked at 8 s), with 68% of errors inside the reported radius.
- Six walks: straight, around a corner, waiting 2 min at a light, a right-angle wrong turn at 60-180 s, a missed turn, a parallel street. Wrong turns are watched for 200 s.
- Heading: good (sd 20°), poor (sd 60°, slow), biased by 70°, or none. Every rule sees the same GPS walks.
- Settings were chosen on seed 7 only. 180,000 walks reported.

## Before shipping

**Status: experimental, not for release** (Codex's review, 8183444125 on #3).

- One missing heading every 20 s raises the median time to notice a wrong turn at ±50 m from 42 / 46 s to 88 / 88 s.
- Keeping the history across a single missing fix brought it back to 44 / 44 s in Codex's trial. That rule isn't in `study.mjs` yet.
- Still to test: headings that come and go, long gaps, and biased headings.

Real iPhone and Android traces, a better answer for missed turns, and independent review by Codex or Account 3.

    node docs/gps-reroute-study/study.mjs . 300 919,2027
