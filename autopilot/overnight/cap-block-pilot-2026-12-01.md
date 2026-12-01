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

## Sessions of 120 hands

The longer-session follow-up used 12 sessions of 120 hands per
orientation on new development schedules. Each arm played
2,880 hands per opponent. The earlier 60-hand studies used
different deals, so this compares the arms on the longer schedule.

### Expert, offset 164000

All three arms verified their deals with zero diagnostic failures.
The table shows bb/100 and 95% paired session intervals.

| Contrast | All 12 | First six | Last six |
| --- | ---: | ---: | ---: |
| Cumulative minus fresh | −106.65 [−162.03, −50.53] | −64.07 [−118.84, −1.22] | −149.24 [−224.81, −51.56] |
| Cap minus cumulative | +81.64 [+29.23, +128.84] | +76.34 [−6.84, +152.04] | +86.94 [+15.80, +139.92] |
| Cap minus fresh | −25.01 [−74.17, +24.44] | +12.28 [−32.03, +70.25] | −62.30 [−129.38, +18.13] |

### Range expert, offset 169000

All three arms completed 12 paired sessions, for 8,640 individual
hands combined, with zero diagnostic failures. The fresh arm
resumed from session four and finished at 06:29 MYT. The capped
arm ran after final verification and finished at 06:59 MYT.

| Contrast | All 12 | First six | Last six |
| --- | ---: | ---: | ---: |
| Cumulative minus fresh | −57.91 [−133.10, +4.37] | −82.45 [−195.11, +17.58] | −33.37 [−130.86, +39.44] |
| Cap minus cumulative | +68.80 [+33.34, +103.03] | +69.88 [+34.62, +111.27] | +67.72 [+5.22, +124.15] |
| Cap minus fresh | +10.89 [−55.66, +68.79] | −12.57 [−131.19, +90.82] | +34.36 [−25.01, +89.63] |

The cap recovered chips against cumulative in both halves. Both
fresh comparisons have intervals that include zero.
[Cumulative summary](jobs/dec01-long-saved-range_expert.summary.json)
[Fresh summary](jobs/dec01-long-fresh-range_expert.summary.json)
[Capped summary](jobs/dec01-long-cap-range_expert.summary.json)
