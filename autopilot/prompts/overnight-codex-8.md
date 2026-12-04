You are working overnight, unattended, in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

Night 7's development study (`autopilot/overnight/memory-study-result-2026-12-04.md`) found that every arm with less opponent memory beat `capped_all`, today's Coach default, over sessions 2–8:
- `fresh_capped` +66.10 bb/100 [+19.16, +117.67];
- `window_120` +39.52 [+8.62, +75.21].

The predeclared selection rule picked `fresh_capped`. **The owner has chosen to gate `window_120` instead,** for two reasons:
- **It can become a Coach setting.** The Coach has no sessions, so "fresh every session" has no Coach equivalent, while `window_120` maps directly onto `POKER_COACH_PROFILE_WINDOW=120`.
- **It isolates the agent's own memory.** Fresh arms also reset the opponent's notes on the agent, while `window_120` leaves the opponent side as in `capped_all`.

The registration must state this deviation from the selection rule in plain words.

Tonight's goal is to **register and run a holdout strength gate: `window_120` against `capped_all`.** Advice must not change tonight, whatever the result. The owner decides any default.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 5.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Never wait idle for a scheduled step.** Sleep only while the gate runs and no item can be worked on, in steps of at most 10 minutes.
- **Usage limits stopped earlier runs.** So:
  - keep messages and log reads short; read only log tails;
  - commit after every item;
  - **launch the gate as a detached process** (`Start-Process`, as on nights 6 and 7). It must resume from checkpoints, finish every block by itself, and write its own start, progress and exit lines.
- **If you are stopped and the owner types "continue",** do these before anything else:
  - read the Handoff block;
  - check `Get-Date`;
  - check whether the gate process is still running (PID and log tail).

  Never start a second copy of the gate.
