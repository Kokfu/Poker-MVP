# Postflop speed options

The target is a one-second p95 for a fresh Coach request. The existing
full solve remains the default. The November 27 reference run reported
approximately 1.06 seconds on the flop, 1.96 on the turn and 2.42 on the
river. The existing quick answer matched the full solve's action in
75 of 144 postflop spots.

## November 28 measurements

The iteration curve uses all 192 checked-in reference requests and the
fixture's synthetic opponent histories. It checks the default response
fingerprint on every spot, then compares constant postflop budgets of
8, 16, 32 and 48 iterations. The default uses 60 on the flop, 70 on the
turn and 80 on the river. Each budget runs in a separate process with a
fresh temporary database and cache. The timing covers request-model
validation and the advice handler. It excludes HTTP transport.

P95 is the nearest-rank percentile for each street. Action agreement
compares the selected action. Action and size agreement also compares
the exact target amount. EV cost is the full solution's value for its
chosen action minus its value for the candidate action, in big blinds.
It uses the full solution's continuation and reports coverage when the
candidate action or size is absent from that solution's action menu.
The estimate can be negative because the default samples a mixed policy.

The component profiling attempt stalled before the first spot in the
isolated HTTP test client. A retry reached 20 matching reference
fingerprints before a Windows access violation during the Python
traceback timer. No complete component measurements survived. A
seven-second scratch health probe reproduced the HTTP client stall in
the isolated shell and returned HTTP 200 outside that shell. The
iteration curve uses the direct handler and has no traceback timer.

The 100 bb precompute experiment fixes a 2.5 bb button raise,
big-blind call and big-blind flop check, with no opponent profile. The
existing exact cache keys include the board and hero combo. Even with
one canonical order for each board, a fixed line has
22,100 × 1,176 = 25,989,600 possible board-and-hero combinations before
accounting for selection effects from preflop strategy.

## Iteration curve and previews under concurrent learning load

The November 27 run starting at 16:23 MYT matched all 192 default
response fingerprints. It took 11 minutes 2 seconds. The learning
control ran throughout the curve. Timing varied across arms. Preflop
uses the same budget in every arm and its p95 ranged from 1.01 to
3.78 seconds. A randomized, per-spot timing repeat can quantify the
latency differences with less exposure to host variation.

| Option | Preflop p95 | Flop p95 | Turn p95 | River p95 | Same action | Same action and size | Mean EV cost | Extra disk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Default 60/70/80 | 3.78 s | 3.86 s | 8.15 s | 10.20 s | 144/144 | 144/144 | 0 bb | 0 |
| 8 iterations | 3.307 s | 1.247 s | 2.436 s | 3.227 s | 108/144 | 101/144 | 0.4361 bb (144/144) | 0 |
| 16 iterations | 1.014 s | 0.683 s | 1.179 s | 1.301 s | 115/144 | 108/144 | 0.2385 bb (144/144) | 0 |
| 32 iterations | 1.079 s | 0.883 s | 1.417 s | 1.704 s | 127/144 | 123/144 | 0.1423 bb (144/144) | 0 |
| 48 iterations | 2.767 s | 3.389 s | 4.994 s | 6.300 s | 134/144 | 133/144 | 0.1810 bb (144/144) | 0 |
| Current quick answer | — | 0.005 s | 0.006 s | 0.009 s | 75/144 | 75/144 | 7.6720 bb (144/144) | 0 |
| Expert rule preview | — | 0.002 s | 0.002 s | 0.003 s | 61/144 | 48/144 | 2.7304 bb (79/144) | 0 |
| Precomputed exact flop hit | — | 0.380 s | — | — | 12/12 hits | 12/12 hits | 0 bb on hits | 28.52 MiB for 12 |

All four fixed budgets matched the 48 preflop actions and sizes. The
largest observed EV costs for 8, 16, 32 and 48 iterations were 21.04,
14.99, 14.63 and 22.85 bb, respectively. At 48 iterations five spots
lost at least 1 bb against the full solution's action. At 16 iterations
twelve did. The mean can obscure large discrepancies on individual
spots. Expert sizing mapped to the full action menu on 79 spots, so
its displayed EV average covers a narrower set than the current quick
answer.

