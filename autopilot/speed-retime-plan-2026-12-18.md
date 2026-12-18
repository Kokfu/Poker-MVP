# Speed re-measurement plan (December 18, 2026)

Written before any planned timing. Re-measure two optional features that are
already in `main` (94e96f3) and off by default: the numba solver and the
multiway range estimate. No product code and no default changes. No new hands
are dealt and no holdout seed is touched.

**Why.** On night 13 (December 12-13) the normal NumPy solver took about 4
times as long as on night 12 (December 11) on the same 96 spots, on every
street, although the quiet checks passed. Speeds measured that night cannot be
trusted as they are.

## Already seen before this plan

- A smoke test of the copied start-up script, one launch per mode. It only
  checked that the script works, and its times are not used. A first try
  without the one-thread setting gave an answer with a different fingerprint
  (95.6% check instead of 95.75%). With one math thread, as on nights 12 and
  13, it matched. Every job below uses one math thread.
- Windows logs for night 13, read only. See "If the PC is slow".

## Rules

**Quiet check.** Two checks in a row, five minutes apart, each with CPU below
30% and at least 1 GB (1,024 MB) free. This runs before every job, and again
before pass 2 of the two solver comparisons. Retry every five minutes, for up
to 2 hours before the first job and 1 hour before each later one. If it never
passes, run anyway and label that result **noisy**.

**Normal-speed check.** Time the default NumPy solver on night 12's own 24
cold river spots, using the paired driver's child mode, the project's Python
and the checked-out code. Night 12's median was 1,505 ms.

| Median | Label |
| --- | --- |
| at most 1,881 ms (1.25 x night 12) | normal speed |
| 1,882 to 3,010 ms (up to 2 x) | somewhat slow |
| above 3,010 ms | slow |

Faster than night 12 counts as normal. The first check also times the same
spots in the new numba environment (numba off) and with night 12's code
(b2180c9). Those two only show whether the environment or the code, not the
PC, causes a difference. The main check is repeated before and after the
multiway job.

**Normal speed within a job.** A solver pass counts as normal speed if its own
NumPy arm is at most 1.25 x night 12: cold river median at most 1,881 ms;
after a new card, turn at most 696 ms and river at most 278 ms. Multiway has
no night-12 timing, so it relies on the speed checks before and after it.

**If the PC is slow.** Look for the cause read-only: power plan and source,
clock speed, memory, other programs, Windows logs. Report it and continue with
a "slow" label. Change no Windows setting and close no program. During each
job Windows' own counter tool records clock speed, CPU use and free memory
every 30 seconds.

**No second tries.** Every completed pass is reported. An arm is never run
again because its number was disappointing. One extra pass of a whole job is
allowed only if the *default* arm of that job was outside normal speed. Both
results are then reported. A job that crashes may be restarted, and that is
reported too.

## Jobs, one at a time, in this order

| Job | Driver (unchanged) | Size |
| --- | --- | --- |
| 1. Speed check | `time_coach_paired.py child` | 24 river spots, 3 configurations |
| 2. Cold solver | `time_coach_paired.py compare` | 24 spots per street, 4 streets, 2 passes, 12 per chunk, seed 1208 |
| 3. Solver after a new card | `time_coach_street_change.py compare` | 24 hands per street (turn, river), 2 passes, 12 per chunk, seed 1210 |
| 4. Start-up | night 13's `launcher-bench.py` and `warmup-bench.py`, copied | 3 rounds x (NumPy, numba with empty cache, numba with warm cache), order varied |
| 5. Speed check | as 1 | main configuration only |
| 6. Multiway | `jobs/dec12-13a-timing.py` | arms A-D, typical and `--max-history`, 4 passes |
| 7. Speed check | as 5 | main configuration only |
| 8. Reference check | `python -m coach.reference_spots --progress`, numba off | 192 spots, once, in the numba environment |
| 9. Kernel use check | untimed | 24 of the cold spots, counting solver iterations |

**Solver arms.** Both use the same new Python environment (`requirements.txt`
plus `requirements-kernel.txt`) and two identical exports of 94e96f3. The only
difference is `POKER_COACH_SOLVER_KERNEL=numpy` or `=numba`. A copy of night
13's start-up hook sets this from the folder name and loads the kernel before
the timed requests, as the real server does at start-up.

**Was numba really on?** The hook stops the job if the arm did not get the
kernel it asked for, and writes the kernel status again when each process
ends. Job 9 counts how many solver iterations really used the compiled code.
All cold answers must match the checked-in fingerprints, and all answers after
a new card must match across arms.

**Multiway passes.** Arm order by pass: A B D C, B C A D, C D B A, D A C B, so
each arm runs once in each position. Four passes rather than the required two,
because one pass has only 32 requests per player count. Arms: A current
default, B `POKER_COACH_MULTIWAY_RANGES=1`, C `POKER_COACH_MULTIWAY_IMPLICIT=1`,
D both. All arms use this checkout and the project's Python. A small wrapper
keeps the raw times the driver normally throws away. It does nothing while
requests are being timed.

## Limits and verdicts

Percentiles use the drivers' own method (nearest rank). "Pooled" means over all
requests in all passes.

**Numba.** The target is a pooled p95 of at most 1,000 ms on every street, both
cold (4 streets) and after a new card (2 streets). Recommendation:

- *Turn on by default* if the target is met everywhere, numba was really on,
  every fingerprint matches, and the passes ran at normal speed.
- *Keep optional* if a target is missed but numba is at least 5% faster
  (pooled paired median) on flop, turn and river, faster in both passes, and
  no street is more than 2% slower. Say what to speed up first.
- *Leave it alone* otherwise.

**Multiway** (from `prereg-multiway-ranges.md`, M4), typical histories:

- pooled p95 at most 1,500 ms with 2 opponents and with 3 opponents, and
- pooled p95 with 5 opponents at most 1.10 x arm A's.

An arm must meet all three to pass. If the pooled value passes but any single
pass does not, call it a *borderline* pass. The 32-action results are
descriptive, as before. If more than one arm passes, the registered order
applies: D first, then B, then C.

The night-13 verdict was a registered fail and stays as written. This is a
separate re-measurement. If an arm passes now, recommend a decision to the
owner and leave the default alone.

**Labels carry over.** A result from noisy or slow passes is reported with that
label and cannot support "turn on by default".

## Files

Scratch work stays in this session's own temporary folder: environment,
databases, numba caches, logs. The result goes to
`autopilot/overnight/speed-retime-result-2026-12-18.md`, with summaries as
`autopilot/overnight/jobs/dec18-retime-*.json`. Nothing is committed.
