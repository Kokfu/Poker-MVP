You are working unattended in C:\Users\kokfu\OneDrive\Documents\Poker\poker-analyzer-mvp. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** Night 8's registered holdout gate (`autopilot/overnight/window-gate-result-2026-12-05.md`) **failed**:
- `window_120` minus `capped_all` scored +19.55 bb/100 [−8.83, +50.31].
- The descriptive `capped_all` minus `fresh_capped` came out only −8.07 [−44.64, +28.86].
- Night 7's development study had reported +39.52 and −66.10 for the same two comparisons.

So most of night 7's "less memory is better" gap did not replicate on fresh deals. Four-block development studies with several arms clearly overstate effects. The Coach default stays `capped_all`.

**Tonight's goal** is the development-only follow-up in `autopilot/overnight/memory-followup-plan-2026-12-05.md`. It splits "fresh every session" into its two parts:
- the agent forgetting its read of the opponent;
- the opponent bot forgetting its read of the agent.

It also tries a 60-hand window. The question it answers is whether any opponent-memory gain is left that the Coach could use, or whether memory tuning should stop here. Advice must not change.

## Rule 1: the clock decides when you stop
- **Work until 07:00 MYT on December 6.** Finishing the backlog is not a reason to stop. Check `Get-Date` before you end a turn. Before 06:30, you are not finished.
- **Launch the study as a detached process,** as `autopilot/run-memory-study.ps1` does. It must resume from checkpoints, finish every block by itself, and write its own start, progress and exit lines.
- **Waiting:** never wait idle for a scheduled step. Foreground sleep is not available, so wait with a background watcher that checks at most every 10 minutes. It should wake you when the study exits, when an integrity or diagnostic error appears, when the process disappears, or at 06:30.
- **Keep it short:** keep messages and log reads short, and read only log tails. Commit after every item.
- **If you are stopped and the owner types "continue",** read the Handoff block first. Then check `Get-Date` and whether the study process is still running. Never start a second copy.
- **The study may run past 07:00.** Never shorten, retune or stop it to finish on time.

## Setup
1. **Read these first:**
   - AGENTS.md;
   - `.claude/skills/strength-gate/SKILL.md`;
   - the follow-up plan named above;
   - `autopilot/memory-study-plan-2026-12-04.md`;
   - `autopilot/overnight/memory-study-result-2026-12-04.md`;
   - `autopilot/overnight/window-gate-result-2026-12-05.md`;
   - `backend/simulation/carryover.py`, `memory_study.py`, `memory_study_analysis.py`, `cap_gate.py`, `cap_gate_plan.py` and `window_gate.py`;
   - `autopilot/run-memory-study.ps1`.
2. **Create the branch.** `git status` must be clean on `main` (at b6d89a8 or later), apart from this untracked prompt file. Create `overnight/2026-12-06` from `main`.
   - I authorize commits on that branch only.
   - Never push, merge, tag, delete branches or touch `main`.
   - First commit: this prompt file.
3. **Set up the log.** Use `autopilot/overnight/progress-2026-12-06.md`:
   - a 5-line "Status" block;
   - a 5-line "Handoff" block (branch, study PID, log path, blocks done, estimated end);
   - one entry per item.

