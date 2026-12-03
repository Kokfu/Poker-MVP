You are working overnight, unattended, in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

Night 6's holdout gate passed: capped lock weights (0, 0.16, 0.29, 0.40) beat cumulative profiles with today's weights by +63.44 bb/100 [+30.11, +97.33]. The owner made capped weighting the Coach default on main (10357aa). One problem remains. In the same gate, the non-gating control (fresh profiles every session) still beat capped carryover by 41.05 bb/100 [9.31, 77.41].

That fresh arm also used the old uncapped weights, so the gap mixes two things:
- how much history the profile keeps;
- how strongly the solver acts on it.

Night 5 also showed that the expert's public read of the agent made no difference (interaction 0.00 [0.00, 0.00]), so the opponent adapting to the agent is not the explanation.

Tonight's goal is to **find out, on development deals only, whether a shorter memory or a lower cap closes the gap to fresh profiles.** The answer decides what the next holdout gate should test. Advice must not change tonight.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 4.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Never wait idle for a scheduled step.** Sleep only while the study runs and no item can be worked on, in steps of at most 10 minutes.
- **Usage limits stopped every previous run.** So:
  - keep messages and log reads short; read only log tails;
  - commit after every item;
  - **launch the study as a detached process** (`Start-Process`, as for the night-6 gate). It must resume from checkpoints, finish every block by itself, and write its own start, progress and exit lines.
- **If you are stopped and the owner types "continue",** do these before anything else:
  - read the Handoff block;
  - check `Get-Date`;
  - check whether the study process is still running (PID and log tail).

  Never start a second copy of the study.
- **The study may take longer than one night.** That's fine. Never shorten, retune or stop it to finish by 07:00.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/strength-gate/SKILL.md`;
   - `autopilot/overnight/cap-gate-result-2026-12-02.md`;
   - the "Counter-exploitation" and "Same-deal read-enabled follow-up" sections of `autopilot/overnight/learning-verdict-2026-12-01.md`;
   - `backend/simulation/carryover.py`, `cap_gate.py`, `cap_gate_plan.py` and `cap_gate_analysis.py`;
   - `backend/solver/exploit.py` (`CONFIDENCE_WEIGHT`, `CAPPED_CONFIDENCE_WEIGHT`);
   - `lock_weighting` in `backend/coach/service.py`.