The 16-iteration arm achieved sub-second flop p95 in this run. Every
fixed budget exceeded the target on the turn and river. Keep full
advice as the default. The 48-iteration arm is an owner option for
offline evaluation because it agreed on the most actions and sizes.
Its 22.85 bb outlier weighs against enabling it for regular advice.

## Exact precomputed flops

The 12 fixed-line trials included three examples in each texture
group. A deliberate exact replay hit disk 12 times out of 12 after
the memory caches were cleared. Cold p95 was 938.90 ms and disk-hit
p95 was 380.33 ms. The temporary SQLite file used 29,908,992 bytes.
The mean payload was 2,487,615 bytes.

The 22,100 unordered boards include 10,296 two-tone boards, 6,864
rainbow boards, 3,796 paired or tripled boards and 1,144 monotone
boards under this grouping. Three sampled exact entries fit an 8 MiB
payload budget before SQLite overhead. For uniformly sampled boards
and hero cards in this fixed line, three exact entries cover about
0.0000115% of requests. That estimate assumes a canonical board
order and excludes other preflop sizes. Texture coverage alone does
not cause a cache hit. A separate bundled cache of these exact
entries would rarely hit fresh deals.

## Exact implementation candidates

Replacing the normalization copies in CFR preserved the exact
policies in the synthetic microbenchmark. At 169 and 600 combos
the candidate was slower, so it was discarded.

The chosen lock-fitting change skips the last scale update, which
the solver never reads. C- and Fortran-order synthetic cases with
169, 600 and 1,100 combos returned identical fitted policies. At
1,100 combos the median across repeated batches of 300 calls went
from 442.23 to 422.06 ms for C-order arrays and from 834.59 to
802.41 ms for Fortran-order arrays. Those are component timings.
The implementation passed 84 focused tests and all 1,190 backend
tests. The independent post-commit reference replay matched all 192
default responses.

Set `POKER_COACH_POSTFLOP_ITERATIONS` to `8`, `16`, `32` or `48`
before starting Coach to try an experimental budget. An unset variable
uses the full policy. The solve cache keys include the iteration
budget, so it keeps exact and reduced policies separate.

## Randomized timing repeat

The repeat ran 12 requests per street in randomized budget order.
It cleared the memory solve and equity caches for each request,
disabled disk caching and verified the default fingerprint on all
36 spots. The table shows the median ratio of the candidate time to
the full-solve time for the identical request.

| Budget | Flop | Turn | River |
| --- | ---: | ---: | ---: |
| 8 | 0.391 | 0.389 | 0.328 |
| 16 | 0.434 | 0.483 | 0.465 |
| 32 | 0.637 | 0.656 | 0.651 |
| 48 | 0.868 | 0.813 | 0.811 |

Each lower budget reduced the median paired time on every street.
The p95 at 12 samples is the slowest request. The best p95 across
the reduced arms was 1.13 s on the flop, 1.81 s on the turn and
1.84 s on the river. This timing repeat did not reach sub-second p95.

## Compressed flop payloads

Lossless compression fit all 12 fixed-line entries in 7,397,376 bytes
of SQLite storage, down from 29,908,992 bytes. All 12 deliberate
repeat answers matched. In this run the compressed disk-hit p95
was 616.32 ms and the incremental median encode cost was 269.07 ms.
Timing varied between the two runs. Compression lifts modeled uniform
coverage of the 12 entries to about 0.0000462% for the fixed line.
That coverage still weighs against shipping a bundled exact cache.

## December 1 direct cold-advice profile

The direct advice handler matched every fingerprint in a fixed
12-turn and 12-river sample. Each request started with empty solve,
equity, locked-preflop and profile caches. Static preflop chart assets
were already loaded. The scratch database held the synthetic reference
histories. Disk caching was disabled for the profile. No learning job
was running.

The 24 calls took 30.00 seconds under `cProfile`. The component timers
charge nested work once. Locks include both building reads and fitting
the locked frequencies inside CFR. Explanation includes the action
EVs and equity information shown with the recommendation.

