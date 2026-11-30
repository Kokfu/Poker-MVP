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

The corresponding range-expert pilot is in progress.