- **The gate may take longer than one night.** Night 7's 46,080 hands took 15.8 hours on one worker. Never shorten, retune or stop the gate to finish by 07:00.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/strength-gate/SKILL.md`;
   - `autopilot/prereg-cap-locks.md` and `autopilot/overnight/cap-gate-result-2026-12-02.md` (night 6's registered gate, your template);
   - `autopilot/memory-study-plan-2026-12-04.md` and `autopilot/overnight/memory-study-result-2026-12-04.md`, including the review notes;
   - `backend/simulation/carryover.py`, `cap_gate.py`, `cap_gate_plan.py`, `cap_gate_analysis.py`, `memory_study.py` and `memory_study_analysis.py`;
   - `autopilot/run-cap-gate.ps1` and `autopilot/run-memory-study.ps1`.
2. **Create the branch.** `git status` must be clean on `main` (at 29235df or later), apart from this untracked prompt file. Create the branch `overnight/2026-12-05` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-05.md`:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (branch, gate PID, log path, blocks done, estimated end);
   - one entry per item.

   Commit after every item.

## Rules
- **Data:** set `COACH_DB_PATH` to a copy in %TEMP%. Never touch `backend/data/coach.sqlite` or `%LOCALAPPDATA%\PokerCoach`.
- **Job files live outside OneDrive,** under `%TEMP%\poker-gate-1205\`. Copy only small summaries (under 200 KB) into the repo.
- **Leave alone** `%TEMP%\poker-gate-1202\` and `%TEMP%\poker-study-1204\`. The owner will clean them up.
- **Memory:** use 2 gate workers only if at least 4 GB of physical memory is free when you launch; otherwise use 1. Each worker uses `OPENBLAS_NUM_THREADS=1`. The worker count must not change any result.
- **Holdout seeds are for this registered gate only.**
  - Nothing may touch a holdout deal before the registration commit exists.
  - Holdout offsets already used: below 9,000,000; 9,000,000–9,003,839 (night 6, expert); 9,010,000–9,012,879 (expert family); 9,020,000–9,023,839 (night 6, range expert). Add the two night-6 ranges to the reserved list in code. `cap_gate_plan.RESERVED` lists only the first two.
  - 9,040,000 (expert) and 9,060,000 (range expert) look free. Grep `ROADMAP.md`, `autopilot/`, `DESIGN_OPPONENT_MODEL.md` and `backend/simulation/` before you fix them in the registration.
  - Smoke tests and timing runs use development seeds only. Development offsets from 240000 up look free; grep first.
- **No backend code changes after launch.** Finish and test all code before the registration commit. The gate runs from a frozen worktree, but night 7's merge broke CI because code changed after the last full suite run.
- **Advice must not change.** The 192-spot reference set must still pass with default settings after every commit that touches the Coach or solver. Do not turn on `POKER_COACH_PROFILE_WINDOW`.
- **No "stronger" or "better" claims** beyond what the registered pass rule allows.
- **Failures:** if an item fails twice, log why and move on. A failure in the gate itself is never retried on new seeds. Log it, and resume only from the same frozen schedule and checkpoints.
- **Out of scope:**
  - reading the screen of, or clicking in, third-party poker sites or clients;
  - OCR;
  - real money;
  - poker-site integration.

## Backlog

**1. Build the holdout runner and the analysis, with tests.**
- Reuse night 7's block runner (`memory_study.py` with `run_gate(..., paired_rounds=True)`) so the arms play exactly as in the study. Add night 6's holdout protections from `cap_gate_plan.py`:
  - a committed registration at HEAD of a separate, clean worktree outside OneDrive;
  - frozen offsets that the runner checks against the reserved ranges;
  - refusal to rerun or extend a finished holdout.
- **Arms**, all starting each block with empty profiles and using capped weights in session 1:

  | Arm | Role | Profile history | Weights |
  | --- | --- | --- | --- |
  | `window_120` | candidate | the opponent's last 120 hands, rolling across sessions | capped |
  | `capped_all` | baseline (today's Coach default) | all hands in the block | capped |
  | `fresh_capped` | descriptive control | reset every session | capped |

- **Size:** 8 blocks per opponent (`expert` and `range_expert`), each 8 sessions × 60 hands in each seat orientation, per arm. That is 3 arms × 2 opponents × 8 blocks × 8 sessions × 120 hands = 46,080 played hands. Run block pairs in order (block 1 for both opponents, then block 2, and so on), so a partial run stays balanced.
- **Integrity checks the runner must enforce:**
  - session 1 is identical across all three arms;
  - session 2 is identical between `window_120` and `capped_all`, because the window drops nothing until 120 hands per orientation are stored;
  - zero illegal actions, engine fallbacks, solver fallbacks and deal mismatches.
- **Analysis code:** written before registration and tested on synthetic input. It must reproduce night 6's procedure: block means within each opponent, equal opponent weights, 2,000 paired block-bootstrap resamples, statistics seed 91002.
- **Before registering, run the CI test set:**
  - `pytest -q -p no:cacheprovider -m "not machine_exact"` (about 9 minutes);
  - the 192 reference spots;
  - `npx.cmd tsc -b`;
  - the Node tests;
  - `npm.cmd run build`.

  Commit the results.

**2. Write and commit the registration** as `autopilot/prereg-window-120.md`, following the strength-gate checklist and night 6's layout:
- the frozen source revision; the registration commit adds only this document;
- the arms, opponents, sizes and holdout offsets, plus a JSON manifest the runner checks;
- the deviation: the night-7 rule selected `fresh_capped`; the owner chose `window_120` for the two reasons at the top of this prompt;
- **Primary outcome:** `window_120` minus `capped_all` in bb/100 over sessions 2–8. This matches night 7, even though session 2 contributes exactly zero.
- **Pass rule:**
  - pooled lower bound strictly above 0;
  - both opponents' lower bounds strictly above −60;
  - every arm with zero illegal actions, engine fallbacks, solver fallbacks and deal mismatches;
  - the full schedule verified, plus session-1 and session-2 parity.
- **Descriptive comparisons, outside the pass rule:**
  - `window_120` minus `fresh_capped`;
  - `capped_all` minus `fresh_capped`;
  - every comparison by opponent and by session half (2–4, 5–8).
- **Precision:**
  - estimate the block standard deviation of the primary contrast from night 7's `window_120` blocks (development data);
  - state the planning half-width and the smallest pooled effect detectable at 80% power;
  - say plainly that night 7's +39.52 came from 4 blocks per opponent and five comparisons, so the true effect may be smaller.
- **Cost in hours,** from night 7's measured pace.
- "Do not rerun, extend or retune this holdout after results are available."

**3. Launch the gate.**
- Check memory, then launch detached from a clean worktree at the registration commit under `%TEMP%\poker-gate-1205\worktree`.
- Log the PID, the log path, the worker count and the estimated end in Handoff.
- Watch only the diagnostics until it ends, never bb/100: illegal actions, fallbacks, deal mismatches, and session-1 and session-2 parity.

**4. While the gate runs (docs only, keep CPU light):**
- Write `autopilot/overnight/window-default-checklist-2026-12-05.md`. It lists exactly what the owner would change if the gate passes and they choose to make a 120-hand window the Coach default:
  - the setting;
  - the reference spots to re-record;
  - tests that assume all-hands profiles;
  - the README text;
  - the opt-out.

  Do not make any of these changes.
- Write `autopilot/overnight/memory-followup-plan-2026-12-05.md`, a development-only plan, not run tonight. It should cover:
  - shorter windows (for example 60 hands);
  - an arm that resets only the agent's read each session while the opponent's read of the agent carries over, to separate the two effects mixed in `fresh_capped`;
  - its size and cost.

**5. When the gate finishes,** run the registered analysis unchanged. Write `autopilot/overnight/window-gate-result-2026-12-05.md` with:
- PASS or FAIL by the registered rule;
- every comparison with its interval;
- blocks and hands played, and the diagnostics.

Copy the summary JSON to `benchmark-results/phase-5/` and force-add it. Do not change any default.

If the gate is still running at 06:30, write the partial status instead, with blocks done per arm. Never report partial bb/100.

**6. Docs.** Update the README "How opponent learning works" section in plain words: the gate, its status or result, and that the Coach default is unchanged.

## Checks
- **At 06:30, final run:**
  - If backend code changed after the pre-registration suite, which it must not, run the full CI set again and log why.
  - Otherwise run only the focused tests for tonight's files, so the gate isn't slowed.
  - Run `npm.cmd audit`.
  - Rewrite Status as the morning summary:
    - the gate state (finished with PASS or FAIL, or blocks done and estimated end);
    - the gate PID;
    - what failed;
    - decisions for the owner;
    - exact commands to resume or analyze the gate;
    - the branch;
    - the stop time.
  - Commit, and leave the working tree clean. A running detached gate is fine.
