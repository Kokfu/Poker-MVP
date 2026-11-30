You are working overnight, unattended, in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

Night 4 found that carrying opponent profiles across sessions made the agent play worse: −126 bb/100 against expert over 48 matched sessions, and −79 against range expert over 35. The Coach builds its opponent profiles with the same code and keeps every hand forever. So tonight has three goals:
- **A.** Find out *why* carryover hurts (stale reads or over-exploitation), and test fixes behind flags that are off by default.
- **B.** Show the owner in the Coach when an opponent's recent play differs from their all-time profile. Display only: advice must not change.
- **C.** Make cold postflop advice faster without changing it.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 1.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Never wait idle for a scheduled step.** Everything starts as soon as the item before it is done. Sleep only while a background job runs and no item can be worked on, in steps of at most 10 minutes.
- **Usage limits stopped all three previous runs early.** So:
  - keep messages and log reads short; read only log tails;
  - take no screenshots unless a UI changed;
  - commit verified work after every item, so a stop still leaves it usable;
  - run the checkpoint checks at about 02:00 (see Checks), not later.
- **If you are stopped and the owner types "continue",** read the Handoff block first, check `Get-Date`, and carry on from there. If it is past 07:00, skip remaining experiments: run the final checks and write the morning summary.
- **If the backlog runs out,** add three items based on tonight's findings and do them.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - the checklists `.claude/skills/{poker-regression,strength-gate}/SKILL.md`;
   - `autopilot/overnight/learning-verdict-2026-11-28.md` (all of it);
   - `autopilot/overnight/recency-strength-gate-draft-2026-11-28.md`;
   - `autopilot/overnight/postflop-speed-options.md` (only the tables and "Randomized timing repeat");
   - the Handoff block and last two entries of `autopilot/overnight/progress-2026-11-28.md`.
