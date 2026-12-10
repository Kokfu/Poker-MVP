# Coach speed result (night 11, 2026-12-10)

Branch `overnight/2026-12-10` from `main` 66812f8. Plan:
[coach-speed-plan-2026-12-10.md](../coach-speed-plan-2026-12-10.md)
(committed before any candidate was timed; amendments D and E were
committed before their candidates were timed). Progress log:
[progress-2026-12-10.md](progress-2026-12-10.md).

The run started at 08:04 MYT on December 10 in the daytime, not overnight,
and stopped at 07:00 MYT on December 11 (the brief's stop date was stale;
see the progress file's decisions).

Every timed answer matched its checked-in reference fingerprint or, in hand
order, was identical in every arm. Every candidate was checked against all
192 reference spots. No change moves an answer.

## Baseline (`main` 66812f8, quiet host)

| Measure | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| First-use reference run, p95 (192 spots) | 558 ms | 788 ms | 1,402 ms | 1,831 ms |
| Same, median | 16 ms | 480 ms | 678 ms | 882 ms |
| Same with a 600 ms speculative lead, p95 | 625 ms | 203 ms | 696 ms | 1,315 ms |
| `time_coach_sequence.py first-use`, p95 (16 per street) | | 1,256 ms | 1,935 ms | 1,920 ms |
| `time_coach_sequence.py sequence`, p95 | | 812 ms | 745 ms | 631 ms |

Refresh driver, setting off, hand order (68 next-hand first requests per
gap over two passes): 2.0 s gap median 574 / p95 749 ms (log request p95
104 ms); no gap median 542 / p95 669 ms (log p95 102 ms). Summary:
`jobs/dec10-baseline.summary.json`.

Night 10 measured 351 / 495 / 910 / 1,298 ms (first-use p95) for this same
code. Today's host is slower even when quiet (the first-use run took 2:02
against 1:40), so tonight's numbers are compared only with each other.

### The host