## Rules
- **Data:** set `COACH_DB_PATH` to a copy in %TEMP%. Never touch `backend/data/coach.sqlite` or `%LOCALAPPDATA%\PokerCoach`.
- **Job files** live under `%TEMP%\poker-study-1206\`. Copy only small summaries (under 200 KB) into the repo.
- **Leave alone** `%TEMP%\poker-gate-1202\`, `%TEMP%\poker-study-1204\` and `%TEMP%\poker-gate-1205\`.
- **Memory:** use 2 workers only if at least 4 GB of physical memory is free at launch; otherwise use 1. Each worker uses `OPENBLAS_NUM_THREADS=1`.
- **No holdout seeds.** Use development seeds only.
  - The plan suggests offsets 250,000 (expert) and 252,000 (range expert).
  - Grep `ROADMAP.md`, `autopilot/`, `DESIGN_OPPONENT_MODEL.md` and `backend/simulation/` first. Night 8's tests used 240,000, 242,000 and 244,000.
  - The runner must check that block ranges don't overlap.
- **No backend code changes after launch.** Before the plan commit, run the full CI set: `pytest -q -p no:cacheprovider -m "not machine_exact"`. Night 7 broke CI by changing code after its last full run.
- **Advice must not change.** The 192 reference spots must pass with default settings. New flags stay off by default.
- **No "stronger" or "better" claims.** This is a development study. It only decides whether a later registered gate is worth running.
- **Failures:** if an item fails twice, log why and move on.
- **Out of scope:** reading the screen of, or clicking in, third-party poker sites or clients; OCR; real money; poker-site integration.

## Backlog

**1. Add the two reset flags** to `CarryoverResearch`, off by default, with tests:
- `agent_reset` clears only the solver agent's per-orientation read of the opponent at each session start;
- `opponent_reset` clears only the opponent bot's read of the agent.

Both arms need a profile directory, so the side that carries over is checkpointed. The checkpoint header must record the flags, so a resume can't mix arms.

Tests on a fake player must show that:
- each flag resets exactly one side;
- with both flags set, play matches `fresh_capped`;
- with both off, play matches `capped_all`.

Also add `window=60`; it already works through `CarryoverResearch(window=60)`.

**2. Write the plan and the analysis.**
- **Arms:** all use capped weights in every session. Drop `window_120`, as the plan allows, since it was just gated.

  | Arm | Agent's read | Opponent's read |
  | --- | --- | --- |
  | `capped_all` (baseline) | carries over | carries over |
  | `fresh_capped` | reset each session | reset each session |
  | `agent_reset` | reset each session | carries over |
  | `opponent_reset` | carries over | reset each session |
  | `window_60` | last 60 hands per orientation | carries over |

- **Size:** 4 blocks per opponent (`expert`, `range_expert`), 8 sessions × 60 hands per seat orientation, per arm. That is 5 × 2 × 4 × 8 × 120 = 38,400 played hands, about 13 hours on one worker at night 7's pace. Run block pairs in order (block 1 for both opponents, then block 2, and so on).
- **Parity checks:** session 1 must be identical across all arms. Check whether `agent_reset` and `opponent_reset` must also match each other or the baseline in session 1, and enforce exactly what follows from the code.
- **Commit `autopilot/memory-followup-plan-2026-12-06.md` before launch.** It fixes the analysis in advance:
  - **Procedure:** as on nights 7 and 8. Block means within each opponent, equal opponent weights, 2,000 paired block-bootstrap resamples, statistics seed 91002. Sessions 2–8, plus the halves 2–4 and 5–8.
  - **Report:**
    - every arm minus `capped_all`;
    - the 2 × 2 effects: agent side = mean of (`agent_reset` − `capped_all`) and (`fresh_capped` − `opponent_reset`); opponent side = mean of (`opponent_reset` − `capped_all`) and (`fresh_capped` − `agent_reset`); and their interaction;
    - `window_60` minus `capped_all`.
  - **Decision rule (written now):** recommend a holdout gate only if, at the same time:
    - the agent-side effect's pooled lower bound is above 0;
    - its point estimate is at least 30 bb/100;
    - neither opponent's point estimate is below −30.

    Otherwise recommend "stop tuning opponent memory; keep `capped_all`". Say plainly why the bar is this high: night 7's estimates roughly halved or vanished on holdout.
- **Write the analysis code before launch** and test it on synthetic input.
- **Before the plan commit:** run the full CI set, the 192 reference spots, `npx.cmd tsc -b`, the Node tests and `npm.cmd run build`.

**3. Launch** detached from a clean worktree at the plan commit, under `%TEMP%\poker-study-1206\worktree`.
- Log the PID, the log path, the worker count and the estimated end in Handoff.
- Watch only diagnostics, never bb/100: illegal actions, fallbacks, deal mismatches and parity.

**4. When the study finishes,** run the frozen analysis unchanged. Write `autopilot/overnight/memory-followup-result-2026-12-06.md` with:
- every comparison and its interval;
- blocks, hands and diagnostics;
- the decision rule's outcome;
- a short side-by-side of night 7's estimates, night 8's holdout and tonight's, for the comparisons they share.

If it is still running at 06:30, write the partial status instead. Never report partial bb/100.

**5. Docs.** Add a plain-words paragraph to the README "How opponent learning works" section. Cover night 8's failed gate (if missing) and tonight's study and its status. Make no claims beyond development data.

## Checks at 06:30
- Run focused tests for tonight's files and `npm.cmd audit`.
- Rerun the full CI set only if backend code changed after the plan commit (it must not); log why if so.
- Rewrite Status as the morning summary:
  - study state and PID;
  - decision outcome if finished;
  - what failed;
  - decisions for the owner;
  - exact resume and analyze commands;
  - branch;
  - stop time.
- Commit, and leave the working tree clean. A running detached study is fine.
