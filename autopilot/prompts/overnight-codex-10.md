You are working unattended in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** Opponent-memory tuning is closed:
- Night 8's holdout gate failed.
- Night 9's development follow-up met the pre-written "stop" rule.

The Coach keeps all saved hands with capped weights. Tonight's work is Coach **speed**.

The owner plays online practice sessions with a time limit, and full postflop advice is still too slow on a new spot. The last quiet first-use numbers on the 192 reference spots were p95 1.06 s on the flop, 1.96 s on the turn and 2.42 s on the river. `autopilot/overnight/coach-latency.md` holds that baseline: its "Quiet first-use reference measurements" section is from November 27, and its December 1 section holds a 24-spot cold profile.

**Tonight's goal:** cut the time from a confirmed entry to the full answer, and leave every full answer exactly as it is today.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 8.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Keep-awake:** if you have a keep-awake tool, turn it on first.
- **Long runs:** run anything longer than about 5 minutes as a background job. That covers timing passes, the 192-spot reference check and the CI set. Each job writes its own start, progress and exit lines under `%TEMP%\poker-speed-1208\`.
- **Waiting:** never wait idle for a scheduled step. Foreground sleep is not available. Wait with a background watcher that checks at most every 10 minutes and wakes you when the job exits, when an error appears, or at 06:30.
- **Keep it short:** keep messages and log reads short, and read only log tails. Commit after every item.
- **If you are stopped and the owner types "continue",** read the Handoff block first. Then check `Get-Date` and which background jobs are still running. Never start a second copy of a job.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/poker-regression/SKILL.md` and `.claude/skills/coach-ui-test/SKILL.md`;
   - `autopilot/overnight/coach-latency.md` and `autopilot/overnight/postflop-speed-options.md`, in full;
   - `backend/coach/service.py`, `advisor.py`, `speculation.py`, `solve_disk.py`, `warmup.py` and `reference_spots.py`;
   - `backend/solver/bot.py` and the CFR module it calls;
   - `frontend/src/AdvicePrefetch.ts`, and the prefetch calls in `frontend/src/Coach.tsx`;
   - the timing drivers `autopilot/overnight/time_coach*.py` and `profile_coach_replay.py`.
