# CX-43 · Gaps in a single line's observations

With test dependencies installed, run from the repository root

    python docs/sparse-history/replay.py
    python docs/sparse-history/replay.py --require-parity

The first command passes on 321ea84. The second adds a proposed rule that
observations of F alone should never change the disruption statistics for A.
**It exits 1 on the 35 and 120 minute cases.** Claude Account 1 owns the
decision about whether the 30-minute threshold applies per line or network-wide.

The replay calls the normal snapshot writer with measurements disabled, then
the resolved Django reliability view with and without a route. Each comparison
uses two disjoint one-day windows with the same relative A observations.
A reports delays at both ends. Only the recovery control also reports good
service at minute five. Both endpoints include F. The second window fills every
otherwise empty five-minute interval with F alone.

| Separation | Control episodes / longest minutes | With F filling gaps |
| --- | ---: | ---: |
| 25 minutes | 1 / 30 | 1 / 30 |
| 30 minutes | 1 / 35 | 1 / 35 |
| 25 minutes with recovery | 2 / 5 | 2 / 5 |
| 35 minutes | 2 / 5 | 1 / 40 |
| 120 minutes | 2 / 5 | 1 / 125 |

At 10aa14a, sample counts and line statistics agreed across both views in all
ten windows. In reliability._episodes a missing route still advances the
previous timestamp. A five-minute network cadence can therefore hide hours of
missing line data. The last sample contributes five minutes in both cases.

If the owner adopts per-line continuity, require both commands to pass and
verify sparse history before release. If network continuity is intentional,
document the assumption for chart users and revise the proposed assertion.
This synthetic SQLite replay measures behavior only. It cannot establish how
often a line is absent in real feeds. No application change or deployment.
Roll back the replay by reviewed revert.
