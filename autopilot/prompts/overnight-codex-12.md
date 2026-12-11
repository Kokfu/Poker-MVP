You are working unattended. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** Night 11 (`autopilot/overnight/coach-speed-result-2026-12-10.md`, merged into `main` as b2180c9) kept nothing on by default:
- A and D (depth-batched DCFR and a grouped lock pass) gained under 5%. With about 20 decision nodes, per-node Python overhead is small next to the arithmetic.
- C (rebuild after a logged hand, with take-over) passed the 2.0 s gap (608 to 10 ms median) but failed the no-gap guard: p95 1,266 ms against a 756 ms limit. A rebuild that is already inside its locked preflop solve never stops, so the request computes alongside it.
- E1 (exact higher-rank equity tally) plus E2 (a lone turn board split over the two equity helpers) gave +14.7% on the first decision after a turn card against `main`, with both passes faster. It was timed on a busy host at the gate deadline, so it is the best open lead.

**Tonight's goal** is to close out the Coach speed work with three items:
1. re-time E1+E2 once on a quiet host, as one candidate;
2. C2, a stale rebuild that stops inside its preflop solve;
3. a feasibility report on a compiled kernel.

Every full answer must stay byte-identical. After tonight, speed work stops unless item 5 finds a clear, exact path.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 12.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30 Dec 12, you are not finished.
- **Keep-awake:** if you have a keep-awake tool, turn it on first.
- **Long runs:** run anything longer than about 5 minutes as a background job. That covers timing passes, the 192-spot reference check and the CI set. Each job writes its own start, progress and exit lines under `%TEMP%\poker-speed-1211\`.
- **Waiting:** never wait idle for a scheduled step. Foreground sleep is not available. Wait with a background watcher that checks at most every 10 minutes and wakes you when the job exits, when an error appears, or at 06:30. A watcher that expires must be re-armed.
- **Keep it short:** keep messages and log reads short, and read only log tails. Commit after every item.
- **If you are stopped and the owner types "continue",** read the Handoff block first. Then check `Get-Date` and which background jobs are still running. Never start a second copy of a job.

## The daytime and the main folder
You start in the afternoon of December 11. The owner is using the PC, and a Coach server for a phone test runs from the main folder `C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp` (on `main`).
- **Work in your own worktree.** Never write to, check out, or switch branches in the main folder.
- **Python:** use the main folder's interpreter, `C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp/backend/.venv/Scripts/python.exe`. Run it from your worktree's `backend` folder, so your code is the code imported. Never install anything into that venv.
- **Ports:** don't use 8000, 5173, 8011, 8012 or 5176.
- **Processes:** never stop a process you did not start.
- **Before 22:00 MYT:** write code, write tests, and run exactness checks and the 192 reference spots. No timing.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/poker-regression/SKILL.md`;
   - `autopilot/coach-speed-plan-2026-12-10.md` and its amendments D and E;
   - `autopilot/overnight/coach-speed-result-2026-12-10.md` and `progress-2026-12-10.md`;
   - `backend/solver/cfr.py`, `backend/solver/bot.py`, `backend/coach/advisor.py`, `service.py`, `equity_pool.py`, `refresh.py`, `solve_disk.py` and `speculation.py`;
   - the drivers `autopilot/overnight/time_coach_paired.py`, `time_coach_refresh.py` and `time_coach_street_change.py`.
2. **Create the worktree and branch.** In the main folder, `git status` must be clean on `main` (b2180c9 or later), apart from untracked prompt files. Then run, from the main folder:
   `git worktree add -b overnight/2026-12-11 C:/Users/kokfu/AppData/Local/Temp/poker-speed-1211/worktree main`
   - This is the only command you run in the main folder.
   - I authorize commits on `overnight/2026-12-11` only. Never push, merge, tag, delete branches or touch `main`.
   - For a "before" copy, use `git archive` into `%TEMP%\poker-speed-1211\`.
   - First commit: copy this prompt file into the worktree at `autopilot/prompts/overnight-codex-12.md` and commit it.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-11.md` in the worktree:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (worktree, branch, running job and PID, log path, current item, last commit);
   - one entry per item.

