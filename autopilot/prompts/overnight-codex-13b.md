You are chat **13b** of three overnight chats. You work unattended. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** `main` is at d8a16f1. Night 12 (`autopilot/overnight/coach-speed-result-2026-12-11.md`) left cold heads-up turn and river requests over the 1.0 s target: first-use p95 is 1.0-1.7 s on turn and 1.3-2.3 s on river.

Its report `autopilot/overnight/kernel-feasibility-2026-12-11.md` found a fused numba kernel that matched NumPy byte for byte on every check, including all 192 reference spots. It made the solve loop 27-77% faster, and end to end turn was 8-28% and river 18-38% faster.

**The owner has decided** to adopt it as an optional dependency behind a setting that is off by default. numba stays out of `requirements.txt`.

**Your goal:** build that into the product, safely, and measure it.

**Your branch, folder and prompt file:** `overnight/2026-12-12-kernel`, `%TEMP%\poker-1212-kernel\`, `overnight-codex-13b.md`.

**Read these too:**
- `autopilot/overnight/kernel_feasibility.py` and `kernel-feasibility-2026-12-11.md`;
- `backend/solver/cfr.py` and `backend/solver/bot.py`;
- `backend/coach/warmup.py` and `backend/main.py` (startup and `/api/coach/storage`);
- `scripts/start-coach.ps1` and `.github/workflows/test.yml`;
- `autopilot/coach-speed-plan-2026-12-11.md` (the timing protocol), and the drivers `autopilot/overnight/time_coach_paired.py` and `time_coach_street_change.py`.

**Files you own:**
- new: `backend/solver/kernel_numba.py`, `backend/requirements-kernel.txt`, `backend/test_solver_kernel_numba.py`, `.github/workflows/kernel.yml`, and your results and job files;
- edits: `backend/solver/cfr.py`, `backend/coach/warmup.py`, the startup and `/api/coach/storage` code in `backend/main.py` (and nothing else in that file), and `scripts/start-coach.ps1`;
- in `README.md`, a new section "## Faster solver (optional)" placed directly before "## Requirements";
- a new dated section at the end of `autopilot/overnight/coach-latency.md`.
## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 13.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30 Dec 13, you are not finished. When the backlog is done early, deepen it: more tests, more edge cases, more evidence, clearer docs.
- **Keep-awake:** if you have a keep-awake tool, turn it on first.
- **Long runs:** run anything longer than about 5 minutes as a background job. Each job writes its own start, progress and exit lines under your own temp folder (below).
- **Waiting:** never wait idle for a scheduled step. Foreground sleep is not available. Wait with a background watcher that checks at most every 10 minutes and wakes you when the job exits, when an error appears, or at 06:30. A watcher that expires must be re-armed.
- **Keep it short:** keep messages and log reads short, and read only log tails. Commit after every item.
- **If you are stopped and the owner types "continue",** read the Handoff block first. Then check `Get-Date` and which background jobs are still running. Never start a second copy of a job.

## Three chats run in parallel tonight
The owner runs three chats at the same time, on one PC (12 logical processors, 15.5 GB of memory):

| Chat | Work | Branch | Folder under `%TEMP%` | Ports |
| --- | --- | --- | --- | --- |
| 13a | Multiway advice accuracy | `overnight/2026-12-12-multiway` | `poker-1212-multiway` | 8021-8029 |
| 13b | Faster solver (numba) | `overnight/2026-12-12-kernel` | `poker-1212-kernel` | 8031-8039 |
| 13c | 3-6 seat table engine | `overnight/2026-12-12-engine` | `poker-1212-engine` | 8041-8049, 5191-5199 |

- **Files:** edit only the files your prompt gives you. The other chats own the rest, and the owner's reviewer merges all three branches. If you need a change in a file you don't own, log it under "Decisions for the owner" instead.
- **Shared folder:** `%TEMP%\poker-1212-shared\`. Create it if it is missing.
  - Keep `status-<your chat>.txt` there as one line: the time, what is running, and "heavy" or "light". Update it whenever a heavy job starts or ends.
  - Read the other chats' status files before you start a heavy job.
- **Heavy jobs:** the full CI set, a 192-spot run, calibration or simulation runs, or anything using more than 2 cores for over 5 minutes.
  - Run each one at below-normal priority, at most 2 of your own at once.
  - Never start one with under 2 GB of memory free.
- **Timing:** latency timing needs a quiet PC, so it is shared out by the clock.
  - **13b times from 22:00 to 01:00.** 13a times from 01:00 to 02:30. After 02:30, either may finish leftover timing. 13c does no latency timing.
  - The chat that is timing creates `timing.lock` in the shared folder (chat name and start time) before its quiet checks, and deletes it when done. A lock older than 3 hours is stale.
  - **From 21:45 to 02:30, and whenever `timing.lock` exists, no chat starts a new heavy job.** Light work goes on: editing, reading, and focused tests that take under 2 minutes. Plan heavy jobs to finish before 21:45 or start after 02:30.
- **Quiet-host check** (for the timing chats): a pass starts only after two checks 5 minutes apart show under 30% processor time (`cpu_time`) and at least 1 GB free. Log both checks. If no quiet window comes within your slot, run at the end of it anyway, log the load, and mark those numbers as noisy.
- **Git:** `git worktree add` from three chats can collide on `.git/index.lock`. If it does, wait 30 seconds and try again; never delete a lock file.

## The daytime and the main folder
You start in the early hours of December 12 and run through the day; the owner uses the PC in the daytime.
- **Other processes:** a Coach server for a phone test runs from the main folder `C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp` (on `main`). Night 12's session may still run its 06:30 checks in `%TEMP%\poker-speed-1211\`.
- **Work in your own worktree.** Never write to, check out, or switch branches in the main folder.
- **Python:** use the main folder's interpreter, `C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp/backend/.venv/Scripts/python.exe`. Run it from your worktree's `backend` folder, so your code is the code imported. Never install anything into that venv.
- **Ports:** use only your own ports from the table. Never use 8000, 5173, 8011, 8012 or 5176.
- **Processes:** never stop a process you did not start.

## Setup
1. **Read these first:** AGENTS.md, `.claude/skills/poker-regression/SKILL.md`, and the files your prompt lists.
2. **Create the worktree and branch.** In the main folder, `git status` must show `main` at d8a16f1 or later, apart from untracked prompt files. Then run, from the main folder:
   `git worktree add -b <your branch> C:/Users/kokfu/AppData/Local/Temp/<your folder>/worktree main`
   - This is the only command you run in the main folder.
   - I authorize commits on your branch only. Never push, merge, tag, delete branches or touch `main`.
   - For a "before" copy, use `git archive` into your temp folder.
   - First commit: copy your prompt file into the worktree at the same path, `autopilot/prompts/<your prompt file>`, and commit it.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-12-<your chat>.md` in the worktree:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (worktree, branch, running job and PID, log path, current item, last commit);
   - one entry per item.

