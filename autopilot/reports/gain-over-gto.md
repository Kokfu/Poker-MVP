# Does the Coach's player analysis win more than GTO-style play?

**Answer: not proven.** Against six opponents with human-like mistakes, the Coach's strategy won 12 bb/100 more than plain `solver`, but the 95% interval runs from -2 to +27, so luck could explain it. Against two sensible opponents it did no meaningful harm.

Test date: December 23, 2026. Plan, committed before any holdout hand was played: [prereg-gain-over-gto.md](../prereg-gain-over-gto.md) (264ee3e). Strategy code was not changed.

## Verdicts

All differences are Coach minus `solver`, in bb/100, with 95% bootstrap intervals over sessions.

| Question | Difference | Registered rule | Verdict |
|---|---:|---|---|
| **Primary:** six leaky bots, equal weight | **+12.1 [-2.2, +27.2]** | lower bound above 0 | **Not proven** |
| **Safety:** `expert` and `range_expert` | **+2.8 [-19.4, +24.9]** | lower bound above -25 | **No meaningful harm** |

The run is valid: 0 illegal actions, 0 engine fallbacks, 0 solver fallbacks and 0 deal mismatches within or between arms. The solver arm had no reads or locks, and the Coach arm always used capped locks. It covers 36 sessions for each of 8 opponents, 230,400 hands in total.

## Results by opponent

These are descriptive and do not decide a verdict. No single opponent's interval excludes zero.

| Opponent | Main mistake | `solver` | Coach version | Difference | 95% interval |
|---|---|---:|---:|---:|---:|
| `leak_limper` | limps and calls too much preflop | +79.7 | +119.7 | +39.9 | [-0.4, +78.9] |
| `leak_nit` | folds too much preflop | +68.7 | +83.0 | +14.3 | [-9.6, +38.4] |
| `leak_overbluff` | bets too many weak hands | +50.8 | +63.6 | +12.7 | [-21.0, +45.8] |
| `leak_station` | calls too much | +80.7 | +84.2 | +3.5 | [-37.7, +41.4] |
| `leak_overfold` | folds too much on turn and river | +38.0 | +39.5 | +1.5 | [-35.6, +38.7] |
| `leak_honest` | raises only strong hands, never bluffs | +77.0 | +77.6 | +0.7 | [-27.6, +31.5] |
| `expert` (control) | none added | +55.1 | +64.9 | +9.8 | [-19.6, +42.0] |
| `range_expert` (control) | none added | +73.9 | +69.7 | -4.2 | [-34.9, +26.9] |

Plain `solver` already beat every opponent. The question here is only whether reads add to that.

## How quickly reads start to pay

| Hands of the session | Six leaky bots | Two controls |
|---|---:|---:|
| 1-50 | +0.2 [-24.0, +25.0] | +14.6 [-34.2, +68.8] |
| 51-100 | +25.6 [-0.5, +51.9] | +29.1 [-21.2, +81.9] |
| 101-200 | +11.3 [-10.0, +31.8] | -16.2 [-48.3, +12.0] |

There was no sign of a gain in the first 50 hands against the leaky bots. The later estimates are higher, but the gain does not grow steadily and every interval includes zero.

## Which mistakes it exploits

- **Best sign of exploiting:** `leak_limper`, whose interval only just includes zero. Then, much more weakly, `leak_nit` and `leak_overbluff`. The first two are preflop mistakes.
- **Little or no gain seen:** `leak_station`, `leak_overfold` and `leak_honest`. A station and an overfolder should be easy to exploit, so these are the clearest gaps to investigate. The intervals are wide enough that a real gain of 30 bb/100 or more could still be hidden.

This test does not show why some mistakes were missed.

## What the test could detect

The result was noisier than the pilot suggested. The primary standard error was 7.3, not 5.7, so the smallest difference it could reliably detect (80% power) was about 20 bb/100, not 16. If the true gain is near 12 bb/100, a new test would need roughly 100 sessions per opponent on unused seeds. This holdout must not be extended.

## Changes to how it was run

The plan named 8 workers on four CPU cores with the default NumPy solver. At the owner's request to make it faster, the run was stopped and resumed twice, before anyone had seen a win rate:

| From | Workers | Solver kernel | Arms finished |
|---|---:|---|---:|
| 15:16 | 8, on 4 cores | NumPy | 114 |
| 17:16 | 12, on 6 cores | NumPy | 16 |
| 17:40 | 12, on 6 cores | optional `numba` 0.68.1 | 446 |

- Cards, opponents, sessions, code and rules did not change. Unfinished arms were discarded unseen and replayed from their start.
- The solver uses fixed iteration counts, not time limits, so CPU load should not affect decisions. Two full pilot arms replayed with NumPy under the heavier load were identical to the saved ones.
- Before the switch to `numba`, four full pilot arms matched the saved NumPy results in every recorded field except run time. Two 40-hand comparisons matched too, and the project's 8 kernel tests passed.
- `numba` was kept in a temporary folder. It is not installed in the project.

## What this test cannot show

- **Real players.** These are simulated mistakes added to a rule-based bot. Real players make several mistakes at once and change over time.
- **Other formats.** It is heads-up only, 100 bb deep, with no rake, and each session starts with an empty profile and lasts 200 hands.
- **True GTO.** `solver` is an approximation with two postflop bet sizes plus all-in, solving one street at a time.
- **No gain.** "Not proven" does not mean the reads are useless. The data fit anything from a tiny loss to a gain of about 27 bb/100.

## Recommended next step

**Test starting reads from a typical player type instead of near 50%, first on development seeds.**

The hands 1-50 result is consistent with this idea: the estimated gain there is about zero, against +16 [-1, +33] over hands 51-200 (an extra calculation, not registered). It does not prove it, because the hands 1-50 interval is 49 bb/100 wide.

The likely benefit is limited. If hands 1-50 rose to the later level, a 200-hand session would gain only about 4 bb/100, which this kind of test cannot detect. So measure it on hands 1-50 of many short sessions, where the whole effect shows, and keep the same safety rule for sensible opponents. A wrong starting guess can cost money. Register a new holdout only if development results show a gain large enough to detect.

## Regular tests

Same command filter as step 1 (`-m "not machine_exact"`), each test file in its own process, six at a time:

| | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Step 1, unchanged `main` | 1,485 | 0 | 8 |
| After this work | 1,543 | 0 | 8 |

The 58 extra tests are the new ones for the opponents and the paired test. In the first step 1 run, 12 of the 1,485 failed because of over-long temporary paths in my test runner, and passed once those paths were shortened. The skipped tests need the optional `numba` package (6) or a built frontend (2). The 5 `machine_exact` tests and the frontend tests were not run; no frontend code changed.

## Files

- Result: `benchmark-results/gain-over-gto/holdout/analysis.json`, `plan.json` and `run.log`, added to git.
- Raw sessions: 576 files in the same folder, 18 MB, git-ignored and only on this PC.
- Code: `backend/simulation/leak_bots.py` and `backend/simulation/gain_over_gto.py`.
- A separate calculation from the raw hands gave the same estimates, with a primary interval of [-2.2, +26.3] from its own random resamples.
