# Multiway range estimate: speed re-test plan (December 19, 2026)

Written before any timing. It re-times the optional multiway range estimate
against the owner's new limit, recorded first in
[prereg-multiway-latency-2026-12-19.md](prereg-multiway-latency-2026-12-19.md).
This is a measurement only: no product code and no default changes. `main` and
this checkout are at e8d29ce. No new hands are dealt and no holdout seed
(13,000,000 onward) is touched. All requests are the repository's synthetic
fixtures.

## Arms

All arms use this checkout's code and the project's Python
(`backend/.venv`), one math thread, and engine warmup off.

| Arm | Setting |
| --- | --- |
| A | default (nothing set) |
| B | `POKER_COACH_MULTIWAY_RANGES=1` (uses the entered opponent actions) |
| C | `POKER_COACH_MULTIWAY_IMPLICIT=1` (assumes a likely range) |
| D | both |

## Driver

`autopilot/overnight/jobs/dec19-multiway-timing.py`, a copy of night 13's
`dec12-13a-timing.py`.

- The original request sequence is sent first and is **unchanged**: 2, 3 and
  5 opponents, exactly as on December 18 (96 typical requests and 48 long
  ones per process). An untimed check confirmed that the first 96 typical and
  48 long requests are identical to the old driver's.
- After them come 4- and 6-opponent cohorts, built from the same 3-opponent
  payloads in the same way as the 5-opponent ones:
  - typical histories: on each street, the first 1 (for 4) or 3 (for 6)
    actions are copied to seats 4 to n;
  - long histories: the 32 actions are reassigned in turn to seats 1 to n.
- Per process: 160 typical requests (32 per opponent count) or 80 long ones
  (16 per opponent count). Every opponent has at least one action, and no
  request has more than 32 actions (6 opponents: 6 to 24 on typical hands).
- The API accepts 1 to 8 opponents (`MAX_OPPONENTS = 8` in `poker_analyzer`,
  and the request model allows 1 to 8), so 4 and 6 are within range.
- The driver checks every request: it must be accepted, and in arms B and D
  (and C after the flop) it must return one range per opponent. The run stops
  on any failure.
- A small wrapper (copied from December 18) keeps the raw per-request times
  the driver normally throws away. It does nothing while requests are timed.

## Already seen before timing

- **Smoke run, untimed (01:48-01:51).** One process each of arm D typical,
  arm D long and arm C typical, through the wrapper, with this driver. All
  160 typical and 80 long requests were accepted, every check passed (one
  range per opponent in D, and in C after the flop), and imports came from
  this worktree (`backend/coach/multiway.py`). The times printed and are
  **not used**: the PC had not passed a quiet check and these processes are
  not part of the plan. They were all under 1.5 s on typical hands.
- No other change to the driver was made after the smoke run.

## Frozen files

The driver is frozen from here on. SHA-256:

| File | SHA-256 |
| --- | --- |
| `autopilot/overnight/jobs/dec19-multiway-timing.py` (as on disk, CRLF) | `fe718cf9b7f7ec64e1366773e4d10a89c3fa06a79692eb97532a96017031db0e` |
| `autopilot/overnight/time_coach_multiway.py` (fixtures, unchanged) | `77437adc95dc2a9ddba158631c4f4e187cd6aed018be9bb228b4ee505033a120` |
| `autopilot/overnight/jobs/dec12-13a-timing.py` (night 13's driver, unchanged) | `aa26001a3b9a7bf2b95a4e1e90f06ceb6c03ffd7bc835a707ed9fe7b8c40a52a` |

Scratch helpers, copied from December 18's folder and trimmed to the speed
and multiway jobs (the originals are untouched):

| File | Change from December 18 | SHA-256 |
| --- | --- | --- |
| `runner.py` | only speed and multiway jobs; dec19 driver; every quiet gate up to 2 hours | `93dff2fa3f8447cd20364ea0a8e92dc5d76296d4a05fde05d9f404f3304480d8` |
| `hostprobe.py` | none | `42ddcf6574d553b2d766c7abe7bbe0ae3c93da5fdeed005547af4cd648610b9b` |
| `speed_check.py` | main configuration only, export of e8d29ce | `84739c9305da8112e7892ffa440b71fc7f8c4c371d0578ffb52d6d732da68a82` |
| `multiway_rows.py` | none | `2cab3a334b8f4fe099fb93566d6f4e0c9325c5dd3446df7f2f5eb5950de071cc` |

## Rules (December 18's, unchanged)

**Quiet check.** Before every job: two checks in a row, five minutes apart,
each with CPU below 30% and at least 1 GB (1,024 MB) free. Retry every five
minutes for up to 2 hours. If it never passes, run anyway and label the
result **noisy**.

**Normal-speed check.** Before and after the multiway job, time the default
NumPy solver on night 12's 24 cold river spots (`time_coach_paired.py child`,
a `git archive` export of e8d29ce, the project's Python). Night 12's median
was 1,505 ms.

| Median | Label |
| --- | --- |
| at most 1,881 ms (1.25 x night 12) | normal speed |
| 1,882 to 3,010 ms | somewhat slow |
| above 3,010 ms | slow |

**Jobs, one at a time:** speed check, multiway, speed check. Nothing else
heavy runs at the same time (no tests, builds or other timings). Windows'
counter tool records clock speed, CPU use and free memory every 30 seconds.

**Multiway passes.** Four passes, each arm once per pass, typical and long
histories each in their own process. Arm order rotates: pass 1 A B D C,
pass 2 B C A D, pass 3 C D B A, pass 4 D A C B.

**No second tries.** Every completed pass is reported. No arm is run again
because of its number. A crashed job may be restarted, and that is reported.

## Limits and verdict

As registered in the limit file: an arm passes if its pooled typical p95 is
at most 1,500 ms with each of 2, 3, 4, 5 and 6 opponents. A pooled pass with
any single pass over 1,500 ms is a **borderline pass**. Long histories are
reported only, with counts of requests over 1.5 s and over 2 s. If more than
one arm passes, the order is D, then B, then C. Nothing is turned on.

## Files

Scratch work (databases, temp files, logs, raw rows) stays in this session's
own temporary folder; `COACH_DB_PATH`, `TEMP` and `TMP` point there. The
result goes to `autopilot/overnight/multiway-retest-result-2026-12-19.md`,
with compact summaries as `autopilot/overnight/jobs/dec19-multiway-*.json`.
Nothing is committed.
