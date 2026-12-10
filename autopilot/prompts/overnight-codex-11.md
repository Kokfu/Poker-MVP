You are working unattended in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** Night 10 (`autopilot/overnight/coach-speed-result-2026-12-08.md`, merged into `main`) made the Coach faster with every answer byte-identical. First-use p95 on the 192 reference spots went from `main` to the branch as follows:

| Street | Before | After |
| --- | ---: | ---: |
| Preflop | 436 ms | 351 ms |
| Flop | 560 ms | 495 ms |
| Turn | 1,118 ms | 910 ms |
| River | 1,464 ms | 1,298 ms |

- **Kept and on by default:** batched lock fitting, board equity matrices built in two helper processes, and disk-cache writes after the answer.
- **Kept but off by default:** server presolve (`POKER_COACH_PRESOLVE_WORKERS`) and the rebuild after a logged hand (`POKER_COACH_REFRESH_AFTER_LOG`). Each failed its pre-written default rule.

**Tonight's goal** is the river (the only street still over the 1.0 s target) and the two slow moments the result file names:
- the first decision after a new turn or river card;
- the first hand after logging a hand.

Every full answer must stay byte-identical.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 10.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Keep-awake:** if you have a keep-awake tool, turn it on first.
- **Long runs:** run anything longer than about 5 minutes as a background job. That covers timing passes, the 192-spot reference check and the CI set. Each job writes its own start, progress and exit lines under `%TEMP%\poker-speed-1210\`.
- **Waiting:** never wait idle for a scheduled step. Foreground sleep is not available. Wait with a background watcher that checks at most every 10 minutes and wakes you when the job exits, when an error appears, or at 06:30. A watcher that expires must be re-armed.
- **Keep it short:** keep messages and log reads short, and read only log tails. Commit after every item.
- **If you are stopped and the owner types "continue",** read the Handoff block first. Then check `Get-Date` and which background jobs are still running. Never start a second copy of a job.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/poker-regression/SKILL.md`;
   - `autopilot/coach-speed-plan-2026-12-08.md` (with its three amendments);
   - `autopilot/overnight/coach-speed-result-2026-12-08.md` and `autopilot/overnight/progress-2026-12-08.md`;
   - `backend/solver/cfr.py`, `backend/solver/bot.py`, `backend/coach/advisor.py`, `service.py`, `equity_pool.py`, `presolve.py`, `refresh.py`, `solve_disk.py` and `warmup.py`;
   - the drivers `autopilot/overnight/time_coach_paired.py`, `time_coach_presolve.py`, `time_coach_refresh.py`, `time_coach_sequence.py` and `profile_coach_components.py`.
