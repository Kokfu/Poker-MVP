# Why carrying opponent profiles across sessions hurt

The 0.40 lock cap recovered much of the cumulative profile penalty
on both matched development schedules. The 300-hand decay estimates
were close to cumulative carryover, with both intervals crossing
zero. The capped arms' comparisons with fresh profiles also crossed
zero. The evidence favors putting too much weight on saved
reads as a contributor to the penalty.

## Matched schedules

The four-arm comparison used 24 sessions of 60 hands per seat
orientation. The expert schedule was development offset 147200 and
the range-expert schedule was 153800. All arms saw the same deals.
Both seats learned during each session. Cumulative carryover kept
both seats' profiles between sessions. Fresh profiles started each
session empty.

Decay weighted completed hands in the solver's opponent action
counts by `0.5 ** (age_in_hands / 300)`. The first 300 hands in the
prior range-expert diagnostic yielded just 19 flop response chances
and 31 turn bet chances for one orientation. The five-session
half-life retained some of that evidence and gave hands 1,200 hands
old one-sixteenth their original weight. The cap used weights of
0, 0.16, 0.29 and 0.40 across the four confidence levels. All four
variant arms verified all 2,880 hands each with zero illegal actions,
engine fallbacks or solver fallbacks. With both flags off, the first
two full session records reproduced exactly for each opponent.

The estimates are paired session differences in bb/100 after
combining the two seat orientations. Intervals use 2,000 percentile
bootstrap draws with statistics seed 91002. The cumulative pool
contains the original and replication schedules and resamples
within each schedule, with equal weight per session. These intervals
describe the variation observed on these development schedules.
Later saved-profile sessions depend on earlier ones.

## Expert

| Contrast | Overall [95% interval] | First half [95% interval] | Second half [95% interval] |
| --- | ---: | ---: | ---: |
| Cumulative minus fresh | −146.14 [−219.88, −70.71] | −173.35 [−284.84, −53.42] | −118.93 [−221.23, −11.01] |
| Cumulative minus fresh, both schedules | −125.96 [−180.98, −71.37] | −138.84 [−225.00, −60.98] | −113.08 [−187.32, −33.37] |
| Decay minus cumulative | −14.92 [−51.78, +22.19] | +3.59 [−43.15, +57.65] | −33.42 [−88.54, +15.34] |
| Decay minus fresh | −161.06 [−231.85, −89.33] | −169.77 [−272.83, −55.92] | −152.35 [−242.07, −60.82] |
| Cap minus cumulative | +103.78 [+53.61, +153.27] | +122.43 [+54.77, +198.75] | +85.13 [+19.12, +152.95] |
| Cap minus fresh | −42.36 [−112.89, +21.09] | −50.92 [−133.60, +25.75] | −33.80 [−146.72, +68.96] |

## Range expert

| Contrast | Overall [95% interval] | First half [95% interval] | Second half [95% interval] |
| --- | ---: | ---: | ---: |
| Cumulative minus fresh | −120.84 [−204.90, −40.24] | −107.66 [−238.41, +22.48] | −134.01 [−236.83, −24.50] |
| Cumulative minus fresh, both schedules | −99.98 [−158.09, −40.64] | −58.77 [−148.82, +26.91] | −141.18 [−215.35, −70.40] |
| Decay minus cumulative | −14.17 [−51.34, +23.09] | −1.14 [−42.87, +47.92] | −27.21 [−83.25, +32.71] |
| Decay minus fresh | −135.01 [−229.95, −46.78] | −108.80 [−265.57, +30.35] | −161.22 [−270.65, −54.34] |
| Cap minus cumulative | +68.33 [+2.31, +135.76] | +76.13 [−32.51, +181.03] | +60.54 [−25.67, +139.21] |
| Cap minus fresh | −52.50 [−126.34, +14.67] | −31.54 [−125.97, +57.93] | −73.47 [−179.18, +34.37] |

The completed range-expert replication adds the final 13 saved
sessions at 153800. The pool pairs the full 24 sessions at each of
116700 and 153800. The early and late comparisons each use 12 from
each schedule. Both original range-expert schedules showed their
largest cumulative penalty in the later half.

## Expert public read

The expert normally reads the solver's earlier public actions in
its opponent adjustment. The current experiment hides that profile
from expert in both orientations and keeps the solver's own input
available. It used 12 sessions per arm at development offset 161000.
Both arms verified all 1,440 hands with zero illegal actions and
fallbacks.

| Contrast | Overall [95% interval] | First half [95% interval] | Second half [95% interval] |
| --- | ---: | ---: | ---: |
| Saved minus fresh, public read off | −85.36 [−154.96, −22.70] | −114.56 [−214.19, −11.01] | −56.16 [−111.34, +0.83] |

Carryover still hurt with the expert's public read disabled. The cap
results implicate the solver's own lock weights. The tested decay
jointly changed estimates and confidence, so its result leaves the
role of stale reads open. A read-enabled replay on offset 161000
would isolate how much the expert's public read contributes.

### Same-deal read-enabled follow-up

The read-enabled replay at 161000 reproduced the read-off runs'
per-seat chip totals and diagnostics in every session, for both the
saved and fresh arms. Each public-read setting gave the same
saved-minus-fresh estimate of −85.36 [−154.96, −22.70] bb/100.
The paired interaction was 0.00 [0.00, 0.00] bb/100 in the full
sample and in each half. The expert's public read contributed no
observed difference on these deals. Together with the cap trials,
this favors excessive solver lock weight as a contributor.

## Results by seat

Each replication starts the solver once on the button and once in
the big blind for every deal. These are the mean changes in bb/100
within each starting seat. The primary paired comparisons above
average the two seats and retain their match-level intervals.

| Opponent | Contrast | Button | Big blind |
| --- | --- | ---: | ---: |
| Expert | Cumulative minus fresh | −132.65 | −159.64 |
| Expert | Cap minus cumulative | +136.76 | +70.80 |
| Expert | Cap minus fresh | +4.11 | −88.84 |
| Expert | Decay minus cumulative | −36.46 | +6.62 |
| Expert | Decay minus fresh | −169.10 | −153.02 |
| Range expert | Cumulative minus fresh | −173.89 | −67.78 |
| Range expert | Cap minus cumulative | +67.32 | +69.35 |
| Range expert | Cap minus fresh | −106.57 | +1.56 |
| Range expert | Decay minus cumulative | −66.79 | +38.44 |
| Range expert | Decay minus fresh | −240.67 | −29.35 |

The cumulative penalty and the cap's recovery against cumulative
both appear in each starting seat. Against fresh, the cap's deficit
is concentrated in the big blind against expert and on the button
against range expert. These descriptive slices warrant retaining
both seats in the draft gate. The replication summaries expose
`seat_a_bb_per_100` for the button and `seat_b_bb_per_100` for the big
blind. The difference between the candidate and control gives each
row above.

## Owner decision

The cumulative comparisons qualify the cap for a formal strength
gate. The paired controls with fresh profiles should remain in that
gate. The draft uses independent blocks and leaves registration and
holdout use for the owner's decision.
[Capped-lock strength-gate draft](carryover-strength-gate-draft-2026-12-01.md)