2. **Create the branch.** `git status` must be clean on `main` (at d5440d5 or later), apart from this untracked prompt file. Create the branch `overnight/2026-12-01` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-01.md`.
   - At the top, keep a "Status" block of 5 lines. Rewrite it after every item.
   - Below it, keep a "Handoff" block of 5 lines: branch, running jobs with their log paths and estimated ends, and the next item.
   - Then add one entry per item: time, item, result (done, partial, failed or skipped), commits, numbers, next step.
   - Commit after every item.

## Rules
- **Data:**
  - Set `COACH_DB_PATH` to a copy in %TEMP%. Never touch `backend/data/coach.sqlite`.
  - Leave `%LOCALAPPDATA%\PokerCoach` alone. It is the owner's solve cache.
- **Job files live outside OneDrive.** Last night OneDrive locked a checkpoint during an atomic replace and killed a 24-session run. Put every job's checkpoints, profiles, JSONL and logs under `%TEMP%\poker-overnight-1201\`. Copy only small summaries (under 200 KB) into `autopilot/overnight/jobs/` when a job ends. The night-4 inputs in `autopilot/overnight/jobs/` may be read in place; copy one into %TEMP% before any job writes to it.
- **Memory:** last night a run died with a NumPy memory error. Before starting a second concurrent job, check free memory (`Get-CimInstance Win32_OperatingSystem`, FreePhysicalMemory). If under 4 GB free, run one job at a time.
- **Test servers:** API on 127.0.0.1:8016, web page on 5180. Don't stop processes you didn't start.
- **Background jobs:**
  - at most 2 at once, each with `OPENBLAS_NUM_THREADS=1`;
  - every job writes a start line and an exit line (or exception);
  - Status shows each job's start time and estimated end time;
  - jobs that must survive a usage stop should resume from their checkpoint.
- **Git hygiene:** commit code, tests, summaries and markdown reports only, nothing over 200 KB.
- **Reusable research code goes in the repo.** Night 4's variant scripts sit in the ignored `autopilot/overnight/jobs/profiles/` folder. Anything tonight's results depend on goes under `backend/` (for example `backend/simulation/`), behind flags, with a test.
- **Advice must not change silently:**
  - The 192-spot reference set (`backend/coach/reference_spots.json`) must still pass with default settings after every commit that touches the Coach or solver.
  - Anything that changes advice stays behind a flag that is off by default, and becomes an owner decision.
- **No "stronger" or "better" claims** without a strength-gate pre-registration committed before the run.
- **No holdout seeds tonight.** Use development seeds only. Grep the repository before choosing new offsets. At least 25000, 27000, 61000, 62000, 113700, 116700, 132837, 147200, 153800 and 179285 are used, as are 4M, 5M, 6M, 7M and 9010000. Offsets from 160000 to 175000 and 185000 to 200000 look free.
- **Failures:** if an item fails twice, log why and move on.
- **Out of scope:**
  - reading the screen of, or clicking in, third-party poker sites or clients;
  - OCR;
  - real money;
  - poker-site integration.

## Backlog
Work in order, but start background jobs first.

**0. Finish last night's broken arm (background, start now).** The range-expert saved-profile replication at offset 153800 stopped after 11 of 24 sessions.
- Resume it from its last good checkpoint if the tooling allows. Otherwise rerun all 24 sessions. Use the same settings as `nov28-repl-saved-*`, with files under %TEMP% (see Rules).
- When it ends, rerun the carryover analysis for range expert on 153800 and pooled with 116700. Update `learning-verdict-2026-11-28.md` in a new short section, or write `learning-verdict-2026-12-01.md` if item 1 finishes too.

**1. Why does carryover hurt? (goal A)** Two explanations fit night 4's numbers:
- **Stale reads:** old hands count as much as new ones, so the profile lags when the opponent changes. The range-expert penalty grew in the second half, which fits.
- **Over-exploitation:** the saved arm reaches high-confidence locks sooner (weights up to 0.75 in `solver/exploit.py` `CONFIDENCE_WEIGHT`), and the expert reads its opponent's public model, so it may counter-exploit. The expert penalty was already large in the first half, which fits this better.

Steps:
- **(a) Promote the variants into the code** behind flags that are off by default, with tests:
  - `decay`: weight each hand's action counts by `0.5 ** (age_in_hands / half_life)`. Hands suit the Coach, which has no sessions. Pick one half-life (for example 300 hands) and justify it from night-4 action counts.
  - `cap`: scale the lock weights so the maximum is 0.40 (0, 0.16, 0.29, 0.40).
  - Check that both flags off reproduces the cumulative arm exactly on its first two sessions.
- **(b) Run both variants on the existing replication schedules** (expert at 147200, range expert at 153800, `--sessions 24 --session-hands 60`). The fresh and cumulative arms already exist on these exact deals, so each variant pairs with both. That is 4 runs. Time the first session of each and log the estimated end.
- **(c) Counter-exploitation check.** Find out whether the expert's read of the agent's public model can be turned off. If a flag exists, or a small opt-in research flag can be added, run saved against fresh for 12 sessions on a fresh development offset with that read off. If carryover stops hurting, over-exploitation is the main cause.
- **(d) Report** in `autopilot/overnight/learning-verdict-2026-12-01.md`, using night 4's method: saved minus fresh and each variant minus cumulative and minus fresh, in bb/100 with 95% intervals, overall and by half, by opponent. Conclude which explanation the data favors, or that it can't be told apart. Development diagnostic only: no "stronger" claims.
- **(e) Owner decision.** If a variant beats cumulative with an interval above zero for either opponent, update the strength-gate draft to test it. Write it as `autopilot/overnight/carryover-strength-gate-draft-2026-12-01.md`: a draft, no holdout, owner decides.

**2. Recent-play indicator in the Coach (goal B).** Display only. Advice and the reference spots must stay identical.
- In the opponent profile, show each main read (for example fold to bet, bet when checked to, raise facing a bet) twice: over the last 50 hands, and all-time.
- Flag a read as "changed recently" only when both samples are large enough and the difference is clear. Pick and document a simple rule, for example at least 15 chances in each and a gap over 15 percentage points.
- Add a short note under the profile: "Advice uses all saved hands."
- Tests for the rule. A browser check at phone width (390 px) on a scratch database with about 60 synthetic hands where the opponent changes style halfway.

**3. Faster cold postflop advice, same answers (goal C).**
- **(a) Find where the time goes.** Last night's component profiling stalled in the HTTP test client and crashed in the traceback timer. Tonight call the advice handler directly with `cProfile`, without the HTTP client or `faulthandler` timers. Profile 24 cold turn and river spots from the reference set. Report the top 15 functions by cumulative time, and the shares for equity, CFR, locks, replay and explanation.
- **(b) Fix the biggest exact hot spots.** Only changes that keep all 192 reference responses identical. Measure each with a paired, randomized before/after on the same spots. Keep a change only if the median is at least 5% faster on turn or river.
- **(c) Hold the cache lock for less time.** In `coach/solve_disk.py`, build the payload (`_pack`, `np.savez`) before entering `current_solve_cache`. Hold the lock only for the revision check and the SQLite write. Keep the Delete-all race tests passing and add one for this ordering.
- **(d) Report** in `autopilot/overnight/postflop-speed-options.md`: a new dated section with the profile shares, each change's paired speed-up, and the new p95 per street. Take timings only while no learning job runs, or label them "under load".

**4. Docs.** Update README with tonight's learning verdict and the new indicator, in plain words. Update `coach-latency.md` with the new timings.

**5. More items.** Add three new items from tonight's findings and continue.

## Checks
- **About 02:00, checkpoint:**
  - full backend suite (`pytest -q`, including `machine_exact`);
  - `npx.cmd tsc -b`;
  - the Node tests (`node --test` with each `test/*.test.mjs` file);
  - `npm.cmd run build`.

  Log the results and commit, so a usage stop later still leaves verified work.
- **At 06:30, final run:**
  - Collect the background job results.
  - Run the same checks plus `npm.cmd audit`.
  - Rewrite Status as the morning summary:
    - the carryover cause, with numbers;
    - each variant against cumulative and fresh;
    - the speed changes and new p95;
    - what failed;
    - decisions for the owner;
    - exact commands to try;
    - the branch;
    - the stop time.
  - Commit and leave the working tree clean.
