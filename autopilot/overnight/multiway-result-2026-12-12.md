# Multiway range calibration — December 12–13, 2026 MYT

The opponents are synthetic. These results measure decision quality against the driver's policies only.
The small blind was the designated opener. Each policy saw its own cards and the board available when it acted.

## M3 holdout

The single run used seeds 13,000,000–13,018,999. It produced 19,000 spots, including 7,646 facing a bet. All arms used 20,000 advice draws and the same seed within each spot. A used uniform hands, B entered actions, C an implicit postflop range, and D both sources of range information.

True equity used exact enumeration wherever cheap. The 4,751 preflop estimates used 200,000 independent draws each, with a per-spot 95% Hoeffding bound of 0.304 percentage points. In 24 facing-a-bet spots the required equity fell within that bound.

| Arm | Mean regret (bb) | Equity error (pp) | Decision error (%) | Bet/check agreement (%) | Changed action vs A | Changed fold/continue vs A |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2.585 | 12.61 | 22.99 | 90.85 | 0 | 0 |
| B | 1.973 | 11.84 | 17.62 | 90.65 | 1,053 | 587 |
| C | 2.536 | 12.45 | 22.46 | 90.95 | 166 | 75 |
| D | 1.954 | 11.81 | 17.64 | 90.65 | 1,057 | 587 |

Grouped cells show regret in big blinds, absolute equity error in percentage points, and decision error as a percentage, in that order. Regret and decision error use only spots facing a bet. The family label in those spots follows the opponent who set the price. Other opponents still mixed policies, so a card-blind opener could share a table with players whose actions carried information.

### Policy family

| Group | Spots | Facing a bet | A | B | C | D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tight | 4,816 | 1,906 | 1.859 / 12.63 / 23.29 | 1.381 / 11.79 / 17.63 | 1.877 / 12.46 / 22.77 | 1.383 / 11.77 / 17.73 |
| loose-passive | 4,278 | 602 | 0.962 / 13.00 / 23.59 | 0.729 / 12.92 / 18.27 | 0.949 / 12.84 / 23.09 | 0.727 / 12.84 / 18.11 |
| aggressive | 5,186 | 3,396 | 3.914 / 12.48 / 24.00 | 2.961 / 10.89 / 17.87 | 3.794 / 12.32 / 23.47 | 2.930 / 10.90 / 17.90 |
| card-blind | 4,720 | 1,742 | 1.350 / 12.37 / 20.49 | 1.123 / 11.96 / 16.88 | 1.353 / 12.24 / 19.92 | 1.098 / 11.92 / 16.88 |

### Opponent count

| Group | Spots | Facing a bet | A | B | C | D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 5,931 | 2,364 | 2.666 / 16.13 / 32.83 | 1.734 / 14.79 / 23.60 | 2.582 / 15.92 / 31.77 | 1.741 / 14.75 / 23.65 |
| 3 | 5,818 | 2,361 | 2.639 / 13.17 / 22.83 | 1.885 / 12.38 / 17.58 | 2.583 / 13.00 / 22.45 | 1.898 / 12.35 / 17.75 |
| 4 | 3,394 | 1,381 | 2.768 / 10.51 / 17.74 | 2.458 / 10.08 / 14.55 | 2.714 / 10.38 / 17.52 | 2.398 / 10.05 / 14.34 |
| 5 | 2,350 | 936 | 2.792 / 8.69 / 14.96 | 2.462 / 8.50 / 12.71 | 2.817 / 8.59 / 14.74 | 2.434 / 8.47 / 12.82 |
| 6 | 1,507 | 604 | 1.322 / 7.46 / 9.60 | 1.378 / 7.32 / 8.94 | 1.330 / 7.39 / 9.27 | 1.241 / 7.31 / 8.77 |

### Decision street

| Group | Spots | Facing a bet | A | B | C | D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| preflop | 4,751 | 2,167 | 0.184 / 6.87 / 24.18 | 0.123 / 6.42 / 17.77 | 0.184 / 6.87 / 24.18 | 0.123 / 6.42 / 17.77 |
| flop | 4,662 | 1,653 | 0.823 / 10.95 / 22.08 | 0.559 / 10.24 / 17.24 | 0.776 / 10.76 / 21.11 | 0.572 / 10.22 / 17.66 |
| turn | 4,872 | 2,000 | 3.029 / 14.09 / 21.20 | 1.954 / 13.12 / 15.80 | 2.963 / 13.88 / 20.55 | 1.941 / 13.08 / 15.95 |
| river | 4,715 | 1,826 | 6.545 / 18.51 / 24.37 | 5.468 / 17.56 / 19.77 | 6.452 / 18.27 / 23.71 | 5.391 / 17.50 / 19.33 |

