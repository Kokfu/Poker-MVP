# Three-session opponent-action window strength gate draft

For owner review after the development comparison. The candidate
retains the preceding three sessions of opponent action counts and
learns during the current session. The solver keeps the existing
showdown model, action menu, confidence thresholds and CFR budgets.
The experiment does not affect the production Coach setting.

The 12-session development comparison was inconclusive against
both cumulative and fresh profiles. Keep this protocol in draft
pending evidence from another development schedule.

## Arms and independent blocks

- Candidate with the three-session action-count window.
- Baseline with the current cumulative action counts.
- Fresh-profile control that starts each session empty.

For `expert` and `range_expert`, run 12 independently initialized
blocks of eight 60-hand sessions per arm. Each session is replayed
in both seat orientations using the same deals across arms. A block
starts with empty profiles. The saved arms retain state between
sessions only inside that block. That gives 96 paired sessions and
11,520 individual hands per arm and opponent. Start both seats at
10,000 with blinds 50/100.

The duplicate CLI's `pair` game rules and verification should back
the study. Before registration, extend or wrap its schedule runner
to reset at block boundaries and carry the intended profiles inside
each block. Verify that the candidate and cumulative baseline produce
identical complete session summaries for the first four sessions
of each block. Freeze the source revision, entire seed manifest and
configuration before opening the holdout. An approved future run must
use `--seed-set holdout` on fresh, checked offsets. Offsets remain
unassigned in this draft.

## Measurements and pass rule

The primary contrast is candidate minus cumulative baseline in bb/100
over sessions 5–8 of each block, with equal weight for the two opponents.
Pair by block, session, orientation and deal. Use 2,000 paired block
bootstrap resamples and statistics seed 91002. Report both opponent
intervals and the pooled interval. Show all-session results and candidate
minus fresh results as well.

Register a pass only if the pooled primary 95% lower bound exceeds zero,
each opponent's lower bound exceeds −60 bb/100, and the pooled
candidate-minus-fresh lower bound exceeds −60 bb/100. Require zero
illegal actions, engine and solver fallbacks, and deal mismatches.
The block design keeps learning-dependent sessions together in each
resample. With 12 independent blocks and an assumed 200 bb/100 standard
deviation in block differences, a planning approximation gives 80%
power for a difference of roughly 162 bb/100 at the two-sided 5% level.
Expect a wide interval for smaller effects.

The six arms total 69,120 individual hands. At 2–7 minutes per paired
session, plan roughly 10–34 hours with two concurrent block workers
and one BLAS thread each, subject to available memory. Run a timed
development block before committing the final protocol. The owner
decides whether the cost is warranted after reviewing the development
variant. No holdout data were used for this draft.
