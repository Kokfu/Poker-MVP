# December 2 capped-lock strength gate

**PASS** by the registered rule.

Registration commit `2cec8ecd72edd8f7e025c4629812d6e9d729664d`. Verified 16 of 16 matched blocks.

Each estimate uses sessions 2–8 and is in bb/100 with a 95% paired block interval.

| Contrast | Expert | Range expert | Pooled |
| --- | ---: | ---: | ---: |
| Capped minus cumulative | +52.06 [-0.28, +98.26] | +74.82 [+33.53, +123.68] | +63.44 [+30.11, +97.33] |
| Capped minus fresh (secondary) | -54.00 [-88.21, -22.77] | -28.10 [-88.43, +26.08] | -41.05 [-77.41, -9.31] |
| Cumulative minus fresh (secondary) | -106.06 [-135.08, -74.38] | -102.92 [-146.08, -61.53] | -104.49 [-131.41, -78.40] |

The fresh comparisons are descriptive. A separate test would be needed before turning off profiles.

| Opponent | Arm | Complete blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| expert | cap | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| expert | fresh | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| expert | saved | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| range_expert | cap | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| range_expert | fresh | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |
| range_expert | saved | 8 | 7680 | 0 | 0 | 0 | 0 | 0 |

Total hands in completed arms 46,080.
