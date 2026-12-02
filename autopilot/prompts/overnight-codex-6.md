You are working overnight, unattended, in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

Night 5 found that the 0.40 lock cap beat cumulative opponent profiles on development deals: +103.78 bb/100 against expert and +68.33 against range expert. The owner has approved the formal test. Tonight's goal is to **register and run the holdout strength gate for the capped locks**, so the result can decide whether the cap becomes the Coach default. Everything else tonight is secondary.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 2.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Never wait idle for a scheduled step.** Sleep only while the gate runs and no item can be worked on, in steps of at most 10 minutes.
- **Usage limits stopped every previous run.** So:
  - keep messages and log reads short; read only log tails;
  - commit after every item;
  - **launch the gate as a detached process** (`Start-Process`, not a child of your shell), so it keeps running if you are stopped. Its runner must finish every block by itself, resume from checkpoints, and write its own start, progress and exit lines.
- **If you are stopped and the owner types "continue",** read the Handoff block first, check `Get-Date`, and check whether the gate process is still running (by its PID and log tail) before doing anything else. Never start a second copy of the gate.
- **The gate may take longer than one night.** That's fine. Never shorten, retune or stop it to finish by 07:00. Report how far it got.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/strength-gate/SKILL.md` (follow it exactly);
   - `autopilot/overnight/carryover-strength-gate-draft-2026-12-01.md`;
   - `autopilot/overnight/cap-block-pilot-2026-12-01.md`;
   - `backend/simulation/cap_block_pilot.py` and `backend/simulation/carryover_analysis.py`;
   - one previous pre-registration, for example `autopilot/prereg-step-19.md`.
