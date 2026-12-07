# Coach speed result (night 10, 2026-12-08)

Branch `overnight/2026-12-08` from `main` 4d3b17f. Plan:
[coach-speed-plan-2026-12-08.md](../coach-speed-plan-2026-12-08.md)
(committed before any candidate was timed, with two dated amendments).
Progress log: [progress-2026-12-08.md](progress-2026-12-08.md).

Every timed answer matched its checked-in reference fingerprint, and every
kept change was checked against all 192 reference spots. No change moves
an answer.

## Baseline (`main` 4d3b17f)

| Measure | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| First-use reference run, p95 (192 spots, disk cache on, fresh scratch cache) | 438 ms | 568 ms | 1,160 ms | 1,539 ms |
| Same, median | | 384 ms | 667 ms | 813 ms |
| Same with a 600 ms speculative lead, p95 | 1,089 ms | 466 ms | 1,639 ms | 3,027 ms |
| `time_coach_sequence.py first-use`, p95 (16 per street) | | 1,497 ms | 1,948 ms | 2,043 ms |
| `time_coach_sequence.py sequence`, p95 | | 1,684 ms | 1,836 ms | 1,184 ms |

Where the cold time went (cProfile, 12 cold requests per postflop street,
every memory cache cleared, disk cache deleted before each request): CFR
30.7%, locked preflop policy 29.6% (inclusive of its own CFR and lock
fitting), lock fitting inside postflop solves 17.0%, equity matrices 13.7%,
profile build 4.6%, disk cache 3.5%.

## How candidates were timed

Paired cold requests in fresh processes: 24 spots per street, the same
spots for every arm, two passes, nearest-rank p95 and the median paired
speed-up per street. Keep rule: all 192 fingerprints match; pooled median
paired speed-up at least 5% on a postflop street; no street more than 2%
slower; both passes faster on the qualifying street.

The host drifted by about a third between processes (low free memory,
desktop apps). The first two runs of candidate 1, one process per arm and
pass, disagreed in sign between passes on every street. Amendment 1 raised
the timing children to high priority and kept writes out of the synced
repository during timing; amendment 2 interleaved the arms in 12-spot
chunks, each chunk a fresh process per arm in a seeded random arm order.
Only amendment-2 runs decided anything.

## Candidates

### 1. Batched lock fitting — kept (407557b)

`RangeSolver.policy` fits all locked nodes of one tree depth in one stacked
`fit_frequencies_many` call; targets, floors and strength blends stay per
node, and the result is bit-identical (new `test_solver_lock_batch.py`).

| Run | Preflop | Flop | Turn | River | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 (one process per arm and pass) | −5.11% | +2.09% | −7.89% | −1.13% | passes disagree |
| 2 (amendment 1) | +10.94% | +7.38% | +5.60% | +0.31% | passes disagree |
| 3 (amendment 2, four arms) | +3.96% | **+11.83%** | **+10.04%** | +3.60% | **kept** |

### 2. Board equity matrices in helper processes — kept (be5518b)

Two spawn helper processes start with the server
(`POKER_COACH_EQUITY_WORKERS`, 0 = off). After the replay, a postflop
request starts its flop, turn and river equity matrices in the helpers
while it loads the profile and the locked preflop policy; the request
thread waits for a pending matrix, or builds it itself if a helper fails.
Matrices are byte-identical (`test_coach_equity_pool.py`).

| Comparison (four-arm run) | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| Helpers alone vs `main` | −4.89% | +4.66% | +14.78% | +12.20% |
| Helpers + batched locks vs batched locks | +3.13% | +2.22% | **+14.13%** | **+14.04%** |

Decided on the second row, the commit before it, since candidate 1 was
kept: both passes agree and no street is slower. Against `main` alone it
failed the keep rule on preflop (an ~80 ms median), reported as an owner
decision.

### 3. Disk-cache writes after the answer — kept (9a0ac8b)

Packing a street solve or locked preflop policy and storing it in the disk
cache now runs on one background writer thread, under the revision the
request started with, so a Delete all in between still prevents the write.
`solve_disk.flush()` waits for pending writes; the timing tools and the
cache tests call it. New test: the answer returns while its cache entry is
still being packed.