## Rules
- **The full answer must not change.** With default settings, all 192 reference spots must match their checked-in fingerprints byte for byte (`python -m coach.reference_spots`, run from `backend`).
  - The simulation bots share the solver, so their tests must pass unchanged too.
  - Anything that moves a fingerprint may exist only behind an opt-in flag that is off by default, and only as research. `--record` is forbidden.
- **Timing protocol:** night 11's, unchanged:
  - cold measures use `time_coach_paired.py compare` (paired arms interleaved in 12-spot chunks, a fresh high-priority process per arm and chunk, seeded random arm order, two passes, no repo writes during timing);
  - the first decision after a new card uses `time_coach_street_change.py`;
  - rebuild-after-log uses `time_coach_refresh.py` with amendment 3's rule.
- **When to time:**
  - Start no timing pass before 22:00 MYT.
  - From 22:00, a pass starts only after two checks 5 minutes apart show under 30% processor time (`cpu_time`) and at least 1 GB free. Log both checks.
  - If no quiet window comes by 03:30, run anyway, log the load, and mark those numbers as noisy. Leave room after 03:30 for the remaining jobs and the 06:30 checks.
- **Keep rule for a code change** (unchanged): keep it only if all of the following hold:
  - all 192 fingerprints match;
  - the pooled median paired speed-up is at least 5% on at least one postflop street;
  - no street is more than 2% slower;
  - both passes are faster on the qualifying street.

  Item-specific rules are below. They are fixed now and must be copied into the plan before any timing.
