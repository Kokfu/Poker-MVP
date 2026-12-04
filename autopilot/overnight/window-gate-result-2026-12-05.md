# December 5 window-120 strength gate

**FAIL** by the registered rule.

Registration commit `fe3e1dde2277da7c33b64adccc139ba14ea35dce`. Verified 16 of 16 matched blocks.

Values are bb/100 with 95% paired block-bootstrap intervals (2,000 draws, seed 91002). The pass rule uses only the primary contrast over sessions 2–8.

| Contrast | Sessions | Expert | Range expert | Pooled |
| --- | --- | ---: | ---: | ---: |
| `window_120` minus `capped_all` (primary) | 2–8 | +29.90 [-14.98, +79.53] | +9.19 [-26.87, +43.05] | +19.55 [-8.83, +50.31] |
| `window_120` minus `capped_all` (primary) | 2–4 | +21.32 [-19.19, +61.87] | +17.12 [-24.36, +63.33] | +19.22 [-9.36, +49.83] |
| `window_120` minus `capped_all` (primary) | 5–8 | +36.33 [-27.56, +101.18] | +3.24 [-41.06, +41.34] | +19.79 [-20.53, +58.93] |
| `window_120` minus `fresh_capped` (descriptive) | 2–8 | -13.09 [-77.27, +49.19] | +36.05 [+8.63, +63.35] | +11.48 [-23.06, +44.80] |
| `window_120` minus `fresh_capped` (descriptive) | 2–4 | -34.13 [-97.53, +28.05] | +27.78 [-23.92, +83.65] | -3.17 [-44.68, +39.49] |
| `window_120` minus `fresh_capped` (descriptive) | 5–8 | +2.69 [-73.97, +75.42] | +42.25 [+15.74, +65.02] | +22.47 [-18.80, +61.96] |
| `capped_all` minus `fresh_capped` (descriptive) | 2–8 | -42.99 [-100.76, +22.07] | +26.86 [-16.46, +64.80] | -8.07 [-44.64, +28.86] |
| `capped_all` minus `fresh_capped` (descriptive) | 2–4 | -55.45 [-125.85, +12.34] | +10.65 [-52.37, +67.51] | -22.40 [-69.95, +23.49] |
| `capped_all` minus `fresh_capped` (descriptive) | 5–8 | -33.64 [-106.60, +62.08] | +39.01 [-8.28, +83.55] | +2.68 [-41.37, +55.01] |

## Diagnostics

| Opponent | Arm | Blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| expert | `capped_all` | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| expert | `fresh_capped` | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| expert | `window_120` | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `capped_all` | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `fresh_capped` | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| range_expert | `window_120` | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |

Completed arms played 46,080 hands across both seat orientations.
Every verified block had identical session-1 records across all three arms and identical session-2 records for `window_120` and `capped_all`.