### Registered decision

| Arm | Paired difference (bb) | 95% interval (bb) | Holm fallback | Family guard failures | Latency |
| --- | ---: | --- | --- | --- | --- |
| D | -0.6317 | [-0.8089, -0.4435] | — | None | Fail |
| B | -0.6127 | [-0.7889, -0.4244] | Pass | None | Fail |
| C | -0.0493 | [-0.0944, -0.0059] | Pass | None | Fail |

All three arms met the registered accuracy checks. D lowered mean regret by 24.4%. After it failed the latency check, B and C both passed the Holm fallback, with one-sided bootstrap p-values of 0.00010 and 0.01610. All three arms failed latency. Both settings are opt-in.

## M4 latency tests

The Windows host checks classified the timing pass as **quiet**. Arm A used the archived main checkout at d8a16f1. The adapter reused the repository's synthetic fixtures and expanded their seat patterns to five opponents. It timed the normal API in-process with engine warmup off.

The host passed its last two quiet checks at 01:56 and 02:01 MYT. CPU time was 25% and 4%, with 1,975 MiB and 1,886 MiB free. The typical-history limits were 1,500 ms at two and three opponents and 110% of baseline p95 at five. The five-opponent limit was 1,260.42 ms. Even C, the fastest range arm at that count, took 1,682.51 ms. B and D also exceeded the three-opponent limit.

The maximum-history cohort is descriptive. B and D received all 32 action entries. A and C used the same boards and pot sizes with no action entries, matching how those arms accept input.

| Arm | Opponents | Typical median (ms) | Typical p95 (ms) | 32-action median (ms) | 32-action p95 (ms) | 32-action requests rejected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 614.43 | 832.44 | 208.49 | 288.21 | 0 |
| A | 3 | 731.49 | 848.06 | 274.99 | 309.65 | 0 |
| A | 5 | 1050.39 | 1145.84 | 361.92 | 377.65 | 0 |
| B | 2 | 1079.48 | 1469.23 | 1190.21 | 1872.44 | 0 |
| B | 3 | 1322.28 | 1862.97 | 1527.36 | 2116.50 | 0 |
| B | 5 | 1790.85 | 2109.73 | 1610.38 | 5908.37 | 0 |
| C | 2 | 557.87 | 901.85 | 216.37 | 282.04 | 0 |
| C | 3 | 929.03 | 1108.72 | 279.34 | 347.19 | 0 |
| C | 5 | 1354.55 | 1682.51 | 554.25 | 618.56 | 0 |
| D | 2 | 1125.84 | 1380.78 | 1220.77 | 1681.89 | 0 |
| D | 3 | 1322.57 | 1733.63 | 1355.64 | 1921.13 | 0 |
| D | 5 | 1813.02 | 2022.63 | 1341.36 | 4201.63 | 0 |

## M5 largest-regret spots

The examples below are the highest-regret errors within each arm. The pattern counts describe each arm's 12 worst errors, or all errors when there were fewer.

| Arm | Leading families | Leading streets | Leading hand types |
| --- | --- | --- | --- |
| A | aggressive (9), tight (3) | river (9), turn (3) | Pair (5), Two Pair (5), Full House (1) |
| B | aggressive (11), tight (1) | river (11), turn (1) | Pair (8), Two Pair (4) |
| C | aggressive (9), tight (3) | river (9), turn (3) | Pair (5), Two Pair (5), Full House (1) |
| D | aggressive (11), tight (1) | river (11), turn (1) | Pair (8), Two Pair (4) |