| Component | Share of wall time |
| --- | ---: |
| Equity matrices | 17.09% |
| CFR excluding measured lock work | 46.80% |
| Locks | 30.10% |
| Replay | 2.92% |
| Explanation | 0.16% |
| Other | 2.92% |

| Function | Cumulative seconds | Self seconds |
| --- | ---: | ---: |
| `main.coach_advise` | 30.00 | 0.00 |
| `main._coach_call` | 30.00 | 0.00 |
| `service.advise` | 30.00 | 0.00 |
| `bot.decide_decision` | 28.51 | 0.00 |
| `bot._decide` | 28.50 | 0.00 |
| `cfr.solve` | 22.79 | 0.03 |
| `cfr.iterate` | 22.65 | 2.40 |
| `advisor._solve` | 21.42 | 0.00 |
| `exact_cache.get_or_compute` | 21.42 | 0.03 |
| `advisor.compute` | 21.41 | 0.01 |
| `bot._solve` | 21.40 | 0.15 |
| `bot._street_solve` | 20.60 | 0.00 |
| `cfr.policy` | 11.65 | 1.02 |
| `cfr.fit_frequencies` | 7.61 | 4.82 |
| `cfr._terminal_values` | 7.41 | 7.12 |

The largest self times in the table are terminal values and the
frequency-fitting loop. These are the first targets for quiet paired
timing. [Machine-readable measurements](jobs/dec01-coach-direct-profile.summary.json)

### First paired timing trials

On the same 12 turn and 12 river requests, each spot ran the
unchanged control and both allocation candidates in a seeded random
order. Each call used cold memory and disk caches, with disk caching
enabled. Every one of the 72 fingerprints matched. The lock-fitting
candidate also matched the original arrays across the tested numeric
types, C and Fortran layouts, and round counts.

| Candidate | Median paired turn speed-up | Median paired river speed-up | Turn p95 | River p95 |
| --- | ---: | ---: | ---: | ---: |
| Unchanged control | — | — | 2.071 s | 2.525 s |
| Reuse fitted, column-sum and aggregate buffers | −1.96% | +1.08% | 2.308 s | 2.227 s |
| Apply fold terminal adjustments in place | −2.08% | −0.77% | 1.799 s | 2.244 s |

Both candidates missed the 5% paired median threshold. The next
trial removes reach propagation that cannot feed a lock fit.
No learning jobs ran during these timings.
[Paired observations](jobs/dec01-coach-exact-speed.summary.json)

### Skip reach work that cannot feed a lock

CFR built reach probabilities for every stale player and wrote
probabilities at terminal children even when the only reader was a
future locked decision. The candidate tracks stale players with a
lock and propagates their reaches only to decision children. The
fits retain the original multiplication and reduction order.

On the same 12 turn and 12 river spots, the seeded before/after trial
matched all 48 fingerprints. Median paired time improved **8.00%**
on the turn and **6.01%** on the river. Turn p95 fell from 2.917 to
2.756 seconds and river p95 from 2.918 to 2.403 seconds. The cache
lock-ordering change was present in both arms. The trial ran with
no learning job. The speed threshold passed. The full reference
suite will check the production change after the learning arms finish.
[Paired observations](jobs/dec01-coach-lock-reach.summary.json)

### Cache serialization outside the write lock

The disk cache now prepares its ZIP payload and directory before
acquiring the revision lock. The cache still checks the generation
under that lock before the SQLite write. Both the exact postflop
payload and the locked-preflop policy use this ordering.

The focused race tests stalled packing deliberately, let Delete all
finish, and then released packing. The old request returned its
answer and the cache stayed empty. This passed on both paths, along
with the existing races that pause the solve itself.

The isolated lock-order comparison matched all 96 fingerprints,
using 12 cold spots per street and no learning job. This is a
single-request workload. Its elapsed times include both packing
and writing, so the primary gain is that packing does not hold up
an unrelated cache operation. The measurements varied across
individual requests.

| Street | Median paired speed-up | Old p95 | New p95 |
| --- | ---: | ---: | ---: |
| Preflop | −4.70% | 0.622 s | 0.819 s |
| Flop | −20.85% | 2.012 s | 2.540 s |
| Turn | +2.27% | 4.353 s | 3.647 s |
| River | −6.69% | 2.643 s | 3.810 s |

