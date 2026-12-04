# December 4 opponent-memory development study

Frozen plan `57773be2f3b70b263e2f9ecc922ddadb986c78c1`. Verified 8 of 8 matched blocks.

Intervals from four blocks per opponent are wide. Five primary comparisons were made.

Selection under the predeclared rule **fresh_capped**.

## Estimates relative to `capped_all`

Values are bb/100 with 95% paired block-bootstrap intervals.

| Arm | Sessions | Expert | Range expert | Pooled |
| --- | --- | ---: | ---: | ---: |
| `fresh_capped` | 2–8 | +80.92 [+62.70, +99.15] | +51.28 [-36.19, +142.69] | +66.10 [+19.16, +117.67] |
| `fresh_capped` | 2–4 | +61.20 [+20.50, +98.92] | -45.80 [-153.72, +70.18] | +7.70 [-49.79, +65.70] |
| `fresh_capped` | 5–8 | +95.71 [+73.26, +134.02] | +124.08 [-9.83, +290.78] | +109.90 [+37.67, +193.48] |
| `fresh_confidence` | 2–8 | +55.52 [+16.12, +97.09] | +55.03 [-1.80, +110.44] | +55.27 [+17.00, +91.57] |
| `fresh_confidence` | 2–4 | +14.43 [-87.61, +99.42] | -2.86 [-74.67, +68.94] | +5.78 [-51.81, +65.35] |
| `fresh_confidence` | 5–8 | +86.34 [+49.68, +118.34] | +98.45 [-52.37, +249.27] | +92.39 [+7.54, +171.59] |
| `window_120` | 2–8 | +39.34 [+4.09, +79.03] | +39.69 [-7.83, +92.24] | +39.52 [+8.62, +75.21] |
| `window_120` | 2–4 | +48.29 [+11.07, +85.51] | +30.14 [-27.71, +76.10] | +39.21 [+3.26, +71.08] |
| `window_120` | 5–8 | +32.63 [-28.41, +93.03] | +46.86 [-21.04, +134.35] | +39.74 [-8.07, +92.58] |
| `window_240` | 2–8 | +10.49 [-41.78, +62.75] | +9.27 [-21.74, +40.29] | +9.88 [-21.29, +41.02] |
| `window_240` | 2–4 | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] |
| `window_240` | 5–8 | +18.35 [-73.12, +109.82] | +16.23 [-38.05, +70.51] | +17.29 [-37.26, +71.79] |
| `low_all` | 2–8 | +39.47 [-8.72, +92.35] | +31.68 [-11.59, +74.94] | +35.57 [+3.26, +69.09] |
| `low_all` | 2–4 | -3.62 [-59.10, +76.06] | +54.49 [+19.12, +89.85] | +25.43 [-9.12, +65.63] |
| `low_all` | 5–8 | +71.78 [+29.06, +106.47] | +14.57 [-66.16, +95.29] | +43.17 [-2.91, +87.55] |

## Estimates relative to `fresh_capped`

Values are bb/100 with 95% paired block-bootstrap intervals.

