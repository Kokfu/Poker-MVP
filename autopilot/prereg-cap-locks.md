# Pre-registration for capped opponent-profile locks

Written before any holdout deals were played. The frozen source revision is
`903592964241c719cbb902621f4a0eaeaf2064b5`. The registration commit adds only this document. Run the gate
in a separate, clean, detached Git worktree at that commit.

## Arms and duplicate deals

- Candidate keeps cumulative profiles within a block. After the first
  session its lock weights are 0, 0.16, 0.29 and 0.40.
- Baseline keeps cumulative profiles within a block and uses the current
  weights 0, 0.30, 0.55 and 0.75.
- Fresh control uses the current weights and starts every session with fresh
  profiles.

Start each block with empty profiles. Use the baseline weighting for all arms
in session 1. Profiles update within a session, so a shared weighting lets
the two cumulative arms begin session 2 with the same learned state in
both seat orientations. The candidate applies its capped weights for
sessions 2–8. Session 1 is excluded from all reported comparisons and
must have matching results and diagnostics across arms.

Play `solver_adaptive` against `expert` and `range_expert`, with their normal
public reads. Use the same paired deal and seat-swap rules as
`simulation.duplicate_cli pair`, through the checkpointed
`simulation.cap_gate` runner. The three arms replay the same deals. Reset
stacks to 10,000 chips each hand, use blinds of 50/100 and 100 opponent
equity iterations, and keep the two seat orientations' profiles separate.

## Size and seed manifest

For each opponent, play eight independent blocks of eight sessions of
60 hands in each seat orientation, per arm. The schedule totals 384 paired
sessions and 46,080 individual hands.

Use `--seed-set holdout`. Each block uses a half-open range of 480 consecutive
offsets beginning at the listed start plus 480 times its zero-based block
index. The holdout seed base is 7,000,000. The resulting inclusive hand-seed
ranges are 16,000,000–16,003,839 for expert and 16,020,000–16,023,839
for range expert. The prior expert-family range starting at offset
9,010,000 lies between them. Reviewed `ROADMAP.md`, `autopilot/` and
`DESIGN_OPPONENT_MODEL.md` for the selected ranges and prior offsets before assigning them.

```json
{
  "source_revision": "903592964241c719cbb902621f4a0eaeaf2064b5",
  "seed_set": "holdout",
  "blocks": 8,
  "sessions": 8,
  "hands": 60,
  "offsets": {
    "expert": 9000000,
    "range_expert": 9020000
  }
}
```

## Analysis and decision

The primary outcome is candidate minus baseline in bb/100 over sessions
2–8. Average session differences within each matched block, average the
blocks within each opponent, and give the opponents equal weight for the
pooled result. Use two-sided 95% percentile intervals from 2,000 paired
bootstrap draws of whole blocks within each opponent with statistics seed
91,002.

Pass only if the pooled primary lower bound is strictly above 0, both
opponents' primary lower bounds are strictly above −60 bb/100, and every
arm records zero illegal actions, engine fallbacks, solver fallbacks and
deal mismatches. The full schedule, initial profile checks, and first-session
parity must verify. Report the primary estimates and intervals for each
opponent and the pool.

Use the same procedure to report candidate minus fresh and baseline minus
fresh. Those comparisons are descriptive and do not enter the pass rule.
A separate test would be needed before turning off profiles. Coach uses the
current weights by default throughout this run. Resume interrupted work
from the same frozen schedule and checkpoints. Do not rerun, extend or
retune this holdout after results are available.

## Precision and compute cost

With a planning block standard deviation of about 65 bb/100 for the
primary contrast, the pooled standard error is about 16.25 bb/100.
The planning 95% half-width is about 32 bb/100. The approximate smallest
detectable pooled effect at 80% power and a two-sided 5% threshold is
46 bb/100 under that variance assumption. The actual analysis uses the
paired block bootstrap and applies the opponent margins as well.

The complete development timing run took 10,403.34 seconds (2 hours 53 minutes) for one block per opponent on one worker. The measured two-block pace scales to approximately 23.1 hours on one worker or 11.6 hours on two at the same per-worker throughput. The runner uses two workers only if at least 4 GiB of physical memory is available at launch. Each worker uses one BLAS thread.
