# Pre-registration: 120-hand opponent window against all-hands profiles

Written before any holdout deal of this gate was played. The frozen source revision is
`f05f988558cd087d61b41f9aefe606ea02849dc0`. The registration commit adds only this document. Run the gate in a
separate, clean, detached Git worktree at the registration commit, outside OneDrive
(`autopilot/run-window-gate.ps1`, which starts `simulation.window_gate`).

## Question

Does `solver_adaptive` do better against the simulator opponents when its opponent profile
keeps only the opponent's last 120 hands (`window_120`) than when it keeps every hand of the
block (`capped_all`, today's Coach default with capped lock weights)?

## Deviation from the December 4 selection rule

The December 4 development study's predeclared rule selected `fresh_capped`
(+66.10 bb/100 [+19.16, +117.67] against `capped_all`). The owner chose to gate `window_120`
(+39.52 [+8.62, +75.21] in that study) instead, for two reasons:

- **It can become a Coach setting.** The Coach has no sessions, so "fresh every session" has
  no Coach equivalent. `window_120` maps directly onto `POKER_COACH_PROFILE_WINDOW=120`.
- **It isolates the agent's own memory.** Fresh arms also reset the opponent's notes on the
  agent. `window_120` leaves the opponent side exactly as in `capped_all`.

This is a deliberate departure from the selection rule, made before any holdout data existed.

## Arms

All arms start each block with empty profiles and use capped lock weights in every session,
including session 1. This is the same play as the December 4 study, whose capped opening set
session 1's weights to "capped" for every arm.

| Arm | Role | Profile history | Weights |
| --- | --- | --- | --- |
| `window_120` | candidate | the opponent's last 120 hands per seat orientation, rolling across sessions | capped |
| `capped_all` | baseline (today's Coach default) | all hands in the block | capped |
| `fresh_capped` | descriptive control | reset every session (both sides) | capped |

Profiles update within a session. The window counts completed hands in each seat
orientation and drops older hands from action counts, sizing, showdown opportunities and
revealed-hand percentiles. The opposing bot's profile of the agent accumulates within the
block in both carryover arms. The fresh arm runs without a profile directory, as on
December 2 and 4.

## Opponents, deals and size

Play `solver_adaptive` against `expert` and `range_expert`, with their normal public reads,
under the paired deal and seat-swap rules of `simulation.duplicate_cli pair`, through the
checkpointed paired-round block runner of December 4 (`cap_gate.run_gate(...,
paired_rounds=True)`). The three arms replay the same deals. Reset stacks to 10,000 chips
each hand, blinds 50/100, 100 opponent equity iterations, separate profiles per seat
orientation.

For each opponent, play 8 independent blocks of 8 sessions × 60 hands in each seat
orientation, per arm: 3 arms × 2 opponents × 8 blocks × 8 sessions × 120 hands = 46,080
played hands. Run block pairs in order (block 1 for both opponents, then block 2, and so on),
so a partial run stays balanced.

Use `--seed-set holdout`. Each block uses a half-open range of 480 consecutive offsets
beginning at the listed start plus 480 times its zero-based block index. The holdout seed
base is 7,000,000, so the inclusive hand-seed ranges are 16,040,000–16,043,839 for expert
and 16,060,000–16,063,839 for range expert (offsets 9,040,000–9,043,839 and
9,060,000–9,063,839). Offsets already used: below 9,000,000; 9,000,000–9,003,839
(December 2, expert); 9,010,000–9,012,879 (expert family); 9,020,000–9,023,839
(December 2, range expert). The runner checks the frozen offsets against all of these, and
`cap_gate_plan.RESERVED` now also reserves tonight's ranges for later gates. Grepped
`ROADMAP.md`, `autopilot/`, `DESIGN_OPPONENT_MODEL.md` and `backend/simulation/` before
fixing them. Smoke tests and timing used development offsets only (244,000; the runner
tests use 240,000 and 242,000).

```json
{
  "source_revision": "f05f988558cd087d61b41f9aefe606ea02849dc0",
  "seed_set": "holdout",
  "blocks": 8,
  "sessions": 8,
  "hands": 60,
  "offsets": {"expert": 9040000, "range_expert": 9060000},
  "arms": ["window_120", "capped_all", "fresh_capped"],
  "window": 120,
  "weights": "capped"
}
```

## Integrity checks enforced by the runner

- The registration is committed alone at HEAD of a clean worktree outside OneDrive, and the
  manifest above matches the runner's frozen template exactly.
- Every block starts with empty profiles; final profile counts are 120 hands per orientation
  for `window_120` and 480 for `capped_all`.
- Session 1 is identical across all three arms.
- Sessions 1 and 2 are identical between `window_120` and `capped_all`, because the window
  drops nothing until 120 hands per orientation are stored.
- The full schedule is verified per arm (8 sessions, 960 hands, solver-fallback coverage).
- A finished holdout refuses to rerun; a different plan in the same folder is refused.

## Analysis and decision

**Primary outcome:** `window_120` minus `capped_all` in bb/100 over sessions 2–8. This matches
December 4, even though session 2 contributes exactly zero by design. Average session
differences within each matched block, average blocks within each opponent, and give the two
opponents equal weight for the pooled result. Use two-sided 95% percentile intervals from
2,000 paired bootstrap draws of whole blocks within each opponent, statistics seed 91,002
(`simulation.window_gate_analysis`, the December 2 procedure).

**Pass rule.** PASS only if all of these hold:

- the pooled primary lower bound is strictly above 0;
- both opponents' primary lower bounds are strictly above −60 bb/100;
- every arm records zero illegal actions, engine fallbacks, solver fallbacks and deal
  mismatches, with no failed block and no integrity error;
- the full schedule (16 matched blocks) verifies, with session-1 and session-2 parity.

Otherwise FAIL. Only a PASS allows the statement that `window_120` did better than
`capped_all` against these two simulator opponents on these deals.

**Descriptive comparisons, outside the pass rule:** `window_120` minus `fresh_capped` and
`capped_all` minus `fresh_capped`; every comparison by opponent and by session half
(sessions 2–4 and 5–8), using the same procedure.

The Coach default does not change tonight, whatever the result. The owner decides any default.
Resume interrupted work only from the same frozen schedule and checkpoints. A failure in the
gate is never retried on new seeds.

**Do not rerun, extend or retune this holdout after results are available.**

## Precision

From the December 4 development data (4 blocks per opponent), the block-level primary
contrast had a standard deviation of 46.65 bb/100 for expert and 63.05 for range expert, a
pooled planning value of about 55 bb/100. With 8 blocks per opponent and equal opponent
weights, the pooled standard error is about 13.9 bb/100, the planning 95% half-width about
27 bb/100, and the smallest pooled effect detectable at 80% power (two-sided 5%) about
39 bb/100. With December 2's more conservative planning value of 65 bb/100 these become
16.3, 32 and 46 bb/100.

Night 7's +39.52 came from only 4 blocks per opponent and was one of five primary
comparisons, after which the best-looking arms were carried forward. The true effect may be
smaller, and this gate may then lack the power to show it. A FAIL is not evidence that the
window does no good.

## Cost

December 4's study played the same 46,080 hands in 56,811.67 seconds (15.8 hours) on one
worker, about 2,920 hands per worker-hour. Expect about 15.8 hours on one worker or about
8 hours on two. The launcher uses two workers only if at least 4 GiB of physical memory is
free at launch; each worker uses one BLAS thread. The worker count does not change any result.
