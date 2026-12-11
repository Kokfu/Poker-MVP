# Coach speed plan (night 12, 2026-12-11)

Written and committed before any timing. Brief:
[prompts/overnight-codex-12.md](prompts/overnight-codex-12.md). Night 11's
plan ([coach-speed-plan-2026-12-10.md](coach-speed-plan-2026-12-10.md))
and night 10's amendment 3
([coach-speed-plan-2026-12-08.md](coach-speed-plan-2026-12-08.md)) stay in
force where this plan does not change them.

Tonight closes out the Coach speed work with three items: re-time E1+E2
once on a quiet host as one candidate; C2, a stale rebuild that stops
inside its preflop solve; and a feasibility report on a compiled kernel.
After tonight, speed work stops unless item 5 finds a clear, exact path.

## What must not change

- **The full answer must not change.** With default settings, all 192
  reference spots must match their checked-in fingerprints byte for byte
  (`python -m coach.reference_spots`, run from `backend`).
  - The simulation bots share the solver, so their tests must pass
    unchanged too.
  - Anything that moves a fingerprint may exist only behind an opt-in flag
    that is off by default, and only as research. `--record` is forbidden.

## Timing protocol (night 11's, unchanged)

- cold measures use `time_coach_paired.py compare` (paired arms
  interleaved in 12-spot chunks, a fresh high-priority process per arm and
  chunk, seeded random arm order, two passes, no repo writes during
  timing);
- the first decision after a new card uses `time_coach_street_change.py`;
- rebuild-after-log uses `time_coach_refresh.py` with amendment 3's rule.

Arms are backend source trees: `git archive` snapshots under
`%TEMP%/poker-speed-1211/src/`. Same virtual environment (the main
folder's `backend/.venv`, nothing installed into it), one BLAS thread,
`COACH_DB_PATH` on a scratch copy in `%TEMP%/poker-speed-1211/`. Job files
go under `%TEMP%/poker-speed-1211/`; only small summaries (under 200 KB)
are copied into `autopilot/overnight/jobs/`.

## When to time (quiet-host rule)

- Start no timing pass before 22:00 MYT.
- From 22:00, a pass starts only after two checks 5 minutes apart show
  under 30% processor time (`cpu_time`) and at least 1 GB free. Log both
  checks.
- If no quiet window comes by 03:30, run anyway, log the load, and mark
  those numbers as noisy. Leave room after 03:30 for the remaining jobs and
  the 06:30 checks.

`cpu_time` is the 5-second average of `\Processor(_Total)\% Processor Time`
(night 11's `load.ps1`, copied to `%TEMP%/poker-speed-1211/bin/`). The
check script is `%TEMP%/poker-speed-1211/bin/quiet.sh` (not before 22:00,
deadline 03:30 Dec 12).

## Keep rule for a code change (unchanged)

Keep it only if all of the following hold:

- all 192 fingerprints match;
- the pooled median paired speed-up is at least 5% on at least one
  postflop street;
- no street is more than 2% slower;
- both passes are faster on the qualifying street.

The item-specific rules below decide items 2 and 3.

## Item 2. E1+E2, re-timed once as one candidate

Restore night 11's E1 (a2ef970) and E2 (15240e2) on the branch (the
backend files of 3da9845's parent; `main`'s backend has not changed since
3da9845), and check 192/192.

- **Arms:** `main` against E1+E2. E1 alone is not an arm.
- **Main measure:** `time_coach_street_change.py`, 24 per street, two
  passes.
- **Guard:** `time_coach_paired.py compare`, cold.
- **Rule:** keep it on by default only if all of these hold:
  - the street-change measure gains at least 5% pooled median on turn or
    river, with both passes faster;
  - neither street-change street is more than 2% slower;
  - in the cold guard, no street is more than 2% slower;
  - all 192 match.
- This is its one re-test, allowed because night 11's timing ran on a busy
  host at the gate deadline. If it fails, it is dropped for good.

`main` here is b2180c9 (a `git archive` snapshot).

## Item 3. C2: a stale rebuild stops inside its preflop solve

Start from the draft in `poker-speed-1210/drafts/c2/` (read and copied,
never changed), check it against `main`, and finish it:

- With `POKER_COACH_REFRESH_AFTER_LOG=1`, a rebuild that is inside its
  locked preflop solve checks between iterations. It stops when a Coach
  request is in progress and no request is waiting on that solve's
  exact-cache future.
- A stopped solve must leave nothing half-done in any cache (memory, exact
  cache, disk), and a request that is waiting on the solve must get the
  full, unchanged answer.
- **Tests:**
  - the stop path, with no cache entry left behind;
  - the waiting path, with an answer byte-identical to a cold one;
  - a rebuild stopped part-way followed by a normal request, also
    byte-identical.
- **Measure:** once, with amendment 3's driver and rule (2.0 s gap as the
  main setting, no gap as the guard), setting off against setting on, on
  top of item 2's outcome.
