# Follow-up plan: shorter windows and separating the two "fresh" effects

Development only. **Not run tonight**, and not a registration: no holdout seed is named or
used here. Written 2026-12-04 while the `window_120` holdout gate ran. Nothing below changes
what the gate measures or how its result is read.

## Why

Night 7 (`autopilot/overnight/memory-study-result-2026-12-04.md`) found that every arm with
less opponent memory beat `capped_all` over sessions 2–8, and the order followed the amount
of memory: `fresh_capped` +66.10, `window_120` +39.52, `window_240` +9.88 bb/100. Two
questions are left open:

1. **Is 120 hands the right length?** Only 120 and 240 were tried. The trend suggests a
   shorter window might do better, until the reads get too noisy to help.
2. **Why did `fresh_capped` do best?** Fresh arms run without a profile directory, so each
   session resets *both* the agent's read of the opponent *and* the opponent bot's read of
   the agent. `fresh_capped` minus `capped_all` mixes "the agent forgets old hands" with
   "the opponent knows less about the agent". Night 5 found no effect of the expert's public
   read (interaction 0.00), but range expert was never tested.

## Arms

All arms start each block with empty profiles and use capped weights in every session,
exactly as in the December 4 study and tonight's gate. Session 1 must match across all arms.

| Arm | Agent's read of the opponent | Opponent's read of the agent | Role |
| --- | --- | --- | --- |
| `capped_all` | all hands in the block | all hands in the block | baseline |
| `fresh_capped` | reset every session | reset every session | both reset (night 7 control) |
| `agent_reset` | reset every session | carries over the block | **new**: agent side only |
| `opponent_reset` | carries over the block | reset every session | **new**: opponent side only |
| `window_120` | last 120 hands per orientation | all hands in the block | reference |
| `window_60` | last 60 hands per orientation | all hands in the block | **new**: shorter window |

`capped_all`, `fresh_capped`, `agent_reset` and `opponent_reset` form a 2 × 2 design: the
agent-side effect is the average of (`agent_reset` − `capped_all`) and (`fresh_capped` −
`opponent_reset`); the opponent-side effect is the average of (`opponent_reset` −
`capped_all`) and (`fresh_capped` − `agent_reset`); their difference is the interaction.
If the agent-side effect carries most of `fresh_capped`'s gain, a Coach window is the right
lever; if the opponent side does, the gain comes from the simulator opponents learning less,
which the Coach cannot use (real opponents are not resettable).

Parity checks the runner should add: `window_60` matches `capped_all` in session 1 only
(60 hands per orientation are all kept during session 1); `window_120` matches through
session 2; `agent_reset` matches `capped_all` in session 1; `opponent_reset` matches
`capped_all` in session 1.

## Code needed (before any run; none written tonight)

- `CarryoverResearch`: a flag that clears only the solver agent's per-orientation profile at
  each session start (`agent_reset`), and one that clears only the opposing bot's read of
  the agent (`opponent_reset`). Both need a profile directory so the side that carries over
  is checkpointed. The checkpoint header must record the flag so resumes can't mix arms.
- `window=60` already works (`CarryoverResearch(window=60)`).
- Tests on a fake player, like `test_simulation_window_gate.py`, showing that each flag
  resets exactly one side and that the session-1 parity holds; then the full CI set.
- A new plan module modelled on `simulation.memory_study` (committed plan with a JSON
  manifest, development seeds, paired rounds).

## Size, seeds and cost

- Development seeds only. Suggested offsets: expert 250,000 and range expert 252,000
  (4 blocks × 480 offsets each). Grep `ROADMAP.md`, `autopilot/`, `DESIGN_OPPONENT_MODEL.md`
  and `backend/simulation/` before fixing them. Tonight's tests used 240,000 and 242,000 and
  the smoke run 244,000.
- 4 blocks per opponent, 8 sessions × 60 hands in each seat orientation, per arm, as on
  night 7: 6 arms × 2 opponents × 4 blocks × 8 × 120 = 46,080 played hands.
- Night 7 played the same number of hands in 56,811.67 s, about 19.7 minutes per arm-block
  on one worker. Budget about 16 hours on one worker or about 8 on two (two workers need
  at least 4 GiB free at launch). If time is short, drop `window_120` (it is being gated
  tonight) for 38,400 hands, about 13 hours on one worker.

## Analysis (development, descriptive)

Night 6/7 procedure: block means within each opponent, equal opponent weights, 2,000 paired
block-bootstrap resamples, statistics seed 91002, sessions 2–8 and the halves 2–4 and 5–8.
Report every arm against `capped_all`, the two 2 × 2 main effects and the interaction, and
`window_60` against `window_120`. With 4 blocks per opponent the intervals will be wide; the
study only chooses what a later registered gate should test. Any claim that one setting is
stronger still needs its own registered holdout gate on fresh holdout offsets.