2. **Create the branch.** `git status` must be clean on `main` (at the night-10 merge or later), apart from this untracked prompt file. Create `overnight/2026-12-10` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - Never check out `main` or switch branches in this folder. For a "before" copy, use `git archive` into `%TEMP%`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-10.md`:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (branch, running job and PID, log path, current item, last commit);
   - one entry per item.

## Rules
- **The full answer must not change.** With default settings, all 192 reference spots must match their checked-in fingerprints byte for byte (`python -m coach.reference_spots`, run from `backend`).
  - The simulation bots share the solver, so their tests must pass unchanged too.
  - Anything that moves a fingerprint may exist only behind an opt-in flag that is off by default, and only as research. `--record` is forbidden.
- **Timing protocol:** night 10's final protocol (amendment 2): paired arms interleaved in 12-spot chunks, a fresh high-priority process per arm and chunk, seeded random arm order, two passes, and no repo writes during timing. Hand-order candidates use amendment 3's driver and rule.
  - Run timing only while nothing else heavy runs. Log free memory and CPU load at the start of each pass.
  - Free memory was 0.3–3.2 GB on night 10. If it is under 1 GB at a pass start, wait (with the watcher) and log it.
- **Keep rule for a code change** (unchanged from night 10): keep it only if all of the following hold:
  - all 192 fingerprints match;
  - the pooled median paired speed-up is at least 5% on at least one postflop street;
  - no street is more than 2% slower;
  - both passes are faster on the qualifying street.

  Judge each candidate against both the commit before it and tonight's `main` baseline, and report both. If the two disagree, the stricter one decides.
- **Don't re-test presolve's default tonight.** It failed a pre-written rule on night 10. Rerunning the same rule until it passes is not allowed. Turning it on is the owner's call.
- **Data:** set `COACH_DB_PATH` to a scratch copy in %TEMP%. Never touch `backend/data/coach.sqlite` or `%LOCALAPPDATA%\PokerCoach`. A scratch database keeps its solve-disk cache next to it.
- **Job files** go under `%TEMP%\poker-speed-1210\`. Copy only small summaries (under 200 KB) into `autopilot/overnight/jobs/`.
- **Leave alone** `%TEMP%\poker-gate-1202\`, `poker-study-1204\`, `poker-gate-1205\`, `poker-study-1206\` and `poker-speed-1208\`.
- **Paths in files:** write Windows paths with forward slashes or raw strings. Before every commit, run `grep -P "[\x00-\x08]"` on the files you changed, and fix any hit.
- **CI:** the full CI set is `pytest -q -p no:cacheprovider -m "not machine_exact"`, run from `backend`, about 13 minutes. It must pass after your **last** backend code change. Run it again after any later code change.
- **Frontend changes** (none are expected) need `npx.cmd tsc -b`, the Node tests, `npm.cmd run build`, and a coach-ui-test pass on a scratch database.
- **Failures:** if an item fails twice, log why and move on.
- **No strength claims.** Speed work with matching fingerprints can't change strength.
- **Out of scope:** reading the screen of, or clicking in, third-party poker sites or clients; OCR; real money; poker-site integration.

## Backlog

**1. Baseline on tonight's `main`.**
- Run the first-use 192-spot reference run, with and without `--prefetch-ms 600`.
- Run `time_coach_sequence.py first-use` and `sequence`.
- Run the refresh driver's hand-order measure with the setting off.
- cProfile 12 cold river requests, plus 12 first decisions right after a new turn card and 12 after a new river card in hand order. Break each into CFR, lock fitting, the locked preflop policy, equity, profile, disk and other.

Commit the summaries.

**2. Write and commit `autopilot/coach-speed-plan-2026-12-10.md`** before any candidate is measured. It holds:
- the protocol, keep rule and target above;
- each candidate's measure (cold paired, or hand order with its gap);
- for any new default-on background work, a rule fixed in advance in the shape of amendment 3: the main gap and no gap, the log or confirmed request no more than 5% slower at p95.

**3. Depth-batched DCFR.** Store regrets and strategy sums per tree depth, so the backward pass and the regret update run one NumPy call per depth instead of one per node. This is the same idea that made lock fitting faster on night 10.
- Prove it bit for bit: a test over many random trees and shapes, including signed zeros and empty reach, comparing every iteration's regrets, strategy sums and final policy with the per-node code.
- Then run the 192 reference spots and the paired timing.

**4. Card-independent work when a street closes.** When a confirmed request shows that the opponent's call or check has closed the flop or turn, start the next street's work that doesn't depend on the next card, in the background. For example:
- the current street's final solve and its range split;
- the opponent profile and locks;
- the tree for each starting pot and stack.

The first decision after the new card can then reuse them. First measure how much of that request is card-independent (item 1's profile). If it's under 15%, log that and skip the item. If you build it, its answers must be identical, and it's measured in hand order with the plan's rule.

**5. Rebuild after a logged hand, with take-over.** A new design, not a third try of the same code. When a request arrives while the background rebuild for its seat is running, it takes over that rebuild's result instead of competing with it. The profile is never built twice, and the log request does no extra work.
- Measure it once with amendment 3's driver and rule (2.0 s gap as the main setting, no gap as the guard).
- It becomes the default only if it passes. Otherwise it stays off, and the numbers are reported.

**6. Results.** Write `autopilot/overnight/coach-speed-result-2026-12-10.md` with:
- the baseline;
- each candidate, kept or dropped, with paired numbers against both baselines;
- before and after per street against the 1.0 s target, run back to back on a quiet host;
- what is still slow, and the next idea.

Add a short dated pointer section to `coach-latency.md`. If a setting or behaviour changed, add a plain-words line to the README.

## Checks at 06:30
- Run the 192 reference spots with defaults, the full CI set (if any backend code changed since the last full run) and `npm.cmd audit`.
- Rewrite Status as the morning summary:
  - what got faster, per street;
  - what was kept, dropped and still open;
  - decisions for the owner;
  - the exact commands to reproduce the before and after timings;
  - branch;
  - stop time.
- Commit, and leave the working tree clean with no background jobs running.