2. **Create the branch.** `git status` must be clean on `main` (at 4d3b17f or later), apart from this untracked prompt file. Create `overnight/2026-12-08` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-08.md`:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (branch, running job and PID, log path, current item, last commit);
   - one entry per item.

## Rules
- **The full answer must not change.** With default settings, all 192 reference spots must match their checked-in fingerprints byte for byte (`python -m coach.reference_spots`, run from `backend`).
  - The solver is shared with the simulation bots, so their tests must pass unchanged too.
  - A change that moves any fingerprint may exist only behind an opt-in flag that is off by default, and only as research. Never re-record the reference file (`--record` is forbidden tonight).
- **Already tried; don't repeat:** these were measured and dropped earlier. Retry one only if you have a clearly different idea, and say what differs.
  - buffer reuse in CFR, in lock fitting and for fitted policies;
  - in-place fold terminal adjustments;
  - cancelling speculation at solve boundaries;
  - a bundled cache of precomputed flops;
  - fewer CFR iterations as the default (outliers up to 22.85 bb);
  - more BLAS threads (it changes fingerprints).
- **Timing protocol.** Write it into the plan before you measure any candidate:
  - paired and in seeded random order;
  - a fresh process per arm and pass, with cold memory caches and one BLAS/OMP/MKL thread;
  - at least 24 spots per street from the reference set;
  - two passes in separate processes;
  - nearest-rank p95 and median paired speed-up per street.
  - Run timing only while nothing else heavy is running: no tests, no other timing job, no builds. Log free memory and CPU load at the start of each pass.
- **Keep rule for a code change,** fixed in the plan: keep it only if all of the following hold:
  - all 192 fingerprints match;
  - the median paired speed-up is at least 5% on at least one street;
  - no street's median gets slower by more than 2%;
  - both passes agree on the direction.

  Otherwise revert it, and record the numbers in the result doc.
- **Data:** set `COACH_DB_PATH` to a scratch copy in %TEMP%. Never touch `backend/data/coach.sqlite` or `%LOCALAPPDATA%\PokerCoach`. A scratch database keeps its solve-disk cache next to it (`<name>.exact-solves.sqlite`). Check that path once before the first timing run.
- **Job files** go under `%TEMP%\poker-speed-1208\`. Copy only small summaries (under 200 KB) into `autopilot/overnight/jobs/`.
- **Leave alone** `%TEMP%\poker-gate-1202\`, `poker-study-1204\`, `poker-gate-1205\` and `poker-study-1206\`.
- **Paths in files:** write Windows paths with forward slashes or raw strings. On the last two nights, `\b` and `\a` inside Python strings put control characters into the progress file. Before every commit, run `grep -P "[\x00-\x08]"` on the files you changed, and fix any hit.
- **CI:** the full CI set is `pytest -q -p no:cacheprovider -m "not machine_exact"`, run from `backend`, about 13 minutes. It must pass after your **last** backend code change. If you change code after a full run, run it again (night 7 broke CI this way).
- **Frontend changes** need `npx.cmd tsc -b`, the Node tests, `npm.cmd run build`, and a coach-ui-test pass in the browser pane on a scratch database. Use the "key" action for keyboard entry.
- **Failures:** if an item fails twice, log why and move on.
- **No strength claims.** Speed work can't make the bot stronger or weaker as long as the fingerprints match. Don't say otherwise.
- **Out of scope:** reading the screen of, or clicking in, third-party poker sites or clients; OCR; real money; poker-site integration.

## Backlog

**1. Baseline on today's `main`.**
- Rerun the quiet first-use 192-spot measurement with the disk cache on and a fresh scratch cache. Also run it with `--prefetch-ms 600`.
- Rerun `time_coach_sequence.py first-use` and `sequence`.
- Then cProfile 12 cold flop, 12 turn and 12 river requests, and break the time into equity matrices, locks, CFR, replay, preflop policy, profile build and other.

This is tonight's reference. Commit the summaries.

**2. Write and commit `autopilot/coach-speed-plan-2026-12-08.md`** before any candidate is measured. It holds:
- the timing protocol and the keep rule above;
- the user-facing measure for item 4: confirmed entry to full answer in hand order, with a 1.0 s "typing" gap between the confirmed hero action and the opponent's reply, and also with no gap (the worst case);
- the target: p95 at or below 1.0 s on each street in the first-use reference measurement. Say plainly that one night may not reach it, and that a miss is reported as a miss.

**3. Exact-preserving speed-ups, chosen from the item 1 profile.** Work on the largest component first. Ideas to try:
- Run independent cold work at the same time. Examples: the board's equity matrices, the other seat's locked preflop policy, and the profile build. Each result must stay the same computation, so the output is byte-identical.
- Lower the cost of `_terminal_values` and `fit_frequencies` without changing the order of floating-point operations.
- Cut work done more than once per request, such as matrices rebuilt across streets or replay steps.

One commit per kept change, each with its paired numbers.

**4. Presolve the opponent's likely replies.** Today the browser speculates on one highlighted or focused opponent action, after 180 ms.

Build a server-side option. Right after a confirmed hero action, it presolves the hero's next decision for each opponent reply that keeps the hand on the same street: the bet and raise sizes from the Coach's one-click size chips, and check where it applies. It stores the results in the existing exact memory and disk caches under their normal keys, so a hit is the same answer.
- **Workers:** use separate worker processes at below-normal priority, at most 2, and 1 if less than 4 GB of physical memory is free. That way a confirmed request never waits behind a presolve.
- **Cancellation:** cancel or discard the queued presolves when the next confirmed request arrives.
- **Flag:** `POKER_COACH_PRESOLVE_WORKERS`, default 0 until it passes.
- **Tests:** a hit returns the same fingerprint as a cold solve; a miss changes nothing; Delete all still clears everything; the launcher and Docker start with workers on and off.
- **Measure** in hand order, as in the plan:
  - the confirmed-request p95 per street, on and off;
  - the hit rate for chip sizes;
  - a typed off-chip amount.

  Also check that confirmed requests don't get slower while presolves run. Use the two-client driver as a guide.
- **Default:** if it improves the user-facing p95 under the keep rule and never slows a confirmed request by more than 5% at p95, set the default to 1 worker. Log that as a decision for the owner, with how to turn it off. Otherwise leave it at 0 and report the numbers.

**5. Results.** Write `autopilot/overnight/coach-speed-result-2026-12-08.md` with:
- the baseline;
- each candidate, kept or dropped, with paired numbers;
- the presolve results and its default;
- the before and after per-street p95 next to the 1.0 s target;
- what is still slow, and the next idea with its likely size.

Add a short dated pointer section to `coach-latency.md`. If behaviour or a setting changed, add a plain-words line to the README.

## Checks at 06:30
- Run the 192 reference spots with defaults, the full CI set (if any backend code changed since the last full run), the frontend checks (if frontend changed) and `npm.cmd audit`.
- Rewrite Status as the morning summary:
  - what got faster, per street;
  - what was kept, dropped and still open;
  - decisions for the owner;
  - the exact commands to reproduce the before and after timings;
  - branch;
  - stop time.
- Commit, and leave the working tree clean with no background jobs running.