- **Data:** set `COACH_DB_PATH` to a scratch copy in `%TEMP%\poker-speed-1211\`. Never touch `backend/data/coach.sqlite` (in either folder) or `%LOCALAPPDATA%\PokerCoach`. A scratch database keeps its solve-disk cache next to it.
- **Job files** go under `%TEMP%\poker-speed-1211\`. Copy only small summaries (under 200 KB) into `autopilot/overnight/jobs/`.
- **Leave alone** `%TEMP%\poker-gate-1202\`, `poker-study-1204\`, `poker-gate-1205\`, `poker-study-1206\`, `poker-speed-1208\` and `poker-speed-1210\`. You may read and copy the C2 draft in `poker-speed-1210/drafts/c2/`, but never change it.
- **Paths in files:** write Windows paths with forward slashes or raw strings. Before every commit, run `grep -P "[\x00-\x08]"` on the files you changed, and fix any hit.
- **CI:** the full CI set is `pytest -q -p no:cacheprovider -m "not machine_exact"`, run from the worktree's `backend`, about 13 minutes. It must pass after your **last** backend code change. Run it again after any later code change.
- **No frontend changes** are expected.
- **Failures:** if an item fails twice, log why and move on.
- **No strength claims.** Speed work with matching fingerprints can't change strength.
- **Out of scope:** reading the screen of, or clicking in, third-party poker sites or clients; OCR; real money; poker-site integration.

## Backlog

**1. Plan.** Write and commit `autopilot/coach-speed-plan-2026-12-11.md` before any timing. It holds the protocol, the quiet-host rule and each item's rule below, word for word.

**2. E1+E2, re-timed once as one candidate.** Restore night 11's E1 (a2ef970) and E2 (15240e2) on the branch, for example by reverting 3da9845, and check 192/192.
- **Arms:** `main` against E1+E2. E1 alone is not an arm.
- **Main measure:** `time_coach_street_change.py`, 24 per street, two passes.
- **Guard:** `time_coach_paired.py compare`, cold.
- **Rule:** keep it on by default only if all of these hold:
  - the street-change measure gains at least 5% pooled median on turn or river, with both passes faster;
  - neither street-change street is more than 2% slower;
  - in the cold guard, no street is more than 2% slower;
  - all 192 match.
- This is its one re-test, allowed because night 11's timing ran on a busy host at the gate deadline. If it fails, it is dropped for good.

**3. C2: a stale rebuild stops inside its preflop solve.** Start from the draft in `poker-speed-1210/drafts/c2/`, check it against `main`, and finish it:
- With `POKER_COACH_REFRESH_AFTER_LOG=1`, a rebuild that is inside its locked preflop solve checks between iterations. It stops when a Coach request is in progress and no request is waiting on that solve's exact-cache future.
- A stopped solve must leave nothing half-done in any cache (memory, exact cache, disk), and a request that is waiting on the solve must get the full, unchanged answer.
- **Tests:**
  - the stop path, with no cache entry left behind;
  - the waiting path, with an answer byte-identical to a cold one;
  - a rebuild stopped part-way followed by a normal request, also byte-identical.
- **Measure:** once, with amendment 3's driver and rule (2.0 s gap as the main setting, no gap as the guard), setting off against setting on, on top of item 2's outcome.
- **Rule:** `POKER_COACH_REFRESH_AFTER_LOG` becomes on by default only if it passes amendment 3's rule. Otherwise the code stays behind the setting, off, and the numbers are reported.

**4. Before and after.** If anything is now on by default, run the first-use 192-spot reference run, with and without `--prefetch-ms 600`, and `time_coach_sequence.py first-use` and `sequence`, back to back on a quiet host. Run them on `main` (a `git archive` copy) and on the branch.

**5. Compiled-kernel feasibility (a report; no product change).** The slow parts of a cold river request are the float32 BLAS products in `_terminal_values` (about 41% of postflop solve time), lock fitting (about 31%), and the locked preflop re-solve. The re-solve takes 0.3–0.5 s, mostly fixed NumPy call overhead.
- **Environment:** you may create a throwaway venv under `%TEMP%\poker-speed-1211\venv-numba\` (Python matching the project's) and `pip install numba` there from PyPI. Nothing else, and never the project venv.
- **Prototype** in a research script (`autopilot/overnight/kernel_feasibility.py`; nothing under `backend/` imports it):
  - Compile the lock fit and the per-node regret and strategy update. If time allows, also the preflop re-solve's iteration loop.
  - Leave the BLAS products alone.
- **Exactness:** check byte for byte against the NumPy code over at least 200 random trees, the same kind of check as night 11's `test_solver_dcfr_batch.py`. Record exactly where it differs and why. NumPy's pairwise summation for 8 or more terms, FMA contraction and `fastmath` are the usual causes. A kernel that is not exact is a finding, not a failure.
- **Speed:** in-process medians on random 100bb trees per street, plus the preflop re-solve. Include the JIT compile time on first use and with `cache=True`.
- **Cost:** wheel availability for the project's Python, install size, the first-start delay for the launcher, and the CI impact.
- **Write the findings** in `autopilot/overnight/kernel-feasibility-2026-12-11.md`, ending with a plain recommendation:
  - adopt (as an optional dependency behind a setting, as a later night's item);
  - or stop speed work.

  Adding a dependency is the owner's decision, so the recommendation does not change `requirements` or any product code.

**6. Results.** Write `autopilot/overnight/coach-speed-result-2026-12-11.md` with:
- each item kept or dropped, with paired numbers;
- before and after per street against the 1.0 s target (item 4, or "unchanged" if nothing went on by default);
- the feasibility recommendation;
- what is still slow.

Add a short dated pointer section to `coach-latency.md`. If a default changed, add a plain-words line to the README.

## Checks at 06:30
- Run the 192 reference spots with defaults, the full CI set (if any backend code changed since the last full run) and `npm.cmd audit` (from the worktree's `frontend`, only if `node_modules` is present there; otherwise log that it was skipped).
- Rewrite Status as the morning summary:
  - what got faster, per street;
  - what was kept, dropped and still open;
  - decisions for the owner;
  - the exact commands to reproduce the before and after timings;
  - worktree and branch;
  - stop time.
- Commit, and leave the worktree clean with no background jobs running.
- Remove the throwaway numba venv.
- Leave the worktree in place; the owner's reviewer merges from the branch.
