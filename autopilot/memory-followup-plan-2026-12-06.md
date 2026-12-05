# December 6 opponent-memory follow-up plan (development only)

This study uses development deals only. It decides whether any opponent-memory gain is left that the Coach could use, and so whether a later registered holdout gate is worth running. It makes no strength claim, and the Coach default stays `capped_all`. It carries out `autopilot/overnight/memory-followup-plan-2026-12-05.md`, without `window_120`, which night 8 has just gated.

## Why

Night 7's four-block development study (`autopilot/overnight/memory-study-result-2026-12-04.md`) reported large gains for less memory. Night 8's registered holdout gate (`autopilot/overnight/window-gate-result-2026-12-05.md`) failed, and the effects shrank on fresh deals:

| Comparison, sessions 2–8 pooled | Night 7 (development) | Night 8 (holdout) |
| --- | ---: | ---: |
| `window_120` minus `capped_all` | +39.52 | +19.55 [−8.83, +50.31] |
| `fresh_capped` minus `capped_all` | +66.10 | +8.07 [−28.86, +44.64] (night 8 reported `capped_all` minus `fresh_capped`, −8.07 [−44.64, +28.86]) |

`fresh_capped` resets both sides each session: the agent's read of the opponent and the opponent bot's read of the agent. Only the agent side is something the Coach could use, since real opponents cannot be reset.

## Arms

All arms start each block with empty profiles and use capped lock weights in every session, as in the December 5 gate.

| Arm | Agent's read of the opponent | Opponent's read of the agent |
| --- | --- | --- |
| `capped_all` (baseline) | carries over the block | carries over the block |
| `fresh_capped` | reset each session | reset each session |
| `agent_reset` | reset each session | carries over the block |
| `opponent_reset` | carries over the block | reset each session |
| `window_60` | last 60 hands per orientation | carries over the block |

- "Agent's read" is the solver's model of the opponent seat and its showdown model. "Opponent's read" is the opposing bot's model of the agent's seat and any showdown model the opposing bot keeps (expert and range expert keep none).
- `agent_reset` and `opponent_reset` use `CarryoverResearch(agent_reset=True)` and `CarryoverResearch(opponent_reset=True)`. Both are off by default, need a profile directory and are recorded in the checkpoint header, so a resume cannot mix arms. With both flags set, play is identical to `fresh_capped`; with both off, to `capped_all` (`backend/test_simulation_memory_resets.py`).

**Parity checks.** Session 1 must be identical across all five arms in every block: each block starts with empty profiles, resetting an empty read changes nothing, and a 60-hand window keeps every hand of session 1. Nothing else follows from the code. From session 2 on every pair of arms differs in at least one side's read, and both the solver and the expert-family opponents act on that read. So `agent_reset` and `opponent_reset` are required to match each other and the baseline in session 1 only. The runner enforces exactly this (`memory_followup.PARITY` adds nothing beyond the session-1 check that `block_evidence` applies to every arm).

## Size, seeds and cost

- 4 blocks per opponent (`expert`, `range_expert`), 8 sessions × 60 deals per block, each deal played in both seat orientations: 5 × 2 × 4 × 8 × 120 = 38,400 played hands.
- Block pairs run in order: block 1 for both opponents, then block 2, and so on.
- Development offsets 250,000 (expert) and 252,000 (range expert), 480 deals per block. A grep of `ROADMAP.md`, `autopilot/`, `DESIGN_OPPONENT_MODEL.md`, `backend/simulation/` and the tests found them unused. The schedule rejects overlap with each other and with every earlier development range (230,000–248,000 covers night 7's study at 234,000 and 236,000, the earlier tests at 230,000, 240,000, 242,000 and 244,000, and tonight's flag tests at 246,000). No holdout seed is used.
- Night 7 played 46,080 hands in 56,811.67 s on one worker, so budget about 13 hours on one worker. Two workers run only if at least 4 GB of physical memory is free at launch.
- While it runs, only diagnostics are inspected: block counts, illegal actions, engine and solver fallbacks, deal mismatches and session-1 parity. No bb/100 is read before the study finishes.

```json
{
  "seed_set": "development",
  "blocks": 4,
  "sessions": 8,
  "hands": 60,
  "offsets": {"expert": 250000, "range_expert": 252000},
  "arms": ["capped_all", "fresh_capped", "agent_reset", "opponent_reset", "window_60"],
  "window": 60,
  "weights": "capped"
}
```

## Analysis (fixed before launch)

`simulation.memory_followup_analysis` runs unchanged after the study exits. It uses the night 7 and 8 procedure:

- In each paired block, average the session differences over sessions 2–8, and separately over the halves 2–4 and 5–8.
- Average blocks within each opponent, and weight the two opponents equally.
- Report 95% percentile intervals from 2,000 paired block-bootstrap resamples (blocks resampled within each opponent), statistics seed 91002.

It reports, per opponent and pooled:

- every arm minus `capped_all`;
- the **agent-side effect**: mean of (`agent_reset` − `capped_all`) and (`fresh_capped` − `opponent_reset`);
- the **opponent-side effect**: mean of (`opponent_reset` − `capped_all`) and (`fresh_capped` − `agent_reset`);
- their **interaction**: (`fresh_capped` − `opponent_reset`) − (`agent_reset` − `capped_all`), the agent-side effect when the opponent also forgets minus when it does not;
- `window_60` minus `capped_all`, which is among the arm comparisons.

Estimates and the decision are computed only after all eight matched blocks are verified. Otherwise the report gives counts and diagnostics only.

## Decision rule (written now)

Recommend a later registered holdout gate of agent-side forgetting only if all of these hold for the agent-side effect over sessions 2–8:

1. the pooled 95% lower bound is above 0;
2. the pooled point estimate is at least +30 bb/100;
3. neither opponent's point estimate is below −30 bb/100.

Any illegal action, fallback, deal mismatch, failed block or integrity error also gives the second outcome. Otherwise the recommendation is **"stop tuning opponent memory; keep `capped_all`"**. The opponent-side effect cannot trigger a gate, because the Coach cannot reset a real opponent's read.

**Why the bar is this high.** Night 7's development estimates roughly halved or vanished on holdout deals: `window_120` went from +39.52 to +19.55 bb/100, and `fresh_capped` from +66.10 to about +8. Four development blocks with several arms clearly overstate effects. A development point estimate below +30 would likely shrink to nothing a gate could detect, so it does not justify another 16-hour holdout run.