## Shared rules
- **Heads-up advice must not change.** With default settings, all 192 reference spots must match their checked-in fingerprints byte for byte (`python -m coach.reference_spots`, run from `backend`).
  - The simulation bots share the solver, so their tests must pass unchanged too.
  - `--record` is forbidden.
- **Data:** set `COACH_DB_PATH` to a scratch copy in your temp folder. Never touch `backend/data/coach.sqlite` (in either folder) or `%LOCALAPPDATA%\PokerCoach`.
- **Job files** go under your temp folder. Copy only small summaries (under 200 KB) into `autopilot/overnight/jobs/`, with file names that start with `dec12-<your chat>-`.
- **Leave alone** `%TEMP%\poker-gate-1202\`, `poker-study-1204\`, `poker-gate-1205\`, `poker-study-1206\`, `poker-speed-1208\`, `poker-speed-1210\`, `poker-speed-1211\` and the other chats' folders.
- **Paths in files:** write Windows paths with forward slashes or raw strings. Before every commit, run `grep -P "[\x00-\x08]"` on the files you changed, and fix any hit.
- **CI:** the full CI set is `pytest -q -p no:cacheprovider -m "not machine_exact"`, run from your worktree's `backend` with the main folder's venv. It takes about 13 minutes, longer while the other chats run.
  - It must pass after your **last** backend code change. Run it again after any later code change.
  - It is a heavy job, so respect the 21:45-02:30 window.
- **Frontend:** if you change frontend files, you may run `npm.cmd ci` in your worktree's `frontend` folder, then `npx.cmd tsc -b`, `node --test test/*.test.mjs` and `npx.cmd vite build`. All must pass.
- **Failures:** if an item fails twice, log why and move on.
- **No strength claims** without a registered holdout gate.
- **Out of scope:** reading the screen of, or clicking in, third-party poker sites or clients; OCR; real money; poker-site integration.

## Checks at 06:30
- Run the 192 reference spots with defaults, the full CI set (if any backend code changed since the last full run) and, if you changed the frontend, the frontend checks.
- Rewrite Status as the morning summary:
  - what changed by default;
  - what was kept, dropped and still open;
  - decisions for the owner;
  - the exact commands to reproduce your main results;
  - the files you changed outside your own new files;
  - worktree and branch;
  - stop time.
- Commit, and leave the worktree clean with no background jobs running.
- Set your status file to "done" and remove any lock you hold.
- Leave the worktree in place; the owner's reviewer merges from the branch.

## Your rules
- **Kernel venv:** create a second venv at `%TEMP%\poker-1212-kernel\venv-kernel\`, with the same Python version as the project's.
  - Install `backend/requirements.txt` plus your new `backend/requirements-kernel.txt` into it from PyPI, and nothing else.
  - Every numba test, timing and reference run uses this venv, for both arms.
  - Set `NUMBA_CACHE_DIR` to a folder under your temp folder for every numba run.
- **The default path never imports numba.** With the setting unset, the code, the answers and the speed are exactly those of `main`.
- **No `fastmath`.** Exactness comes from copying NumPy's pairwise summation order, as night 12 found.
- **Timing:** night 12's protocol, unchanged (`time_coach_paired.py compare`, `time_coach_street_change.py`). Your timing slot is 22:00-01:00, with `timing.lock`. If you need more, take leftover time after 02:30.

## Backlog

**1. Plan.** Write and commit `autopilot/kernel-plan-2026-12-12.md` before any timing. It holds the checks and the timing below.

**K1. The kernel module.** Port night 12's fused kernel from `kernel_feasibility.py` into `backend/solver/kernel_numba.py`.
- **Dependency:** add `backend/requirements-kernel.txt`, with numba pinned to the version night 12 validated.
- **Setting:** `POKER_COACH_SOLVER_KERNEL=numba` turns it on. The default (`numpy`, or unset) never imports numba.
- **Self-check:** at load, run a handful of fixed trees (random, preflop and one large) through the kernel and through `RangeSolver`. They must match byte for byte.
- **Fallback:** if numba does not import, or the self-check does not match, log one warning and use NumPy.
- **Status:** `/api/coach/storage` reports which kernel is in use (`numpy` or `numba`) and, if it fell back, why.
- **Compiling:** compile with `cache=True` during the Coach's startup warmup, so the first request does not pay for it.

**K2. Tests** (they skip cleanly when numba is missing, so CI stays green):
- the self-check passes;
- the fallback works when the self-check fails (force a mismatch in a test) and when numba is missing (simulate the import failure);
- the kernel matches NumPy on at least 300 random and preflop trees;
- the default path never imports numba (check `sys.modules` in a subprocess);
- the storage endpoint reports the kernel.

**K3. Checks in the kernel venv:**
- 192/192 reference spots with the setting on;
- the full CI set once with the setting on (a heavy job);
- night 12's 2,020-case exactness sweep, re-run against the product module.

**K4. Launcher and CI.**
- **Launcher:** add a `-FastSolver` switch to `scripts/start-coach.ps1` that sets `POKER_COACH_SOLVER_KERNEL=numba` for that run.
  - If numba is not installed in the venv, it prints one plain line with the install command and starts with NumPy.
  - Never install anything automatically.
  - Test it the way `backend/test_coach_launcher.py` tests the launcher. Add your own test file if that file's tests are not enough.
- **CI:** add `.github/workflows/kernel.yml`, a separate job on push that:
  - installs `requirements.txt` plus `requirements-kernel.txt`;
  - runs your kernel tests and the 192 reference spots with the setting on.

  Mark the reference step `continue-on-error: true` with a comment: GitHub's AVX-512 runners may round differently, and the self-check falls back safely. The job is informational until the owner decides. Don't edit `test.yml`.

**K5. Timing** (22:00-01:00, quiet host, kernel venv for both arms). Off against on:
- `time_coach_paired.py compare`, cold, two passes;
- `time_coach_street_change.py`, 24 per street, two passes;
- the first answer after the launcher starts, with an empty and with a warm numba cache;
- the startup warmup's total time, off against on.

The default stays off either way, because numba is an optional install. Report every street against the 1.0 s target.

**K6. What is still slow.** Using cProfile on 24 cold river and 24 cold turn spots with the kernel on, write where the remaining time goes: BLAS products, equity, profile building, the preflop re-solve, Python overhead. Rank the next three exact ideas by expected gain. Report only; no product change.

**7. Results.** Write `autopilot/overnight/kernel-result-2026-12-12.md` with:
- exactness;
- paired timings per street;
- the first-start delay and warmup cost;
- K6's ranking;
- the install steps for the owner.

Add the README section in plain words: the exact install command (`backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-kernel.txt`), how to start with `-FastSolver` or the setting, how to check it is on, and how to turn it off.

Add a short dated section at the end of `coach-latency.md`.

At 06:30, also remove the kernel venv.