2. **Create the branch.** `git status` must be clean on `main` (at 10357aa or later), apart from this untracked prompt file. Create the branch `overnight/2026-12-04` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-04.md`:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (branch, study PID, log path, blocks done, estimated end);
   - one entry per item.

   Commit after every item.

## Rules
- **Data:** set `COACH_DB_PATH` to a copy in %TEMP%. Never touch `backend/data/coach.sqlite` or `%LOCALAPPDATA%\PokerCoach`.
- **Job files live outside OneDrive,** under `%TEMP%\poker-study-1204\`. Copy only small summaries (under 200 KB) into the repo.
- **Leave alone** `%TEMP%\poker-gate-1202\` (night 6's frozen worktree). The owner will clean it up.
- **Memory:** use 2 study workers only if at least 4 GB of physical memory is free when you launch; otherwise use 1. Each worker uses `OPENBLAS_NUM_THREADS=1`. The worker count must not change any result.
- **No holdout seeds tonight.** Use development seeds only.
  - Grep the repository before choosing offsets. At least these are used: 113700, 116700, 147200, 153800, 161000, 164000, 169000, 187000, 189000, 193000, 204000, 206000, the 1M–7M ranges, 9000000, 9010000 and 9020000.
  - Offsets from 230000 up look free. Every block needs its own non-overlapping range, and the runner must check that.
- **Advice must not change.** The 192-spot reference set must still pass with default settings after every commit that touches the Coach or solver. Everything new stays behind flags that are off by default.
- **No "stronger" or "better" claims.** Tonight is a development study. Only a later registered holdout gate can decide a default.
- **Failures:** if an item fails twice, log why and move on.
- **Out of scope:**
  - reading the screen of, or clicking in, third-party poker sites or clients;
  - OCR;
  - real money;
  - poker-site integration.

## Backlog

**1. Add the research variants** behind flags in `CarryoverResearch` (or next to it), off by default, with tests.
- **`window=N`:** the profile uses only the opponent's last N hands. Drop older hands from the action counts and from the showdown data alike, and document exactly what is dropped. The window rolls across session boundaries, so at the start of session k it still holds the last N hands of earlier sessions. Fresh profiles, by contrast, start empty every session.
- **`weights=`:** select the lock-weight table, one of:
  - `confidence` (0, 0.30, 0.55, 0.75);
  - `capped` (0, 0.16, 0.29, 0.40);
  - `low` (0, 0.10, 0.18, 0.25), today's table scaled to a 0.25 maximum, like `capped`.
- Tests:
  - flags off reproduces today's cumulative arm exactly;
  - a window at least as long as all hands played reproduces the all-hands arm exactly;
  - the window drops exactly the hands it should;
  - `low` matches the scaled table.

**2. Generalize the block runner and write the analysis plan.**
- Let `cap_gate.py` (or a sibling such as `memory_study.py`, reusing its checkpoints, isolation and detached supervisor) take a list of named arms instead of the fixed three.
- **Arms**, all using cumulative profiles within a block unless named otherwise:

  | Arm | Profile history | Weights |
  | --- | --- | --- |
  | `capped_all` (baseline, today's Coach default) | all hands in the block | capped |
  | `fresh_capped` | reset every session | capped |
  | `fresh_confidence` (replicates night 6's control) | reset every session | confidence |
  | `window_120` | last 120 hands | capped |
  | `window_240` | last 240 hands | capped |
  | `low_all` | all hands in the block | low |

- **Size:** 4 blocks per opponent (`expert` and `range_expert`), each 8 sessions × 60 hands, starting from empty profiles. That is 23,040 hands. Night 6 measured about 2,000 hands per worker-hour, so this is about 11.5 worker-hours. Run block pairs in order: block 1 for both opponents, then block 2, and so on. A partial study is then still balanced.
- **Before launching, commit `autopilot/memory-study-plan-2026-12-04.md`.** It fixes the analysis in advance:
  - **Primary comparisons:** each arm minus `capped_all` over sessions 2–8, in bb/100. Weight the two opponents equally. Use 2,000 paired block-bootstrap resamples with statistics seed 91002.
  - **Also report** each arm minus `fresh_capped`, and every comparison by opponent and by session half.
  - **Selection rule for the next holdout gate:** an arm qualifies only if its pooled primary lower bound is above 0 and neither opponent's point estimate is below −30. Among those that qualify, pick the highest pooled point estimate. If none qualifies, the recommendation is "keep `capped_all`".
  - **Report** how many blocks finished, and say plainly that intervals from 4 blocks are wide and five comparisons were made.
- Write the analysis code before the run and test it on a small synthetic input.

**3. Launch the study.**
- Check memory, then launch detached from a clean worktree at the plan commit under `%TEMP%\poker-study-1204\worktree`, as night 6 did.
- Log the PID, the log path and the estimated end in Handoff.
- Watch only the diagnostics until it ends, never bb/100: illegal actions, engine or solver fallbacks, deal mismatches, and identical session-1 records for every arm.

**4. Prepare a Coach window switch, off by default,** while the study runs. Keep CPU use light.
- Add `POKER_COACH_PROFILE_WINDOW=<hands>`, so advice uses only an opponent's last N saved hands. Unset keeps all hands.
- The memory and disk solve-cache keys must include the window.
- The profile panel's "last 50 / all-time" display must not change. Its note "Advice uses all saved hands" must say "Advice uses the last N saved hands" when the switch is set.
- Tests:
  - the default passes all 192 reference spots unchanged;
  - with the switch, a spot whose opponent changed style gives different advice and is cached separately.
- Do not turn it on.

**5. When the study finishes,** run the pre-written analysis unchanged. Write `autopilot/overnight/memory-study-result-2026-12-04.md` with:
- every comparison with its interval;
- blocks and hands played, and the diagnostics;
- the selection rule's outcome.

If an arm qualifies, write `autopilot/overnight/memory-gate-draft-2026-12-04.md`. It is a draft holdout registration of that arm against `capped_all`, following the strength-gate checklist:
- 8 blocks;
- fresh holdout offsets, to be chosen at registration;
- a cost estimate.

It is not registered or run; the owner decides.

If the study is still running at 06:30, write the partial status instead, with blocks done per arm. Never report partial bb/100 as a result.

**6. Docs.** Update the README "How opponent learning works" section in plain words. Describe tonight's study and its status, and make no claims beyond development data.

## Checks
- **Before launching the study:**
  - full backend suite;
  - `npx.cmd tsc -b`;
  - the Node tests;
  - `npm.cmd run build`.

  Commit the results.
- **At 06:30, final run:**
  - If the study has finished, run the full suite again. If it is still running, run only the focused tests for the files changed tonight, so the study isn't slowed.
  - Run `npm.cmd audit`.
  - Rewrite Status as the morning summary:
    - the study state (finished, or blocks done and estimated end);
    - the selection outcome, if finished;
    - the study PID;
    - what failed;
    - decisions for the owner;
    - exact commands to resume or analyze the study;
    - the branch;
    - the stop time.
  - Commit, and leave the working tree clean. A running detached study is fine.
