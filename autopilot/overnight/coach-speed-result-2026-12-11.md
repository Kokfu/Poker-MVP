# Coach speed result (night 12, 2026-12-11)

Branch `overnight/2026-12-11` from `main` b2180c9. Plan:
[coach-speed-plan-2026-12-11.md](../coach-speed-plan-2026-12-11.md)
(committed before any timing). Progress log:
[progress-2026-12-11.md](progress-2026-12-11.md). Job summaries:
`jobs/dec11-*`.

Every timed answer was identical in every arm. Every code state on the
branch matched all 192 reference spots with default settings: the E1+E2
snapshot, the C2 snapshots with the setting off and on, and the final
branch. No change moves an answer.

Timing started at 22:00 MYT. Every timing job started only after two
checks 5 minutes apart showed `cpu_time` under 30% and at least 1 GB free.
Each pass start was 4-27% (`quiet.log` and the job logs).

## Items

### Item 2: E1+E2 re-timed as one candidate: dropped for good

E1 (exact equity tally) and E2 (split turn board) were restored together
from 3da9845's parent as d8e7b83. They matched 192/192. They were measured
against `main` with the plan's driver and rule
(`time_coach_street_change.py compare`, 24 per street, two passes; cold
guard `time_coach_paired.py compare`).

| Street-change, paired median speed-up of E1+E2 | Pass 1 | Pass 2 | Pooled | Pooled median, `main` -> E1+E2 |
| --- | ---: | ---: | ---: | ---: |
| Turn | 14.87% | 15.48% | 14.87% | 556.6 -> 455.3 ms |
| River | -5.99% | -4.75% | -5.12% | 222.5 -> 237.5 ms |

Cold guard, pooled: preflop 5.62%, flop 4.16%, turn 4.25%, river 1.63%. No
street was more than 2% slower.

Turn qualifies, but river street-change is more than 2% slower in both
passes, so the keep rule says drop. E1+E2 was reverted on the branch
(aebe54b) and is dropped for good, as the brief says.

### Item 3: C2, a stale rebuild stops inside its preflop solve: kept, and on by default

A background rebuild after a logged hand that is already inside its locked
preflop solve now checks between CFR iterations. It stops while a Coach
request is in progress, unless a request is already waiting on that
solve's exact-cache future; then it finishes and the waiting request gets
the full answer. A stopped solve stores nothing (memory, exact cache or
disk). Commits 94873cb (code and four tests) and 77aaf3c (default on).