The solver's lock-reach candidate was outside this comparison.
[Paired observations](jobs/dec01-coach-cache-order.summary.json)

### First combined cold repeat

The working cache and solver changes matched all 96 fingerprints
across 12 spots per street. Compared with the previous version, the
median paired margin was +1.67% preflop, −9.89% on the flop, −7.78%
on the turn and −18.99% on the river. The corresponding p95 values
were 0.968, 2.912, 3.460 and 6.072 seconds. The run had no learning
jobs active. It disagreed with the isolated solver trial, so the
next repeat will include 24 spots per street and a cache-ordering
control to measure the solver change separately.
[Paired observations](jobs/dec01-coach-final-speed.summary.json)

### Larger repeat and retained code

The next quiet comparison used 24 spots per street and ran all three
arms in randomized order on each spot. All 288 fingerprints matched.
With cache ordering held fixed, skipping lock-reach work changed the
median paired time by +2.23% on the flop, −1.95% on the turn, and
+0.99% on the river. It missed the 5% threshold and was removed.
The cache-ordering change stays for the measured write-lock behavior
and Delete-all race guarantee.

| Street | Old p95 | Retained cache-ordering p95 | Median paired speed-up |
| --- | ---: | ---: | ---: |
| Preflop | 0.521 s | 0.543 s | −0.35% |
| Flop | 1.160 s | 1.144 s | +1.78% |
| Turn | 1.901 s | 1.795 s | +0.78% |
| River | 2.354 s | 2.276 s | +0.04% |

The large repeat shows little change in typical single-request
latency with the retained code. These measurements include disk
serialization and writes to a cold scratch cache. The separate
contention follow-up measures the time other cache operations spend
waiting for the lock.
[Paired observations](jobs/dec01-coach-speed-repeat.summary.json)

To rerun the all-street comparison from the repository root in PowerShell:

```powershell
$timingScratch = Join-Path $env:TEMP 'poker-overnight-1201'
New-Item -ItemType Directory -Force $timingScratch | Out-Null
git show '1930e89:backend/solver/cfr.py' > (Join-Path $timingScratch 'cfr-before.py')
git show '1930e89:backend/coach/solve_disk.py' > (Join-Path $timingScratch 'solve-disk-before.py')
Set-Location backend
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
& ./.venv/Scripts/python.exe -m coach.profile_cold --scratch $timingScratch --before (Join-Path $timingScratch 'cfr-before.py') (Join-Path $timingScratch 'solve-disk-before.py') --per-street 24
```

### Cache lock contention follow-up

A second thread tried to read the cache revision as a worker began
serializing the same synthetic postflop solve in 24 randomized
before/after pairs. Each request used a fresh scratch cache file.
No learning job ran. Median packing time was 9.95 ms before and
9.56 ms after. The revision read took a median of 39.16 ms before
and 0.029 ms after. Its p95 fell from **55.83 ms to 0.053 ms**.
The effect measures lock contention during a write.
[Paired observations](jobs/dec01-coach-cache-contention.summary.json)

From `backend`, rerun the contention probe with:

```powershell
& ./.venv/Scripts/python.exe -m coach.cache_contention --scratch $timingScratch --before (Join-Path $timingScratch 'solve-disk-before.py') --trials 24
```

### Immediate disk-cached repeats

Measured the same request twice for 12 turn spots and 12 river
spots. Each pair started with a fresh scratch disk cache. The
memory caches were cleared before both calls. All 24 repeat
requests hit at least one stored postflop policy. All 48 response
fingerprints matched.

| Street | Cold p95 | Immediate repeat p95 | Repeats with a disk hit |
| --- | ---: | ---: | ---: |
| Turn | 1.791 s | 0.297 s | 12 of 12 |
| River | 2.286 s | 0.189 s | 12 of 12 |

No learning jobs ran during timing. This tests consecutive
identical requests while their entries are still in the bounded
disk cache. [Repeat observations](jobs/dec01-disk-repeat.summary.json)
