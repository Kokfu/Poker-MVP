# Capped locks in independently reset development blocks

The pilot uses four independent blocks per opponent at development
offsets 187000 for expert and 193000 for range expert. Each block
replays eight 60-hand sessions in both orientations for the capped,
cumulative and fresh arms. Capped and cumulative profiles reset at
the block boundary. Fresh profiles reset at every session.

The primary comparison averages sessions 2–8 within each block,
then gives each block equal weight. The spread is the sample
standard deviation between block means. The intervals use 2,000
paired block bootstrap draws with statistics seed 91002. With four
blocks per opponent, this pilot estimates variation and runtime
for planning an independent strength gate.

## Expert

All four blocks completed with verified deals and zero illegal
actions, engine fallbacks or solver fallbacks. The saved and fresh
first-session rates matched in each block. The arms played 11,520
hands in total, and the serial pilot took 3 hours 9 minutes.

| Contrast | Sessions | Mean bb/100 [95% interval] | Block standard deviation |
| --- | --- | ---: | ---: |
| Cap minus cumulative | 2–8 | +66.28 [+9.71, +122.86] | 65.39 |
| Cap minus fresh | 2–8 | −16.08 [−117.10, +95.24] | 117.26 |
| Cap minus cumulative | All | +62.83 [+7.11, +118.55] | 68.81 |
| Cap minus fresh | All | −9.24 [−119.69, +94.81] | 117.95 |

[Expert pilot summary](jobs/dec01-cap-pilot-expert.summary.json)

## Range expert

All four blocks completed with verified deals and zero diagnostic
failures. Saved and fresh first-session rates matched in each block.
The arms played 11,520 hands in total, and the serial pilot took
3 hours 17 minutes.

| Contrast | Sessions | Mean bb/100 [95% interval] | Block standard deviation |
| --- | --- | ---: | ---: |
| Cap minus cumulative | 2–8 | +12.58 [−41.15, +66.32] | 63.30 |
| Cap minus fresh | 2–8 | −43.23 [−97.12, +20.04] | 64.77 |
| Cap minus cumulative | All | +8.94 [−26.07, +43.96] | 42.58 |
| Cap minus fresh | All | −39.89 [−72.58, +5.60] | 48.38 |

The estimated gain over cumulative profiles was smaller against
range expert, and the interval crossed zero. Both comparisons with
fresh profiles crossed zero. The eight pilot blocks took 6 hours
27 minutes on one worker. At the pilot's average pace, the draft
gate's 576 paired sessions would take about 19 hours 20 minutes
serially or about 9 hours 40 minutes at two equally paced workers.
[Range-expert pilot summary](jobs/dec01-cap-pilot-range_expert.summary.json)

## Two additional blocks per opponent

The supplement used development offsets 189000 and 195000. All four
additional blocks verified, with zero failed arms. The 96 paired
sessions took 2 hours 1 minute serially. The table gives each of the
six complete blocks per opponent equal weight.

| Opponent | Contrast, sessions 2–8 | Mean bb/100 [95% interval] | Block standard deviation |
| --- | --- | ---: | ---: |
| Expert | Cap minus cumulative | +92.24 [+34.78, +137.05] | 65.04 |
| Expert | Cap minus fresh | −16.16 [−83.51, +55.60] | 95.42 |
| Range expert | Cap minus cumulative | +37.56 [−7.21, +80.44] | 62.49 |
| Range expert | Cap minus fresh | −40.68 [−76.44, +2.71] | 53.58 |

The six-block estimate favors capped carryover over cumulative
against expert. Range expert's interval still includes zero.
Fresh remains inconclusive against the cap for both opponents.
[Expert pooled summary](jobs/dec01-cap-pooled-expert.summary.json)
[Range-expert pooled summary](jobs/dec01-cap-pooled-range_expert.summary.json)