Measured once with amendment 3's driver (`time_coach_refresh.py compare
--gaps 2.0 0.0`), setting off against on, on `main` + C2. There were two
passes and 34 next-hand first requests per pass and gap:

| | Off | On | |
| --- | ---: | ---: | --- |
| 2.0 s gap, next hand's first requests, median | 591.0 ms | 10.8 ms | 98.21% / 98.23% faster (pass 1 / pass 2) |
| 2.0 s gap, same, p95 | 837.3 ms | 14.6 ms | improves |
| 2.0 s gap, log request p95 | 123.8 ms | 124.7 ms | +0.7% (limit 5%) |
| No gap, first requests, p95 | 844.7 ms | 870.8 ms | +3.1% (limit 5%) |
| No gap, first requests, median | 606.5 ms | 646.4 ms | 6.0% slower (not part of the rule) |

Amendment 3's rule passes in all four parts, so `POKER_COACH_REFRESH_AFTER_LOG`
is now on by default; `=0` turns it off. The version measured on December 10 failed the
no-gap guard. With C2 the rebuild steps aside inside the solve too, and
the no-gap p95 stays within 5%.

The trade-off stays when the next request comes at once: the no-gap median
is 6% slower and pass 2's p95 alone was 7.9% slower. The rule pools both
passes.

### Item 4: before and after

The before/after measures ran back to back on a quiet host:
`main` b2180c9 against the branch at 77aaf3c, the same code as the final
branch.

| p95 (median), ms | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| First-use 192, `main` | 843 (16) | 937 (400) | 1,724 (722) | 2,298 (968) |
| First-use 192, branch | 678 (18) | 788 (396) | 1,025 (614) | 1,283 (644) |
| With `--prefetch-ms 600`, `main` | 503 (16) | 116 (9) | 643 (32) | 934 (115) |
| With `--prefetch-ms 600`, branch | 472 (16) | 39 (10) | 406 (18) | 738 (54) |
| `time_coach_sequence.py first-use`, `main` | | 932 (494) | 1,242 (467) | 1,375 (895) |
| `time_coach_sequence.py first-use`, branch | | 923 (464) | 1,176 (443) | 1,293 (906) |
| `time_coach_sequence.py sequence`, `main` | | 510 (329) | 610 (308) | 493 (286) |
| `time_coach_sequence.py sequence`, branch | | 538 (327) | 555 (298) | 423 (276) |

**Read these as unchanged.** The only default that changed, the rebuild
after a logged hand, runs only when a hand is logged through
`/api/coach/hands`. None of these four measures logs a hand: they call
`/api/coach/advise` only. So both arms ran the same code on these
measures. The gaps are run-to-run drift: `main` ran first in every pair
(for example, first-use river p95 2,298 against 1,283 ms for identical
code). The paired effect of the change is item 3's table: the next hand's
first answer after a logged hand comes back in about 11 ms instead of
about 590 ms when there are 2 s or more between logging and the next
request.

The same measures were run again with the branch first (23:41-00:15, quiet
gate passed at 23:41 and 00:13). This time the two arms were close:

| p95 (median), ms, branch first | Preflop | Flop | Turn | River |
| --- | ---: | ---: | ---: | ---: |
| First-use 192, branch | 429 (16) | 546 (328) | 1,056 (574) | 1,335 (725) |
| First-use 192, `main` | 434 (17) | 537 (328) | 1,004 (536) | 1,307 (733) |
| With `--prefetch-ms 600`, branch | 416 (16) | 44 (10) | 364 (15) | 747 (70) |
| With `--prefetch-ms 600`, `main` | 344 (15) | 39 (10) | 367 (13) | 724 (65) |
| `time_coach_sequence.py first-use`, branch | | 981 (450) | 1,374 (484) | 1,387 (926) |
| `time_coach_sequence.py first-use`, `main` | | 1,277 (491) | 1,294 (475) | 1,334 (952) |
| `time_coach_sequence.py sequence`, branch | | 515 (339) | 608 (332) | 433 (281) |
| `time_coach_sequence.py sequence`, `main` | | 527 (350) | 715 (321) | 470 (279) |

In the first try of this order, the branch's `sequence` run exited with
an error after its requests had run. It could not delete its temporary
folder because Windows reported `synthetic.exact-solves.sqlite` still in
use (WinError 32), and no numbers were printed. Re-run once after a new
quiet check, both arms passed. The same run on `main` and on the branch
had passed at 23:20. See "Still open" below.

Against the 1.0 s target (first-use 192 p95, same code, all four runs):
preflop and flop are under 1.0 s; turn is at or above it (1.0-1.7 s);
river misses it (1.3-2.3 s). With a 600 ms speculative lead, every street is
under 1.0 s.

### Item 5: compiled-kernel feasibility: adopt later, behind a setting

Report: [kernel-feasibility-2026-12-11.md](kernel-feasibility-2026-12-11.md).
The research prototype is a numba kernel for the DCFR loop: lock fit,
regret and strategy update, and a fused per-traverser pass that also runs
the preflop re-solve. The float32 BLAS products stay in NumPy.

- **Exactness:** byte for byte against `RangeSolver` on every iteration
  for 248 random and preflop trees, 5 full preflop re-solves and 40 large
  trees. Also with the kernels loaded from cache, and on all 192 reference
  spots with the kernel patched in (eight runs), plus 2,020 more random
  and preflop trees. It is exact only because it
  copies NumPy's pairwise summation order; `fastmath` breaks it.
- **Speed in process (fused):** flop 26.9%, turn 41.7%, river 62.0% and
  preflop re-solve 76.7% faster (0.503 -> 0.079 s). In two indicative
  end-to-end sets (ABBA, then BAAB), turn medians were 8-28% faster and
  river 18-38% in every pair.
- **Cost:** wheels exist for cp311 Windows and Linux. Install adds 149 MB
  (about 45 MB download). The first solve after a start compiles for 3-4 s,
  or loads in about 0.3 s from `cache=True`. CI's AVX-512 runners are a
  risk to exactness.
- **Recommendation:** adopt as an optional dependency behind a setting,
  off by default, as a later night's item. It should load only if a
  start-up self-check matches `RangeSolver` byte for byte, and compile
  during the warmup. Adding the dependency is the owner's decision.
  `requirements.txt` and the product code are unchanged.

## What is still slow

- **Cold river requests:** first-use p95 1.3-2.3 s, and cold paired
  medians 1.4-1.5 s. CFR and lock fitting are most of it, then the locked
  preflop re-solve (0.3-0.5 s). Item 5's kernel targets exactly these.
- **Cold turn requests:** first-use p95 1.0-1.7 s.
- **First requests after a new card in a fresh process**
  (`time_coach_sequence.py first-use`): turn p95 1.18-1.37 s, river
  1.29-1.39 s.
- **A request right after logging a hand** (no gap) is about 6% slower at
  the median with the rebuild on: 606 -> 646 ms.
- **Flop:** the BLAS products dominate the flop solve. In process, the kernel
  helped flop least (27%), and end to end its gain varied from 0% to 27%.

## Still open

- `time_coach_sequence.py` failed once (WinError 32) while deleting its
  temporary folder: the scratch exact-cache SQLite file was still in use
  at exit. The likely cause is the driver itself. Disk-cache writes run on
  a background thread after each answer, and `reference_spots.py` and
  `time_coach_street_change.py` wait for them (`solve_disk.flush()`)
  before deleting their folders, but this driver did not. It now does,
  after the timed requests, so its numbers do not change. Checked with one
  `sequence` run: rc 0, 48 fingerprints matched, folder removed. It was
  not reproduced on purpose, so the cause is likely, not proven.
- The compiled kernel: adopting it is a decision for the owner and would
  be a later night's item (see the report's conditions).