| Arm | Seed | Family | Street | Hero | Required | True equity | Advice | Regret (bb) |
| --- | ---: | --- | --- | --- | ---: | ---: | --- | ---: |
| A | 13,016,861 | aggressive | river | Ks Kc | 26.2% | 100.0% | fold | 190.00 |
| A | 13,015,689 | aggressive | river | Qd 5s | 34.3% | 100.0% | fold | 109.00 |
| B | 13,001,454 | aggressive | river | 5c 9s | 8.3% | 100.0% | fold | 365.50 |
| B | 13,016,861 | aggressive | river | Ks Kc | 26.2% | 100.0% | fold | 190.00 |
| C | 13,016,861 | aggressive | river | Ks Kc | 26.2% | 100.0% | fold | 190.00 |
| C | 13,015,689 | aggressive | river | Qd 5s | 34.3% | 100.0% | fold | 109.00 |
| D | 13,001,454 | aggressive | river | 5c 9s | 8.3% | 100.0% | fold | 365.50 |
| D | 13,016,861 | aggressive | river | Ks Kc | 26.2% | 100.0% | fold | 190.00 |

### What drove regret

On the river, D still incurred 65.9% of its total regret. The aggressive opener accounted for about two thirds of D's total regret and for 44.4% of all facing-a-bet spots. Pairs and two pairs accounted for 78.3% of D's total regret.

D reduced mistaken calls and raises from 1,600 to 1,118 while increasing mistaken folds from 157 to 230. Across all facing-a-bet spots, D lowered regret on 498 and raised it on 89. Its worst error, seed 13,001,454, was a river bluff from the aggressive opener. Hero held 9♠ 5♣ on A♣ 9♦ 4♣ 6♠ Q♣. The call needed 8.3% equity and Hero actually had 100%. A estimated 12.9% and called. D estimated 3.9% and folded, costing 365.5 big blinds by the registered regret measure.

Test separate priors for the player who opened, the players who called, and their positions. Include fresh cases where different seats can take the lead and several seats bluff. Pay particular attention to large river pots, where underestimating the chance of a bluff makes some folds expensive.

## Evidence

The [registration](../prereg-multiway-ranges.md) includes the frozen policy definitions and seed range. The [development tables](jobs/dec12-13a-dev.json) include family by opponent count. The [accuracy tables](jobs/dec12-13a-holdout-accuracy.json) and [error study](jobs/dec12-13a-holdout-study.json) summarize the single holdout. The paired journal and logs are in the overnight Temp folder.

The [latency summary](jobs/dec12-13a-latency.json) includes the quiet-host checks, per-street distributions and rejected maximum-history requests. The [final gate](jobs/dec12-13a-holdout-final.json) records the decision.

### Reproduction

Use the frozen worktree and its archived main baseline. The PowerShell commands below use a fresh filename for each output. The report command reads the original holdout journal and applies the latency decision without dealing new spots.

```powershell
$python = 'C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp/backend/.venv/Scripts/python.exe'
$scratch = 'C:/Users/kokfu/AppData/Local/Temp/poker-1212-multiway'
$env:COACH_DB_PATH = Join-Path $scratch 'repro-scratch.sqlite'
& $python -B autopilot/overnight/multiway_calibration.py run --start 0 --spots 640 --workers 4 --output $scratch/dev-new.jsonl
& $python -B autopilot/overnight/multiway_calibration.py report $scratch/dev-new.jsonl --output $scratch/dev-new.json
& $python -B autopilot/overnight/multiway_calibration.py report $scratch/holdout.jsonl --latency $scratch/latency.json --output $scratch/gate-copy.json
& $python -B autopilot/overnight/jobs/dec12-13a-timing.py --repo $scratch/main-archive --arm A --output $scratch/a-typical-copy.json --db $scratch/a-timing-copy.sqlite
& $python -B autopilot/overnight/jobs/dec12-13a-timing.py --repo . --arm D --max-history --output $scratch/d-maximum-copy.json --db $scratch/d-timing-copy.sqlite
Set-Location backend
& $python -B -m coach.reference_spots --progress
& $python -B -m pytest -q -p no:cacheprovider -m 'not machine_exact'
```

For each timing arm, run the adapter with and without the maximum-history option. Use the archived checkout for arm A and the worktree for B, C, and D.


## Validation before morning closeout

Full backend CI finished with 1,281 passed, 2 skipped and 5 deselected. The extra heads-up verification at 02:33 MYT on December 13 matched all 192 checked-in fingerprints with defaults. The worktree contained the same backend code for both checks.

The scheduled 06:30 repeat waited for the 2 GiB free-memory requirement. The first reading was 781 MiB.

The scheduled attempt and one late retry both exited before starting the reference command. The final memory reading before cutoff was 684 MiB. The earlier run supplies the 192 exact matches.

## Morning checks

The morning heads-up reference check remains unverified. The default flags continue to use the backend revision validated in M1.