The first baseline attempt ran while other agents' Node tests, Vite
previews, screenshot captures and a browser kept the processor at 97-100%
(night 10's WMI load figure read 24-31% at the same time). It was stopped
and is not used. From then on every job logged the processor-time counter
(`cpu_time`), and timing started only after two checks 5 minutes apart
showed under 30% and at least 1 GB free. Every timing pass below started at
`cpu_time` 0-14%.

### Where the time goes (profiles on `main`)

- Cold, 12 requests per postflop street, every cache cleared (busy host,
  shares only): CFR 37.4%, locked preflop policy 29.0%, equity matrices
  13.0%, lock fitting in postflop solves 10.5%, profile build 7.0%, disk
  cache 2.8%. River alone: CFR 41.1%, preflop policy 25.0%, locks 12.8%,
  equity 12.0%.
- First hero decision after a new card, in hand order (quiet host, 12
  each): after a turn card, median 0.495 s, CFR 53.1%, equity 26.1%
  (waiting for the helper's turn matrix), locks 16.0%; after a river card,
  median 0.277 s, CFR 68.4%, locks 16.8%, equity 7.2%. Tree building,
  replay, profile and preflop lookups are each under 3%.
- Inside the postflop solves of six cold river requests (20 solves, 4.0 s):
  the float32 BLAS products in `_terminal_values` 41%, lock fitting 31%,
  the rest of the iteration loop about 20%.
- The locked preflop re-solve (169 classes, 250 iterations) takes 0.31-0.52 s
  per cold request with an opponent, mostly fixed NumPy call overhead: one
  `fit_frequencies_many` call takes 84 microseconds with one combo and 125
  with 169.

## How candidates were timed

Night 10's amendment-2 protocol (`time_coach_paired.py compare`): 24
reference spots per street, two passes, 12-spot chunks, a fresh
high-priority child per arm and chunk in a seeded random arm order, every
request cold (memory caches cleared, scratch disk cache deleted). Keep
rule: all 192 fingerprints match; pooled median paired speed-up at least
5% on a postflop street with both passes faster; no street more than 2%
slower. Each candidate is judged against the commit before it and against
`main`; the stricter verdict decides.

## Candidates

### A. Depth-batched DCFR (item 3) — dropped

`RangeSolver` stacked each depth's regrets, strategy sums and uniform
strategies by player and action count (no zero padding), so current
strategies, reaches, the backward pass and the regret update ran one
NumPy call per group. Exact: a byte-for-byte test over 160 random trees and
the locked preflop chart tree compared every iteration with the per-node
loop; 192/192 reference spots matched.

### D. Grouped lock pass (amendment D, on A) — dropped

The lock pass propagated each stale player's reaches one depth group at a
time and computed one depth's lock targets at once. Exact (same test with
random lock groups; 192/192).

A and A+D were timed in one three-arm job (`jobs/dec10-pairedAD.summary.json`):

| Pooled median paired speed-up | Preflop | Flop | Turn | River | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| A vs `main` | −4.94% | +3.31% | −1.63% | −0.65% | fails |
| A+D vs A | +1.73% | −4.00% | −2.12% | −1.50% | fails |
| A+D vs `main` | −1.56% | −0.27% | +1.42% | +5.04% (+2.3 / +5.9) | passes alone |

| Pooled p95 | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| `main` | 741 ms | 1,239 ms | 2,103 ms | 2,497 ms |
| A | 696 ms | 1,205 ms | 2,042 ms | 2,491 ms |
| A+D | 820 ms | 1,349 ms | 2,206 ms | 2,425 ms |

A fails; D was to be kept only if A was kept and A+D passed against both
A and `main`, so both were reverted (261c125, ca46672). On the quiet host a
direct check (median of 7 solves, 80 iterations, random 100bb trees) showed
why: grouped versus per-node was river 300 combos 0.125 vs 0.128 s, turn
600 combos 0.387 vs 0.419 s, flop 900 combos 0.661 vs 0.630 s. With about
20 decision nodes, the per-node Python overhead is small next to the
arithmetic; the in-process gain seen earlier on the busy host was noise.

### B. Card-independent work when a street closes (item 4) — skipped

The work that does not need the new card (tree, lock targets, profile and
preflop lookups, replay; earlier streets are already cached in hand order)
is about 2% of the first decision after a new card, under the plan's 15%
gate. What is slow there (the new street's CFR, lock fitting and equity
matrix) all needs the card.

### C. Rebuild after a logged hand, with take-over (item 5) — off by default

With `POKER_COACH_REFRESH_AFTER_LOG=1`, a request now shares an advice
profile build that the rebuild has in flight (the profile is built once),
waits for the rebuild's locked preflop solve through the existing exact
cache future, and makes a rebuild that has not reached its preflop solve
give way while any Coach request is in progress. The log request does no
extra work. New tests cover both paths (`test_coach_refresh.py`). Measured
once with amendment 3's driver and rule (`jobs/dec10-refreshC.summary.json`):

| Gap | First request, off median / p95 | On median / p95 | Log request p95, off / on | Rule |
| --- | ---: | ---: | ---: | --- |
| 2.0 s | 608 / 835 ms | **10 / 13 ms** (+98.4%, passes +98.6 / +98.2) | 124 / 105 ms | passes |
| none | 568 / 720 ms | 632 / **1,266 ms** (limit 756 ms) | | fails |

It fails the no-gap guard, so it stays off. The slow no-gap requests (13
of 68, hero on the button) follow a hand with no hero decision: the
previous rebuild, for the other seat, is already inside its preflop solve,
which never stops part-way, so the request computes alongside it. When the
request arrives before that solve the take-over works (one profile build,
one preflop solve, 330 ms in the traced case).

### E. Exact equity tally (E1) and a split turn board (E2) — dropped

E1 (a2ef970): for a square equity matrix over fewer than 256 runouts,
count the runouts where the row combo ranks strictly higher (uint8) and
take `higher - higher.T`, instead of the int16 subtract/sign/add block
tally. Same integers, so identical matrices (new byte-for-byte test, 18
boards, mutation checks fail 12-36 tests). In process: turn matrix 95 to
61 ms, flop 74 to 50 ms. E2 (15240e2, on E1): when a lone turn board is the
only new matrix, its 48 river cards are split over the two equity helpers;
the lone-turn wait went from 105 to 45 ms. Both matched 192/192 reference
spots. Plan amendment E (cd9725a) was committed before timing, with a new
hand-order driver `time_coach_street_change.py` (first hero decision after
a new turn or river card, answers compared across arms).

The quiet-host gate waited from 10:14 Dec 10 until its 06:30 Dec 11
deadline without finding two quiet checks (the owner was using the PC), so
both timings ran at the deadline: the cold job started at `cpu_time` 9%,
the street-change job at 37%. Treat them as noisier than the others.

Cold paired (`jobs/dec10-pairedE.summary.json`), pooled median paired
speed-up:

| | Preflop | Flop | Turn | River | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| E1 vs `main` | −1.81% | +4.15% | +4.34% | +4.57% | fails (no street at 5%) |
| E1+E2 vs E1 | +0.37% | −0.17% | −0.93% | −6.01% | fails |
| E1+E2 vs `main` | −1.55% | +4.59% | +0.85% | +1.01% | fails |

First decision after a new card, hand order, 24 per street
(`jobs/dec10-streetE.summary.json`; answers identical in all arms):

| | Turn | River | Verdict |
| --- | ---: | ---: | --- |
| E1 vs `main` | +4.32% | −6.36% | fails |
| E1+E2 vs E1 | +9.48% (+5.8 / +11.6) | +4.55% | passes |
| E1+E2 vs `main` | **+14.72%** (+11.0 / +15.8), median 383 to 349 ms | +0.55% | passes |

E2 was to be kept only if E1 was kept. E1 fails against `main` on both
measures, so both were reverted (3da9845). E1+E2 against `main` passes the
street-change measure on its own (turn +14.7%, both passes), which makes it
the best open lead: re-time it on a quiet host, judged as one candidate.

## Before and after against the 1.0 s target

No candidate was kept on by default: A, D and E were reverted, and C is
behind `POKER_COACH_REFRESH_AFTER_LOG`, off by default; while it is off,
its only effect is marking Coach advice requests as in progress. With
default settings the branch gives the same answers as `main` (192/192) by
the same solver path, so the before/after run was not repeated on the busy
host; the baseline above stands for both.

| p95 against the 1.0 s target (`main` = branch defaults) | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| First-use reference run (192 spots) | 558 ms ✓ | 788 ms ✓ | 1,402 ms ✗ | 1,831 ms ✗ |
| Same with a 600 ms speculative lead | 625 ms ✓ | 203 ms ✓ | 696 ms ✓ | 1,315 ms ✗ |
| `time_coach_sequence.py first-use` | | 1,256 ms ✗ | 1,935 ms ✗ | 1,920 ms ✗ |
| `time_coach_sequence.py sequence` | | 812 ms ✓ | 745 ms ✓ | 631 ms ✓ |

Reproduce (from `backend`, with `$env:OPENBLAS_NUM_THREADS='1'` and
`COACH_DB_PATH` pointing at a scratch copy):

```powershell
.venv/Scripts/python.exe -m coach.reference_spots --progress
.venv/Scripts/python.exe -m coach.reference_spots --progress --prefetch-ms 600
```

and from the repo root:

```powershell
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_sequence.py first-use
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_sequence.py sequence
```

"Before" is the same commands on a `git archive 66812f8` copy.

## What is still slow, and the next idea

- Cold turn and river requests are still over 1.0 s at p95. In a cold
  river request, CFR (BLAS products in `_terminal_values` and lock fitting)
  and the locked preflop re-solve (0.3-0.5 s, mostly fixed NumPy call
  overhead) dominate. No exact NumPy restructuring tried tonight reached 5%
  (A, D); the next step there is a compiled kernel for the lock fit and the
  per-node update, which must stay byte-for-byte.
- First decision after a turn card: equity is 26% of it. E1+E2 cut the
  median by 14.7% against `main` on a busy host. Next: re-time E1+E2 as one
  candidate on a quiet host with the street-change driver and the cold job.
- Rebuild after logging (C, off): the no-gap failure comes from a rebuild
  already inside its locked preflop solve. A follow-up (C2) that stops a
  stale rebuild between preflop iterations unless a request waits on it is
  drafted in `%TEMP%/poker-speed-1210/drafts/c2/` (not applied, not tested,
  not in the repo).
