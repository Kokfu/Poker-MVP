You are working overnight, unattended, in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

Tonight has two goals:
- **A.** Find out whether carrying opponent profiles across sessions helps or hurts.
- **B.** Measure the options for sub-second postflop advice, keeping today's advice as the default.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on November 28.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Never wait idle for a scheduled step.** Everything starts as soon as the item before it is done. Sleep only while a background job runs and no item can be worked on, in steps of at most 10 minutes.
- **Usage limits:** the last two runs hit a usage limit and missed the 06:30 checks. So:
  - keep messages and log reads short;
  - read only log tails;
  - take no screenshots unless a UI changed;
  - run a checkpoint regression at about 02:30 (see Checks).
- **If the backlog runs out,** add three items based on tonight's findings and do them.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - the checklists `.claude/skills/{poker-regression,strength-gate}/SKILL.md`;
   - `autopilot/overnight/agent-learning-2026-11-27.md`;
   - `autopilot/overnight/expert-family-analysis.md` (only the "Ranked hypotheses" and "Strength-gate draft" sections);
   - `autopilot/overnight/coach-latency.md` (only the latest summary).
2. **Create the branch.** `git status` must be clean on `main` (at d1ed499 or later), apart from this untracked prompt file. Create the branch `overnight/2026-11-28` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-11-28.md`.
   - At the top, keep a "Status" block of 5 lines. Rewrite it after every item.
   - Below it, keep a "Handoff" block of 5 lines: branch, running jobs with their log paths and estimated ends, and the next item.
   - Then add one entry per item: time, item, result (done, partial, failed or skipped), commits, numbers, next step.
   - Commit after every item.

## Rules
- **Data:**
  - Set `COACH_DB_PATH` to a copy in %TEMP%. Never touch `backend/data/coach.sqlite`.
  - Leave `%LOCALAPPDATA%\PokerCoach` alone. It is the owner's solve cache.
- **Test servers:** API on 127.0.0.1:8015, web page on 5179. Don't stop processes you didn't start.
- **Background jobs:**
  - at most 2 at once, each with `OPENBLAS_NUM_THREADS=1`;
  - output goes to `autopilot/overnight/jobs/<name>.log`;
  - every job writes a start line and an exit line (or exception);
  - Status shows each job's start time and estimated end time.
- **Git hygiene:** commit summaries and markdown reports only, nothing over 200 KB. Job logs, locks, JSONL and profiles are already ignored.
- **Advice must not change silently:**
  - The 192-spot reference set (`backend/coach/reference_spots.json`) must still pass with default settings after every commit that touches the Coach or solver.
  - Anything that changes advice stays behind a flag that is off by default, and becomes an owner decision.
- **No "stronger" or "better" claims** without a strength-gate pre-registration committed before the run.
- **No holdout seeds tonight.** Use development seeds only. Grep the repository before choosing new offsets. At least 25000, 27000, 61000, 62000, 113700 and 116700 are used, as are 4M, 5M, 6M, 7M and 9010000. Offsets from 130000 to 200000 look free.
- **Failures:** if an item fails twice, log why and move on.
- **Out of scope:**
  - reading the screen of, or clicking in, third-party poker sites or clients;
  - OCR;
  - real money;
  - poker-site integration.

## Backlog
Work in order, but start background jobs first.

**0. Start these background jobs now.**
- **(a) Matched fresh-profile controls.** Run the two commands in "Matched fresh-profile control" in `agent-learning-2026-11-27.md`, one after the other.
  - First check that the saved-profile summaries and profiles they compare against exist under `autopilot/overnight/jobs/`. If any are missing, log it and rerun the saved-profile arm on the same offsets too.
  - Each run takes about 30–40 minutes.
- **(b) Replication on new deals.** Pick two fresh development offsets. For each opponent (`expert`, `range_expert`), run both arms on the same offset: saved profiles (`--profile-dir`) and fresh profiles each session. Use `--sessions 24 --session-hands 60`.
  - Start (b) when (a) frees a slot.
  - This adds 4 runs of about 30–40 minutes each.

**1. Learning verdict.** When (a) finishes, run `analyze_learning_carryover.py` for both opponents. Repeat when (b) finishes, and pool the results.
- Report the paired difference (saved minus fresh) with intervals: overall, first half and second half of the sessions, by opponent.
- Write `autopilot/overnight/learning-verdict-2026-11-28.md` with one of three conclusions: carryover helps, hurts, or can't be told apart at this size.
- It is a development diagnostic, not a strength claim.

**2. If carryover hurts or is unclear: find out why.** The Coach builds its opponent profile from saved hands with the same opponent-model code, so this matters beyond the agent.
- Check how the profile weighs old against new hands, and how confidence gates its locks.
- Compare the profiles of early and late sessions against the opponents' actual action frequencies.
- Prototype at most two opt-in variants behind flags that are off by default. Examples: a recency window or decay, or a stricter confidence gate.
- Test each on development seeds only, with the fresh-profile arm as the control.
- Write a strength-gate pre-registration draft (not committed as final, no holdout) for the best variant. Make it an owner decision.

**3. Postflop speed options (goal B).** Today a fresh spot's p95 is about 1.06 s on the flop, 1.96 s on the turn and 2.42 s on the river, against a target of 1 s.
- **(a) Profile** cold turn and river requests on the reference spots. Measure how much of the time goes to equity, CFR, locks, replay and explanation.
- **(b) Iteration curve.** For 3–4 lower CFR iteration budgets, measure on the 192 reference spots:
  - latency p95 per street;
  - agreement with today's advice (same action; same action and size);
  - the EV given up against today's full solve, in bb.
- **(c) Better quick answer.** Today's quick answer agrees with the full one on only 75 of 144 postflop spots (52%). Try a small, fast solve or a better heuristic, and report the same agreement numbers and latency.
- **(d) Precomputed common flops.** Estimate how often standard lines hit the cache:
  - 100 bb;
  - single-raised pot, button against big blind;
  - no opponent profile.

  Cover the most common flop textures. Measure the hit rate and the disk size. Note that the user cache is capped at 32 MB, so precomputed solves need their own file and a size budget.
- **Deliverables:**
  - Put the default-preserving speed-ups into the code.
  - Put advice-changing ones behind flags that are off by default.
  - Write `autopilot/overnight/postflop-speed-options.md`. Include a table of options showing latency, agreement, EV cost and disk size, and recommend one as an owner decision.

**4. Coach profile check in the app.**
- On a scratch database, log about 30 synthetic hands for one opponent.
- Confirm the Coach's advice uses the profile, and that "Delete all" in Saved data clears both the hands and the solve cache next to the scratch database.
- Do a browser check at phone width.

**5. Docs.**
- Update README and `coach-latency.md` with tonight's numbers.
- Add a short "How opponent learning works" section in plain words to the README.

**6. More items.** Add three new items from tonight's findings and continue.

## Checks
- **About 02:30, checkpoint:**
  - full backend suite;
  - `npx.cmd tsc -b`;
  - the Node tests (`node --test` with each `test/*.test.mjs` file);
  - `npm.cmd run build`.

  Log the results and commit, so a usage stop later still leaves verified work.
- **At 06:30, final run:**
  - Collect the background job results.
  - Run the same checks plus `npm.cmd audit`.
  - Rewrite Status as the morning summary:
    - the learning verdict, with numbers;
    - the speed options table;
    - what failed;
    - decisions for the owner;
    - exact commands to try;
    - the branch;
    - the stop time.
  - Commit and leave the working tree clean.
