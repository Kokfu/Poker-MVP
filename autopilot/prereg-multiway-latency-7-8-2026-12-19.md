# Multiway range estimate: 7- and 8-opponent latency limit (December 19, 2026)

Written at **18:03 (+08:00) on December 19, 2026**, before any of the timing it
governs. It is not changed after timing starts.

The December 19 re-test
([limit](prereg-multiway-latency-2026-12-19.md),
[result](overnight/multiway-retest-result-2026-12-19.md)) timed 2 to 6
opponents. The Coach also offers 7 and 8 opponents, which have never been
timed. The owner has decided to turn arm D on by default. This file decides
whether D is also fast enough with 7 and 8 opponents. The December 19
registration and its verdicts stay as written.

## Arms

| Arm | Setting |
| --- | --- |
| A | today's default (`POKER_COACH_MULTIWAY_RANGES=0`, `POKER_COACH_MULTIWAY_IMPLICIT=0`) |
| D | both on (`=1`) |

B and C are not timed.

## The limit

The same as December 19. Percentiles use the driver's own method (nearest
rank). "Pooled" means all requests from all four passes together.

**Typical histories.** D passes for an opponent count if its pooled p95 is at
most **1,500 ms**. 7 and 8 opponents are judged **separately**: D can pass for
one and fail for the other.

- **Borderline pass:** the pooled value passes, but at least one single pass
  at that opponent count has a p95 over 1,500 ms. This is reported as a
  borderline pass and still counts as a pass.
- **Fail:** the pooled p95 is over 1,500 ms.

**If D fails for 7 or 8 opponents,** the Coach keeps today's default
behaviour (both settings off) for that count only.

**Long (32-action) histories.** Report only, with no limit, as before. The
result says how many long-history requests took over 1.5 s and over 2 s, and
how many were refused, per arm and opponent count.

**2 to 6 opponents** are timed again because the driver sends December 19's
sequence first. Those numbers are for information only. They do not replace
December 19's verdicts.

## Driver and requests

`autopilot/overnight/jobs/dec19-multiway-7-8-timing.py`, a copy of
`dec19-multiway-timing.py` with arms A and D only.

- December 19's request sequence is sent first and is unchanged (2, 3 and 5,
  then 4 and 6 opponents). An untimed check confirmed that the first 160
  typical and 80 long requests are identical to the December 19 driver's.
- After them come 32 typical and 16 long requests each for 7 and 8
  opponents, built from the same 3-opponent fixtures:
  - typical: on each street, seat *s* from 4 up copies the action of seat
    ((*s* - 4) mod 3) + 1. For 4, 5 and 6 opponents this is exactly
    December 19's rule. December 19's rule copies only the first *n* - 3
    actions and so leaves seats 7 and 8 without actions, so it is extended
    this way. Typical hands have 7 to 28 actions with 7 opponents and 8 to 32
    with 8;
  - long: the 32 actions are reassigned in turn to seats 1 to *n*, as before.
- Every opponent has at least one action and no request has more than 32.
- The driver checks every request: typical ones must be accepted, and in D
  each must return one range per opponent. The run stops on any failure.
  Long requests may be refused (422); refusals are recorded, as before.

**Already seen before timing.** The untimed check above also sent each 7- and
8-opponent request once in arm D, without timing. All 64 typical requests
were accepted with one range per opponent. Of the 32 long ones, 7 were refused
with "the supplied opponent ranges overlap too heavily to estimate equity"
(2 with 7 opponents, 5 with 8). No times were printed or kept.

## Method (December 19's, unchanged)

- Code: a `git archive` export of `2ddd4fe` (main) in a new scratch folder,
  run with the project's Python (`backend/.venv`), one math thread, engine
  warmup off, `COACH_DB_PATH`, `TEMP` and `TMP` in the scratch folder.
- **Quiet check** before every job: two checks in a row, five minutes apart,
  each with CPU below 30% and at least 1,024 MB free. Retry every five minutes
  for up to 2 hours. If it never passes, run anyway and label the result
  **noisy**.
- **Normal-speed check** before and after the multiway job: the default NumPy
  solver on night 12's 24 cold river spots (`time_coach_paired.py child`, from
  the export). Median at most 1,881 ms is normal speed; 1,882 to 3,010 ms is
  somewhat slow; above 3,010 ms is slow. A labelled result is reported as it
  is and is weaker evidence.
- **Jobs, one at a time:** speed check, multiway, speed check. Nothing else
  heavy runs at the same time (no tests, builds or other timings).
- **Passes:** four, each arm once per pass, typical and long histories each in
  their own process (16 processes). Arm order: pass 1 A D, pass 2 D A, pass 3
  A D, pass 4 D A.
- **No second tries.** Every completed pass is reported. A crashed job may be
  restarted, and that is reported.

## Frozen files

| File | SHA-256 |
| --- | --- |
| `autopilot/overnight/jobs/dec19-multiway-7-8-timing.py` (as on disk, LF) | `f17abad60c3ec53bc9c60afcae474a97f4043e671a456e0829b80965240356ad` |
| `autopilot/overnight/jobs/dec19-multiway-timing.py` (December 19, unchanged) | `fe718cf9b7f7ec64e1366773e4d10a89c3fa06a79692eb97532a96017031db0e` |
| `autopilot/overnight/time_coach_multiway.py` (fixtures, unchanged) | `77437adc95dc2a9ddba158631c4f4e187cd6aed018be9bb228b4ee505033a120` |

The scratch runner checks the driver's hash before it starts. Scratch helpers
are copied from the December 19 re-test: `hostprobe.py` and
`multiway_rows.py` unchanged; `runner.py` changed only for arms A and D, the
new driver and the hash check; `speed_check.py` changed only in its
docstring.

## Results

Compact summaries go to `autopilot/overnight/jobs/dec19-multiway-7-8-*.json`.
Raw per-request times, logs and counters stay in the scratch folder.

## What a pass does and does not mean

A pass means D is fast enough at that opponent count under this limit. The
accuracy gain behind D (night 13: about 24% lower mean fold-or-continue
regret) was measured against simulated opponents only.