| Comparison (two-arm run, control = 5929894) | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| Pooled median paired speed-up | +2.81% | **+7.95%** | **+8.68%** | **+9.16%** |
| Pass 1 / pass 2 | +3.6 / +1.6 | +8.0 / +7.8 | +8.7 / +8.4 | +9.7 / +8.1 |
| Pooled p95, control / candidate | 462 / 407 ms | 852 / 796 ms | 1,289 / 1,218 ms | 1,612 / 1,552 ms |

### 5. Rebuild the locked preflop policy after a logged hand — off by default

`POKER_COACH_REFRESH_AFTER_LOG=1` (plan amendments 3 and 3b). A logged hand
changes the opponent's profile, so the next hand's first request rebuilds
the locked preflop policy. The setting starts that rebuild in the
background right after logging; the policy and its cache key are the same,
and a request during the rebuild waits for it. Measured in hand order
(`time_coach_refresh.py`): 24 reference history hands per opponent kept,
the other 24 logged one by one, the next hand's first hero decision timed,
68 requests per setting over two passes.

| Version | Gap | First request, off median / p95 | On median / p95 | Log request p95, off / on |
| --- | --- | ---: | ---: | ---: |
| 5 (both seats) | 2.0 s | 478 / 1,041 ms | **7 / 15 ms** | 97 / 121 ms |
| | none | 541 / 1,121 ms | 706 / 3,056 ms | 99 / 115 ms |
| 5b (next hand's seat only, after the response) | 2.0 s | 478 / 1,368 ms | **7 / 13 ms** | 202 / 183 ms |
| | none | 409 / 941 ms | 513 / 3,536 ms | 90 / 95 ms |

Both versions failed the pre-registered rule on the no-gap condition
(first requests at most 5% slower at p95 when the next request arrives
at once); version 5 also failed on the log request's p95. After two tries
it stays off by default.

### Not timed

- Calling `np.add.reduce` instead of `ndarray.sum` in the CFR loop gives
  identical bits but the profile puts the saving near 1.5%, below the 5%
  keep threshold.
- Batching the DCFR backward pass by depth (as for the locks) needs regrets
  and strategy sums stored per depth with zero padding. A padded sum can
  turn a -0.0 into +0.0, so it is not clearly exact; the trees have only
  20 decision nodes over 5 depths. Left as an idea.
- The remaining large cost, the BLAS products in `_terminal_values`, keeps
  its float32 rounding only with unchanged matrix shapes.

## Server presolve (item 4) — off by default

`POKER_COACH_PRESOLVE_WORKERS` (default 0 = off; at most 2, and 1 when
less than 4 GB of memory is free). After a confirmed response that leaves
the opponent to act, the server lists the opponent's one-click replies that
keep the hand on the street (the page's 1/2, 1/3, 3/4, pot and all-in
chips, all-in and check) and solves the hero's next decision for each in
separate below-normal-priority processes. The exact street solves come back
to a small memory store and the normal disk cache under the same keys a
confirmed request computes, so a hit is the same answer a cold solve gives
(tested, and checked across both arms of every timing run). The next
confirmed request drops queued presolves; Delete all clears them.
`GET /api/coach/presolve` shows the workers and counts. The launcher and
the Docker command start and stop cleanly with it on and off (tested).

Hand order, 48 sampled reference hands, 12-hand chunks with a fresh server
per arm and chunk, two passes (hero decisions only):

| Setting | Street | Off median / p95 | On median / p95 | Median paired speed-up (pass 1 / 2) |
| --- | --- | ---: | ---: | ---: |
| 1.0 s typing gap | Preflop | 11 / 860 ms | 9 / 785 ms | +2.38% |
| | Flop | 489 / 886 ms | 262 / 864 ms | +14.88% (+15.8 / +8.4) |
| | Turn | 454 / 976 ms | 281 / 911 ms | +5.93% (+6.5 / +4.7) |
| | River | 258 / **598** ms | 142 / **617** ms | +9.26% (+9.1 / +11.3) |
| No gap | Flop | 373 / 885 ms | 376 / 882 ms | −2.25% |
| | Turn | 336 / 832 ms | 368 / 830 ms | −3.43% |
| | River | 222 / 650 ms | 220 / 629 ms | −0.66% |

With the 1.0 s gap, 85 of 342 hero decisions hit a presolve. Requests
that hit none were not slower at p95 (+1.9% and −2.0% by pass; the limit
was 5%). With no gap nothing hits and requests are about 2% slower at the
median. Answering one alternative opponent reply per decision point (1.0 s
gap): one-click chip replies went from a 58-79 ms median to 11-14 ms and
from a 465-470 ms p95 to 353-375 ms; typed amounts that match no chip did
not slow down (p95 553-581 ms off, 342-345 ms on).

**Default stays 0.** The plan's rule also needs the hand-order p95 to
improve on every street, and the river p95 went from 598 to 617 ms (with
19 river decisions per pass the nearest-rank p95 is the slowest one). The
owner can try it with `POKER_COACH_PRESOLVE_WORKERS=1`.

## Before and after against the 1.0 s target

Back-to-back runs on the quiet host after the last change (`main`
4d3b17f snapshot, then the branch; single runs, not paired; summary in
`jobs/dec08-before-after.summary.json`). Every run matched all 192
reference spots and all 48 sequence fingerprints.

| p95 | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| First-use reference, `main` | 436 ms | 560 ms | 1,118 ms | 1,464 ms |
| First-use reference, branch | **351 ms** | **495 ms** | **910 ms** | **1,298 ms** |
| 600 ms speculative lead, `main` | 414 ms | 22 ms | 499 ms | 871 ms |
| 600 ms speculative lead, branch | 358 ms | 22 ms | 326 ms | 668 ms |
| `time_coach_sequence.py first-use`, `main` | | 1,454 ms | 1,591 ms | 1,550 ms |
| same, branch | | 968 ms | 1,156 ms | 1,280 ms |
| `time_coach_sequence.py sequence`, `main` | | 560 ms | 555 ms | 436 ms |
| same, branch | | 483 ms | 516 ms | 391 ms |

Against the 1.0 s first-use target: preflop, flop and turn now meet it;
**the river misses** at 1.30 s (a second run gave 1.26 s). The afternoon
baseline (568 / 1,160 / 1,539 ms) ran with less free memory, so the
back-to-back `main` run is the fairer before.

To reproduce (from `backend`, one BLAS thread):

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -m coach.reference_spots --progress
.venv/Scripts/python.exe -m coach.reference_spots --progress --prefetch-ms 600
cd ..
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_sequence.py first-use
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_sequence.py sequence
```

Run them on `main` (`git archive 4d3b17f` unpacked elsewhere) and on this
branch for the before and after.

## What is still slow, and the next idea

- **River first use (1.3 s p95).** A cold river answer solves flop, turn
  and river in sequence; each street's ranges need the previous street's
  solve, so the chain cannot run in parallel. CFR iterations (35% of cold
  time), the locked preflop policy (24%, cached per profile) and lock
  fitting (8.5%) remain. Next idea: store regrets and strategy sums per
  tree depth so the DCFR backward pass runs one NumPy call per depth
  instead of one per node, with a bit-exactness test that covers signed
  zeros.
- **First decision on a new street.** In hand order, the slowest requests
  are the first hero decision after a turn or river card, which presolve
  cannot prepare (the card is unknown). Next idea: after the opponent's
  call closes a street, start the next street's work that does not depend
  on the card.
- **First hand after logging a hand.** A logged hand changes the profile,
  so the next hand's first request rebuilds the locked preflop policy
  (median about 0.48 s, p95 up to 1.4 s). Candidate 5 shows a background
  rebuild removes it when the user takes 2 s to start the next hand, but
  an immediate request then competes with the rebuild. Next idea: let an
  incoming request cancel or take over the rebuild (it must not build the
  profile twice), then measure again under amendment 3's rule.
