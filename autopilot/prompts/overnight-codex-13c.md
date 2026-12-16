You are chat **13c** of three overnight chats. You work unattended. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** `main` is at d8a16f1. Everything that plays poker in this project is heads-up: the `HandEngine`, the simulator, the practice table and the solver. The owner mostly plays 6-max online.

`DESIGN_MULTIWAY_ENGINE.md` is a written design for a separate no-limit engine for 3 to 6 seats. It covers:
- side pots and settlement under the Poker TDA rules;
- seat-scoped observations;
- a practice table with one human and 2-5 bots;
- an offline seat-rotation evaluation.

None of it is built.

**Your goal:** build it, in the design's acceptance order, as far as the night allows. Correctness comes before reach: every step must be fully tested before the next begins.

This is the night's largest task. Chat 13a is working on multiway Coach advice in parallel; don't touch its files or depend on its work.

**Your branch, folder and prompt file:** `overnight/2026-12-12-engine`, `%TEMP%\poker-1212-engine\`, `overnight-codex-13c.md`.

**Read these too:**
- `DESIGN_MULTIWAY_ENGINE.md`, end to end; it is your spec;
- `ARCHITECTURE.md`, `SIMULATION.md` and `SECURITY.md`;
- the heads-up `HandEngine` (`backend/simulation/engine.py`) and `Action` (`backend/simulation/actions.py`);
- the card evaluator `EVALUATOR` in `backend/poker_analyzer.py`;
- `multiway_equity` in `backend/poker_analyzer.py`;
- `backend/practice_table.py` and `frontend/src/PracticeTable.tsx` (patterns only);
- `frontend/src/App.tsx`.

**Files you own:**
- new: the package `backend/multiway_engine/`, test files `backend/test_multiway_engine_*.py`, `backend/multiway_practice.py`, `frontend/src/MultiwayPractice.tsx`, `frontend/src/multiway-practice.css`, a new doc `MULTIWAY_ENGINE.md`, frontend tests `frontend/test/multiway-practice*.test.mjs`, and your results and job files;
- edits:
  - in `backend/main.py`, one import line and one `app.include_router(...)` line next to the existing routers, and nothing else;
  - in `frontend/src/App.tsx`, the tab list and the tab switch, to add one tab;
  - the `Tab` type in `App.tsx`.
- Don't edit `README.md`, `ROADMAP.md`, `index.css`, `practice_table.py`, `PracticeTable.tsx` or any heads-up engine, bot or solver file. Put the README text you want in your results file, and the owner's reviewer adds it.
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
- **Heads-up stays untouched.** `HandEngine`, the heads-up practice table, the simulator, the Coach and every accepted heads-up schema keep their code and behaviour. Reuse `Action` and the card evaluator by import only.
- **New schema:** multiway histories use a new versioned schema, `multiway-history 1.0`, kept separate from the heads-up history 1.0. Never read a heads-up history as a multiway one.
- **Rules source:** the design's betting and settlement rules, with its worked examples as tests.
  - Where the design is silent, follow the Poker TDA rules it cites. Log every such choice in `MULTIWAY_ENGINE.md` under "Rule choices".
  - No antes, straddles or rake.
- **Randomness:** deck, policy and statistics streams are separate and seeded, as the design says.
- **Privacy:** a seat's observation never contains another seat's hole cards before a legitimate showdown reveal. Histories never contain future board cards, deck order or burn cards. Test this for every seat and street.
- **Heavy jobs:** long trace sweeps and the evaluation runs (E5) are heavy jobs. Plan them to finish before 21:45, or start them after 02:30. You do no latency timing.
- **No strength claims.** E5 reports diagnostics for baseline bots; it is not a gate.

## Backlog
Follow the design's "Implementation and acceptance order". Commit after each step, with its tests passing.

**1. Plan.** Write and commit `MULTIWAY_ENGINE.md`'s first version: the module layout, the public API (state, observation, legal actions, apply, settle) and the test list for each step below.

**E1. Transition model** (design step 1).
- **State:**
  - seats in order around the button, with fixed seats and positive integer stacks;
  - blinds and button movement;
  - preflop action starting left of the big blind, postflop starting at the first eligible seat left of the button;
  - a hand that drops to two contenders keeps its original positions.
- **Legal actions:** total-on-this-street targets, checked against the current actor only, with a revision number.
- **Tests:** deterministic scripted hands for every table size from 3 to 6, covering blind order, skipped seats, turn order and legal bounds.

**E2. Betting edge cases** (design step 2).
- **Short all-ins:** one and several, and exact and short calls.
- **Reopening:** at different last-action levels, including the design's 100/150/200 and 100/150/190 examples exactly.
- **Short blind:** a blind that cannot be posted in full.
- **Random traces:** generate legal traces over short stacks with at least 20,000 seeded hands across the table sizes, as a background job if it runs long. Require that:
  - every advertised action is executable;
  - every transition conserves chips (stacks plus committed);
  - no hand stalls.

**E3. Pot layers and settlement** (design step 3).
- **What to cover:**
  - layers from every seat's contribution, folded seats included;
  - eligibility, refunds of unmatched layers, ties, and odd chips clockwise from left of the button;
  - one-survivor folds and automatic runouts.
- **The design's example:** 500/300/100/300 with seat 4 folded gives a main pot of 400, a side pot of 600 and 200 refunded. Make it a test.
- **Reference check:** write a separate, deliberately simple reference settlement function in the tests. Compare it with the engine on at least 50,000 random settled hands. Repeated seeds must give identical traces.
- **Net results:** must sum to zero.

**E4. Observations, privacy and history** (design step 4, first half).
- Seat-scoped observations, with the actor's cards only.
- A privacy test for every seat and every street.
- The `multiway-history 1.0` writer and reader, with before/after accounting snapshots and pot-layer awards.
- Stepping backward through a history must not keep cards first shown later.

**E5. Baseline bots and seat-rotation evaluation** (design step 5).
- **Bots,** written against the multiway observation: legal-random, tight, and equity.
  - The equity bot uses `multiway_equity` against the live opponents and pot odds, with a modest iteration count so evaluation stays fast.
- **Evaluation CLI:** `python -m multiway_engine.evaluate`.
  - Fix complete deal schedules, and rotate the candidate through every seat against a fixed roster.
  - Keep the random streams independent.
  - Report legality, fallbacks, chip conservation and deal integrity before any win rates, as a JSON report of a new report type.
  - Support `--resume`.
- **Run it** for 3-, 4- and 6-seat tables, with each baseline as the candidate, at least 10,000 hands per configuration, as a background heavy job. Report bb/100 per seat position and overall, with 95% intervals.
  - Diagnostics only, so use seeds from the development range 0-199,999.

**E6. Practice adapter and UI** (design step 4, second half). Only once E1-E5 pass.
- **Backend:** `backend/multiway_practice.py` is a router under `/api/practice/multiway/`.
  - It follows `practice_table.py`'s patterns (seat capability token, turn revision, timer, rate limits) without changing that file.
  - Settings: one human, 2-5 bots, and the table size.
  - Showdown reveals follow the design's reveal rule.
  - Expired turns check if possible, otherwise fold, through the same validator as submitted actions.
  - Two concurrent tables have independent deadlines; test it.
  - Hands are saved in a separate multiway history store (a new SQLite file next to the Coach database, or the scratch path in tests), never in the Coach's heads-up store.
- **Frontend:** `MultiwayPractice.tsx` and `multiway-practice.css` form a new "6-max practice" tab with:
  - the seats around a table, showing stacks, bets, the button and whose turn it is;
  - your cards, and the pot with any side pots;
  - buttons for fold, check/call, bet/raise with an amount, and all-in, plus the same F/C/B/A keys as the heads-up table;
  - a hand-result panel;
  - a layout that works at 360 pixels wide.
- **Checks:**
  - Node tests for any pure helpers;
  - the frontend checks;
  - an API-level test that plays complete hands through the router.

**E7. If time remains:**
- **More checks:** deepen the random-trace and settlement sweeps, and add a cross-check of showdown winners against `multiway_equity`'s evaluator on fixed boards.
- **Handoff:** write a short section in `MULTIWAY_ENGINE.md` on how the Coach could later review multiway practice hands: per-seat ranges and pot eligibility. Report only, no Coach changes.

**8. Results.** Write `autopilot/overnight/multiway-engine-result-2026-12-12.md` with:
- each step's status and test counts;
- the trace and settlement sweep sizes;
- E5's diagnostic table;
- screenshots described in words (no image files needed);
- the README paragraph you propose for the new tab;
- what is left.
