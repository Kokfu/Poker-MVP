# Draft strength gate for capped opponent locks

On 24 matched development sessions at offset 147200, the 0.40 cap
scored +103.78 [+53.61, +153.27] bb/100 versus cumulative profiles
with the current weights. The comparison with fresh profiles was
−42.36 [−112.89, +21.09] bb/100. Against range expert at offset
153800, the cap scored +68.33 [+2.31, +135.76] bb/100 versus
cumulative and −52.50 [−126.34, +14.67] versus fresh. Each arm and
opponent played 2,880 hands with zero illegal actions, engine or
solver fallbacks, or deal mismatches. Both comparisons against
cumulative qualify the cap for a proposed strength gate.

## Arms and independent blocks

- Candidate with cumulative profiles and lock weights 0, 0.16, 0.29
  and 0.40.
- Baseline with cumulative profiles and current weights 0, 0.30,
  0.55 and 0.75.
- Fresh control with current weights and empty profiles at the start
  of each session.

For `expert` and `range_expert`, use 12 independently initialized
blocks of eight 60-hand sessions per arm. Replay each deal with the
solver in both seat orientations. Use 10,000-chip starting stacks
with 50/100 blinds. Save each orientation's profiles between
sessions within the block for the candidate and cumulative baseline.
The same dealt hands must be used across all three arms. The expert
and range expert keep their ordinary access to public reads.

Each arm and opponent gives 96 paired sessions and 11,520 individual
hands. The block runner should use the rules and deal checks from
`simulation.duplicate_cli pair`, with a verified reset at each block
boundary. The current carryover controls are development-only. An
approved gate first needs a runner that accepts a frozen
`--seed-set holdout` manifest. Verify profiles start empty, both
orientations resume correctly within a block, and the baseline and
fresh control match exactly in the first session. Freeze the source
revision, runner and manifest in the registration commit before
opening the holdout. No holdout offsets are assigned in this draft.

## Pass rule

The primary contrast is candidate minus cumulative baseline over
sessions 2–8 in bb/100, with equal weight for the two opponents.
Resample intact, paired blocks within opponent for 2,000 percentile
bootstrap draws with statistics seed 91002. Report 95% intervals for
each opponent and for the pool. Also report candidate minus fresh
over the same sessions and both full-schedule comparisons.

The gate passes if the pooled primary lower bound exceeds zero,
each opponent's primary lower bound exceeds −60 bb/100 and the
pooled candidate-minus-fresh lower bound exceeds −60 bb/100. Require
zero illegal actions, engine or solver fallbacks, and deal mismatches
in all arms. At 12 independent blocks and an assumed 200 bb/100
standard deviation in block differences, the planning approximation
is about 162 bb/100 for 80% power at the two-sided 5% level. A timed
development pilot should check variance and runtime before the owner
decides whether to register the gate.

The six arms total 576 paired sessions, or 69,120 individual hands.
Allow approximately 7–19 hours at one worker or 3.5–9.5 hours at two,
using one BLAS thread per worker and starting a second worker only
with at least 4 GiB of free physical memory. The owner decides
whether to run the gate. This draft uses only development evidence.

The four-block development prototype took 6 hours 27 minutes for
192 paired sessions on one worker. Extrapolating that pace gives
19 hours 20 minutes serially for the draft gate. The post-first-
session standard deviation against cumulative was 65.39 bb/100
on expert and 63.30 on range expert. Against fresh it was 117.26
and 64.77. Four blocks per opponent give a rough planning estimate.
[Development pilot](cap-block-pilot-2026-12-01.md)

The supplement brought the pilot to six blocks per opponent and
288 paired sessions in about 8 hours 28 minutes. That full-pilot
pace implies about 16 hours 56 minutes serially for the draft gate.
The observed block standard deviations for cap minus cumulative were
65.04 and 62.49 bb/100, respectively. For cap minus fresh they were
95.42 and 53.58 bb/100.

As a planning calculation for 12 blocks per opponent, the pooled
normal-approximation 95% half-width is
`1.96 * sqrt(sd_expert^2 + sd_range_expert^2) / (2 * sqrt(12))`.
This gives 25.52 bb/100 versus cumulative and 30.96 versus fresh.
Using the pilot effects as the centers would put the cap-versus-fresh
lower bound near −59.38 bb/100, close to the draft's −60 margin.
Six blocks per opponent give limited precision on both inputs. The
formal gate still uses the prespecified paired-block bootstrap.
