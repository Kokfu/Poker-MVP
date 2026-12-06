# December 6 opponent-memory follow-up (development)

Frozen plan `2e48350b38f293d94e3c00c6280a01f83c5582c7`. Verified 8 of 8 matched blocks.

Development deals only. Intervals from four blocks per opponent are wide, and nothing here is a strength claim.

Decision under the predeclared rule: **stop tuning opponent memory; keep capped_all**.

## Estimates

Values are bb/100 with 95% paired block-bootstrap intervals (2,000 draws, seed 91002).

| Contrast | Sessions | Expert | Range expert | Pooled |
| --- | --- | ---: | ---: | ---: |
| `fresh_capped` minus `capped_all` | 2–8 | +24.34 [-6.42, +63.69] | -7.17 [-55.98, +36.17] | +8.58 [-22.06, +36.59] |
| `fresh_capped` minus `capped_all` | 2–4 | +59.65 [-47.49, +217.78] | +37.41 [-14.78, +129.10] | +48.53 [-20.30, +129.12] |
| `fresh_capped` minus `capped_all` | 5–8 | -2.15 [-51.87, +52.29] | -40.60 [-108.70, +36.08] | -21.38 [-65.98, +24.87] |
| `agent_reset` minus `capped_all` | 2–8 | +27.89 [-1.88, +66.51] | -6.06 [-57.58, +32.52] | +10.91 [-19.35, +37.19] |
| `agent_reset` minus `capped_all` | 2–4 | +71.62 [-47.49, +229.75] | +29.38 [-31.45, +125.69] | +50.50 [-22.66, +134.98] |
| `agent_reset` minus `capped_all` | 5–8 | -4.92 [-55.93, +42.65] | -32.65 [-112.51, +57.18] | -18.78 [-67.60, +35.39] |
| `opponent_reset` minus `capped_all` | 2–8 | -4.46 [-10.23, +0.00] | -1.70 [-31.98, +25.84] | -3.08 [-17.96, +10.44] |
| `opponent_reset` minus `capped_all` | 2–4 | +1.34 [+0.00, +4.02] | +17.28 [-27.03, +78.88] | +9.31 [-12.85, +40.11] |
| `opponent_reset` minus `capped_all` | 5–8 | -8.80 [-20.91, +0.00] | -15.94 [-36.60, +1.81] | -12.37 [-24.53, -1.87] |
| `window_60` minus `capped_all` | 2–8 | +23.63 [-43.49, +105.56] | +1.42 [-26.47, +22.23] | +12.52 [-20.99, +51.71] |
| `window_60` minus `capped_all` | 2–4 | +38.59 [-54.78, +132.72] | +62.93 [+12.05, +108.39] | +50.76 [+3.53, +100.54] |
| `window_60` minus `capped_all` | 5–8 | +12.41 [-35.03, +85.19] | -44.72 [-65.67, -17.95] | -16.15 [-42.74, +19.98] |
| Agent side (2 × 2 main effect) | 2–8 | +28.34 [-1.57, +66.80] | -5.77 [-42.21, +25.21] | +11.29 [-13.70, +34.25] |
| Agent side (2 × 2 main effect) | 2–4 | +64.97 [-47.49, +223.09] | +24.75 [-57.80, +130.32] | +44.86 [-29.44, +132.27] |
| Agent side (2 × 2 main effect) | 5–8 | +0.87 [-50.41, +52.40] | -28.66 [-96.18, +53.14] | -13.89 [-59.14, +36.00] |
| Opponent side (2 × 2 main effect) | 2–8 | -4.00 [-9.34, +0.82] | -1.40 [-15.19, +10.96] | -2.70 [-10.65, +4.39] |
| Opponent side (2 × 2 main effect) | 2–4 | -5.32 [-15.95, +0.00] | +12.66 [-15.03, +52.53] | +3.67 [-10.40, +23.72] |
| Opponent side (2 × 2 main effect) | 5–8 | -3.02 [-7.47, +1.44] | -11.95 [-25.52, +2.77] | -7.48 [-14.82, +1.02] |
| Interaction (2 × 2) | 2–8 | +0.91 [-7.21, +8.75] | +0.59 [-27.00, +28.60] | +0.75 [-14.60, +15.96] |
| Interaction (2 × 2) | 2–4 | -13.31 [-39.94, +0.00] | -9.25 [-52.23, +23.53] | -11.28 [-33.02, +8.08] |
| Interaction (2 × 2) | 5–8 | +11.57 [-9.11, +33.07] | +7.98 [-16.92, +32.64] | +9.78 [-7.39, +27.97] |

## Diagnostics

| Opponent | Arm | Blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| expert | `agent_reset` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `capped_all` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `fresh_capped` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `opponent_reset` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `window_60` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `agent_reset` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `capped_all` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `fresh_capped` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `opponent_reset` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `window_60` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |

Completed arms played 38,400 hands across both seat orientations.
Every verified block had identical session-1 records across all 5 arms.

## Review notes (added after the frozen analysis)

The tables above are the unchanged output of `simulation.memory_followup_analysis` at plan commit `2e48350`, run on December 6 at 23:49 MYT. The study exited `0` at 00:03 MYT on December 6 after 39,642 s (11.0 h) on one worker. These notes interpret the tables and change no number.

- **Decision: stop tuning opponent memory; keep `capped_all`.** Over sessions 2–8 the agent-side effect was +11.29 bb/100 [−13.70, +34.25] pooled. It fails two of the three conditions: the lower bound is not above 0, and the point estimate is far below +30. Range expert's point estimate (−5.77) was above the −30 floor.
- **The opponent side is near zero.** The opponent-side effect was −2.70 [−10.65, +4.39], and the interaction was +0.75 [−14.60, +15.96]. So almost all of `fresh_capped`'s difference from `capped_all` comes from the agent forgetting its own read, not from the simulated opponent knowing less. Against expert, several `opponent_reset` intervals end at exactly 0.00. In some blocks, resetting the expert's read changed no outcome, which agrees with night 5's finding for the expert's public read.
- **The halves do not agree.** Every agent-side contrast is positive in sessions 2–4 and negative in sessions 5–8. Night 7 showed the opposite pattern, with the largest gains late. With four blocks per opponent this looks like noise, not a stable effect of profile age.
- **`window_60`** scored +12.52 [−20.99, +51.71] over sessions 2–8, with the same early-positive, late-negative split.
- **Development deals only.** No holdout seed was used and nothing here is a strength claim. The Coach default stays `capped_all`.

### Side by side (sessions 2–8, pooled, bb/100)

| Comparison | Night 7 (development) | Night 8 (holdout gate) | Tonight (development) |
| --- | ---: | ---: | ---: |
| `fresh_capped` minus `capped_all` | +66.10 [+19.16, +117.67] | +8.07 (reported as `capped_all` minus `fresh_capped`: −8.07 [−44.64, +28.86]) | +8.58 [−22.06, +36.59] |
| `window_120` minus `capped_all` | +39.52 [+8.62, +75.21] | +19.55 [−8.83, +50.31] | not run |
| `window_60` minus `capped_all` | not run | not run | +12.52 [−20.99, +51.71] |
| Agent side (`agent_reset` − `capped_all`, simple effect) | not run | not run | +10.91 [−19.35, +37.19] |

Night 7's large gains did not repeat, either on night 8's holdout deals or on tonight's fresh development deals. Every estimate for less memory is now somewhere between about +8 and +20 bb/100, and every interval includes zero.