| Arm | Sessions | Expert | Range expert | Pooled |
| --- | --- | ---: | ---: | ---: |
| `capped_all` | 2–8 | -80.92 [-99.15, -62.70] | -51.28 [-142.69, +36.19] | -66.10 [-117.67, -19.16] |
| `capped_all` | 2–4 | -61.20 [-98.92, -20.50] | +45.80 [-70.18, +153.72] | -7.70 [-65.70, +49.79] |
| `capped_all` | 5–8 | -95.71 [-134.02, -73.26] | -124.08 [-290.78, +9.83] | -109.90 [-193.48, -37.67] |
| `fresh_confidence` | 2–8 | -25.40 [-47.29, +4.94] | +3.75 [-58.79, +66.39] | -10.82 [-44.51, +26.33] |
| `fresh_confidence` | 2–4 | -46.77 [-108.11, +3.47] | +42.94 [-62.00, +147.87] | -1.92 [-60.91, +54.25] |
| `fresh_confidence` | 5–8 | -9.37 [-29.98, +11.24] | -25.63 [-71.40, +42.35] | -17.50 [-44.76, +19.99] |
| `window_120` | 2–8 | -41.58 [-58.60, -12.19] | -11.58 [-79.48, +65.42] | -26.58 [-63.81, +16.55] |
| `window_120` | 2–4 | -12.91 [-50.77, +35.83] | +75.94 [-28.38, +141.48] | +31.51 [-22.97, +74.80] |
| `window_120` | 5–8 | -63.08 [-124.01, -2.29] | -77.23 [-172.37, +36.61] | -70.15 [-124.02, -11.92] |
| `window_240` | 2–8 | -70.43 [-104.48, -36.39] | -42.00 [-118.49, +34.48] | -56.22 [-100.16, -15.80] |
| `window_240` | 2–4 | -61.20 [-98.92, -20.50] | +45.80 [-70.18, +153.72] | -7.70 [-65.70, +49.79] |
| `window_240` | 5–8 | -77.36 [-146.37, -8.35] | -107.86 [-232.19, -26.49] | -92.61 [-161.14, -37.00] |
| `low_all` | 2–8 | -41.45 [-75.63, -2.78] | -19.60 [-109.70, +70.50] | -30.53 [-80.22, +18.88] |
| `low_all` | 2–4 | -64.82 [-96.58, -26.63] | +100.28 [-23.52, +222.38] | +17.73 [-54.13, +85.85] |
| `low_all` | 5–8 | -23.93 [-77.72, +29.86] | -109.52 [-204.28, -42.19] | -66.72 [-120.59, -20.58] |

## Diagnostics

| Opponent | Arm | Blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| expert | `capped_all` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `fresh_capped` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `fresh_confidence` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `low_all` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `window_120` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| expert | `window_240` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `capped_all` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `fresh_capped` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `fresh_confidence` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `low_all` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `window_120` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `window_240` | 4 | 3840 | 0 | 0 | 0 | 0 | 0 |

Completed arms played 46,080 hands across both seat orientations.
Every verified block had identical session-1 records across all six arms.

## Review notes (added after the frozen analysis)

The tables above are the unchanged output of `simulation.memory_study_analysis` at plan commit `57773be`, run on December 4 after the study exited at 09:36 MYT. These notes interpret them and change no number.

- **Less memory did better, in order.** Against `capped_all`, sessions 2–8 pooled: `fresh_capped` +66.10, `fresh_confidence` +55.27, `window_120` +39.52, `low_all` +35.57 and `window_240` +9.88 bb/100. The gaps are larger in sessions 5–8, when the all-hands profile is oldest.
- **`window_240` equals `capped_all` in sessions 2–4.** This is by design: 240 hands per orientation cover four sessions, so nothing has been dropped yet. It is a useful check that the window code changes nothing until it starts dropping hands.
- **The fresh arms reset both sides.** Fresh arms run without a profile directory, so the opponent's notes on the agent also start empty every session. Carryover arms, including both windows, keep the opponent's notes on the agent for the whole block. So `fresh_capped` minus `capped_all` mixes "the agent forgets old hands" with "the opponent knows less about the agent". Night 5 found that the expert's public read changed nothing (interaction 0.00), but that was not tested for range expert. `window_120` minus `capped_all` (+39.52 [+8.62, +75.21] pooled) keeps the opponent side unchanged and isolates the agent's own memory.
- **The Coach has no sessions.** "Fresh each session" has no direct Coach equivalent. The nearest ones are a short hand window (`POKER_COACH_PROFILE_WINDOW`) or using only hands logged in the current sitting.
- **These are development deals and simulator opponents.** No holdout seed was used, and nothing here is a strength claim. The selection only names what a future registered gate should test. Codex stopped at 07:00 before the study finished, so the draft gate registration from the prompt (item 5) was not written.