2. **Create the branch.** `git status` must be clean on `main` (at 4e38448 or later), apart from this untracked prompt file. Create the branch `overnight/2026-12-02` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-02.md`, with a 5-line "Status" block, a 5-line "Handoff" block (branch, gate PID, log path, blocks done, estimated end), then one entry per item. Commit after every item.

## Rules
- **Data:** set `COACH_DB_PATH` to a copy in %TEMP%. Never touch `backend/data/coach.sqlite` or `%LOCALAPPDATA%\PokerCoach`.
- **Job files live outside OneDrive,** under `%TEMP%\poker-gate-1202\`. Copy only small summaries (under 200 KB) into the repo.
- **Memory:** use 2 gate workers only if at least 4 GB of physical memory is free when you start; otherwise 1. Each worker uses `OPENBLAS_NUM_THREADS=1`. The worker count must not change any result.
- **Holdout discipline (the most important rule):**
  - No holdout deal is played before the registration commit exists.
  - Run the gate from a **separate git worktree at the registration commit**, outside OneDrive (for example `%TEMP%\poker-gate-1202\worktree`, using the main checkout's `backend\.venv` Python). Later commits on the branch must not change the code the gate runs.
  - Record the registration commit hash in every gate summary. The runner refuses to start if the worktree has uncommitted changes.
  - Never re-run, retune or extend the gate on the same holdout seeds after seeing any result. If something breaks mid-run, resume the same frozen run; if it can't resume, log it and stop the gate.
  - Development seeds only for every other experiment tonight.
- **Advice must not change silently.** The 192-spot reference set must still pass with default settings after every commit that touches the Coach or solver. The cap stays off by default tonight, whatever the result.
- **Failures:** if an item fails twice, log why and move on, except the holdout rule above.
- **Out of scope:** reading the screen of, or clicking in, third-party poker sites or clients; OCR; real money; poker-site integration.

## Backlog

**1. Build the holdout block runner (development seeds only).**
- Extend `cap_block_pilot.py`, or add a gate runner next to it, so it can:
  - run the three arms (cap, cumulative, fresh) for both opponents in independent blocks of 8 sessions × 60 hands, starting each block with empty profiles;
  - use `--seed-set holdout` only when given a `--registration` path to a committed pre-registration file, and record that file's commit hash;
  - give every block its own non-overlapping seed range, and check that no range overlaps any offset used before;
  - resume after a crash or stop, and run detached.
- Relax the "carryover research requires development deals" check in `agent_cli.py` only for this registered path.
- Write the analysis in advance, so it runs unchanged on the gate output: the pass rule below, by-opponent and pooled intervals, and the diagnostics.
- Tests:
  - holdout refused without a registration;
  - blocks start empty;
  - cap, cumulative and fresh produce identical first sessions in a block;
  - resume reproduces an uninterrupted run;
  - the analysis gives the expected verdict on a small synthetic input.
- Run one complete block per opponent on development seeds to check timing and parity. Then run the full backend suite.

**2. Write and commit the pre-registration** as `autopilot/prereg-cap-locks.md`, following the strength-gate checklist. Base it on the night-5 draft with these settings:
- **Arms:**
  - candidate: cumulative profiles with lock weights 0, 0.16, 0.29 and 0.40;
  - baseline: cumulative profiles with today's weights 0, 0.30, 0.55 and 0.75;
  - control: fresh profiles each session.
- **Opponents:** `expert` and `range_expert`, with their normal public reads.
- **Size:** **8 independent blocks** of 8 sessions × 60 hands per arm and opponent. That is 384 paired sessions and 46,080 hands, smaller than the draft's 12 blocks.
  - The pilot's block standard deviation (about 65 bb/100 against cumulative) gives a pooled 95% half-width of about 31 bb/100. The development effect was about 86, so this is enough for the primary contrast.
  - Pick fresh holdout offsets after grepping: 9,000,000 and above, avoiding 9,010,000 and every other used range.
- **Primary contrast:** candidate minus baseline over sessions 2–8, in bb/100, with equal weight for the two opponents. Use 2,000 paired block-bootstrap resamples, statistics seed 91002.
- **Pass rule:**
  - pooled primary lower bound above 0;
  - each opponent's primary lower bound above −60;
  - zero illegal actions, engine or solver fallbacks, and deal mismatches in every arm.
- **Reported but not gating:** candidate minus fresh, and baseline minus fresh, pooled and by opponent. The night-5 pilot put the fresh comparison too close to call. It answers a different question (whether profiles help at all), so it doesn't gate the cap. State in the registration that a separate test would be needed before turning profiles off.
- Include the smallest detectable effect, the cost in hours from the item-1 timing, the frozen source revision, and the seed manifest.

**3. Launch the gate.** Right after the registration commit:
- create the worktree at that commit;
- launch the runner detached, with 1 or 2 workers as Rules says;
- log the PID, the log path and the estimated end in Handoff.

**4. Prepare the Coach switch (off by default), while the gate runs.** Keep CPU use light so the gate isn't slowed.
- Add a Coach setting, `POKER_COACH_LOCK_WEIGHTING=capped`, that uses the capped weights for Coach advice. Unset keeps today's weights.
- The disk and memory solve-cache keys must include the weighting, so capped and default advice never mix.
- Tests:
  - the default passes all 192 reference spots unchanged;
  - with the setting, a spot with a strong saved profile gives advice that differs from the default and is cached separately.
- Do not turn it on. The owner turns it on only if the gate passes.

**5. Monitor the gate.** Every 30–60 minutes, read only the runner's log tail and summary. Update Status and Handoff with blocks done per arm and opponent, the diagnostics, and the estimated end.
- Look only at the diagnostics until the gate ends, never at bb/100 results, so nothing tempts a change.
- If a worker crashes, resume it. If it fails twice, log it and leave the rest running.

**6. When the gate finishes,** run the pre-written analysis unchanged. Write `autopilot/overnight/cap-gate-result-2026-12-02.md` with:
- PASS or FAIL by the registered rule;
- every number with its interval;
- hands played and diagnostics;
- the fresh-profile comparisons, clearly marked as not gating.

If the gate is still running at 06:30, write the partial status instead. Never report partial bb/100 as a result.

**7. Docs.** Update the README "How opponent learning works" section with the gate status in plain words.

## Checks
- **Before launching the gate:** full backend suite, `npx.cmd tsc -b`, the Node tests and `npm.cmd run build`. Commit the results.
- **At 06:30, final run:**
  - If the gate has finished, run the full suite again. If it is still running, run only the focused tests for the files changed tonight, to avoid slowing the gate.
  - Run `npm.cmd audit`.
  - Rewrite Status as the morning summary:
    - the gate state: PASS, FAIL or running (blocks done, estimated end);
    - the registration commit and gate PID;
    - what failed;
    - decisions for the owner;
    - exact commands to resume or analyze the gate;
    - the branch;
    - the stop time.
  - Commit, and leave the working tree clean. A running detached gate is fine.
