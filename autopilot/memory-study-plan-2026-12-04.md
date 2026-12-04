# December 4 opponent-memory development study plan

This study uses development deals to choose what a future holdout gate should test. The Coach default is `capped_all`.

| Arm | History | Lock weights from session 2 |
| --- | --- | --- |
| `capped_all` | All earlier hands in the block | Capped |
| `fresh_capped` | Empty at the start of each session | Capped |
| `fresh_confidence` | Empty at the start of each session | Confidence |
| `window_120` | Last 120 hands across session boundaries | Capped |
| `window_240` | Last 240 hands across session boundaries | Capped |
| `low_all` | All earlier hands in the block | Low |

All six arms use capped weights in session 1. This gives each arm the same opening policy and lets the supervisor verify that the entire session record matches. Windows count completed hands in each seat orientation. The solver's profile drops older hands from action counts, sizing, showdown opportunities and revealed-hand percentiles. The opposing bot's profile still accumulates within each carryover arm. The fresh arms use the same session reset as the December 2 control. Each block begins with empty profiles.

The schedule has four blocks per opponent, with eight sessions of 60 deals per block. Finish each pair of `expert` and `range_expert` blocks before starting the next block number. If two workers are available they can run both opponents concurrently. The 23,040 scheduled arm-deals are replayed in both orientations for 46,080 played hands. At roughly 2,000 played hands per worker-hour, budget about 23 worker-hours.

```json
{
  "seed_set": "development",
  "blocks": 4,
  "sessions": 8,
  "hands": 60,
  "offsets": {"expert": 234000, "range_expert": 236000},
  "arms": ["capped_all", "fresh_capped", "fresh_confidence", "window_120", "window_240", "low_all"],
  "opening_weights": "capped"
}
```

The runner rejects overlapping ranges. The window implementation tests used development offsets 230000–230007, outside these study ranges. No holdout deals are used. While the study runs, inspect only the block counts and diagnostics for illegal actions, engine fallbacks, solver fallbacks, deal mismatches and session-1 record parity.

## Analysis

For each of the five primary comparisons, subtract `capped_all` from the candidate over sessions 2–8. Also report all other arms relative to `fresh_capped`. Each result is the mean difference in bb/100. Average session differences within each paired block, average blocks within each opponent, and weight the two opponents equally. Report pooled and opponent-specific results for the full analysis period, for sessions 2–4 from the first half, and for sessions 5–8 from the second half. Report 95% percentile intervals from 2,000 paired block-bootstrap resamples, using statistics seed 91002. Resample blocks independently within each opponent.

An arm qualifies only if its pooled primary lower bound is above zero and neither opponent's point estimate is below −30 bb/100. Choose the qualifying arm with the highest pooled point estimate, breaking exact ties by the manifest order. If none qualifies, the recommendation is “keep `capped_all`”. Compute estimates and selection only after all eight matched blocks are verified. If the schedule is incomplete, report counts and diagnostics. The four blocks per opponent give wide intervals, and the study makes five primary comparisons.