- **Rule:** `POKER_COACH_REFRESH_AFTER_LOG` becomes on by default only if
  it passes amendment 3's rule. Otherwise the code stays behind the
  setting, off, and the numbers are reported.

Amendment 3's rule (night 10, unchanged): it becomes the default only if,
with the 2.0 s gap, the median paired speed-up of the next hand's first
requests is at least 5% with both passes faster, their p95 improves, the
log request's p95 is at most 5% slower, and with no gap the first
requests' p95 is at most 5% slower. Otherwise it stays off by default and
the numbers are reported.

The draft differs from this item in one point, and the brief decides: the
draft stopped a rebuild once a newer hand for the same opponent was
logged; tonight's check is "a Coach request is in progress" (the same
`refresh.foreground` count the rebuild already gives way to before its
preflop solve) and "no request waits on the solve's future". The draft
was also written on top of E1+E2 (its `solver/bot.py` carries E2's
helpers), so only its C2 lines are ported.

## Item 4. Before and after

If anything is now on by default, run the first-use 192-spot reference
run, with and without `--prefetch-ms 600`, and `time_coach_sequence.py
first-use` and `sequence`, back to back on a quiet host. Run them on
`main` (a `git archive` copy) and on the branch. If nothing went on by
default, this is "unchanged" (same answers by the same code path).

## Item 5. Compiled-kernel feasibility (a report; no product change)

The slow parts of a cold river request are the float32 BLAS products in
`_terminal_values` (about 41% of postflop solve time), lock fitting (about
31%), and the locked preflop re-solve (0.3-0.5 s, mostly fixed NumPy call
overhead).

- **Environment:** a throwaway venv under
  `%TEMP%/poker-speed-1211/venv-numba/` (Python matching the project's),
  `pip install numba` there from PyPI. Nothing else, and never the project
  venv. Removed at 06:30.
- **Prototype** in a research script
  (`autopilot/overnight/kernel_feasibility.py`; nothing under `backend/`
  imports it): compile the lock fit and the per-node regret and strategy
  update; if time allows, also the preflop re-solve's iteration loop. The
  BLAS products are left alone.
- **Exactness:** byte for byte against the NumPy code over at least 200
  random trees, the same kind of check as night 11's
  `test_solver_dcfr_batch.py`. Record exactly where it differs and why
  (NumPy's pairwise summation for 8 or more terms, FMA contraction and
  `fastmath` are the usual causes). A kernel that is not exact is a
  finding, not a failure.
- **Speed:** in-process medians on random 100bb trees per street, plus the
  preflop re-solve, with the JIT compile time on first use and with
  `cache=True`. Speed numbers are timing: taken after 22:00 under the
  quiet-host rule.
- **Cost:** wheel availability for the project's Python, install size, the
  first-start delay for the launcher, and the CI impact.
- **Findings** in `autopilot/overnight/kernel-feasibility-2026-12-11.md`,
  ending with a plain recommendation: adopt (as an optional dependency
  behind a setting, as a later night's item), or stop speed work. Adding a
  dependency is the owner's decision, so the recommendation does not
  change `requirements` or any product code.

## Item 6. Results

`autopilot/overnight/coach-speed-result-2026-12-11.md`: each item kept or
dropped with paired numbers; before and after per street against the
1.0 s target (or "unchanged"); the feasibility recommendation; what is
still slow. A short dated pointer in `coach-latency.md`; a README line if a
default changed.

## Order of the night

1. Daytime (before 22:00): this plan; E1+E2 restored and 192/192; C2 built,
   tested and 192/192 with defaults; numba venv, kernel prototype and its
   exactness checks; focused tests and full CI.
2. From 22:00, once the host is quiet: the item 2 job (street-change main
   measure, then the cold guard), decided mechanically by the rule above.
   If dropped, E1+E2 is reverted on the branch.
3. C2's refresh measure on a snapshot of the branch after item 2's
   decision (setting off against on).
4. Item 4 if anything went on by default.
5. Kernel speed medians (quiet host), the report, results, and the 06:30
   checks.
