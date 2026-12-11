You are chat **13a** of three overnight chats. You work unattended. Nobody will answer until morning, so never stop to ask. When you need a decision, take the safe default, log it under "Decisions for the owner" and continue.

**Where things stand.** `main` is at d8a16f1 (night 12 merged). The heads-up Coach is settled. With 2 or more opponents, though, the Coach compares hero's hand with random hands (`backend/coach/multiway.py`). That overstates hero's equity, because players who stay in a pot usually hold better than random. The owner mostly plays 6-max online, so this is the Coach's weakest part.

An opt-in version, `POKER_COACH_MULTIWAY_RANGES=1`, reweights each opponent's range from the actions entered for that seat. It has never been checked for accuracy.

**Your goal:** measure whether range-aware multiway advice makes better call-or-fold decisions, under a rule written before any holdout data. Make it the default only if it passes.
- Chat 13c is building a 3-6 seat table engine in parallel. Don't depend on it or touch its files.

**Your branch, folder and prompt file:** `overnight/2026-12-12-multiway`, `%TEMP%\poker-1212-multiway\`, `overnight-codex-13a.md`.

**Read these too:**
- `backend/coach/multiway.py`;
- `backend/simulation/range_intelligence.py` (`PublicRangeTracker`, `heuristic_preflop_range`);
- `multiway_equity` in `backend/poker_analyzer.py`;
- `backend/test_coach_multiway.py`, `frontend/src/CoachMultiway.tsx`, and the multiway endpoints in `backend/main.py`;
- `autopilot/overnight/time_coach_multiway.py` and the multiway sections of `autopilot/overnight/coach-latency.md`.

**Files you own:**
- `backend/coach/multiway.py`;
- `backend/test_coach_multiway.py`, plus new `backend/test_coach_multiway_*.py` files;
- the multiway request and settings code in `backend/main.py`, and nothing else in that file;
- `frontend/src/CoachMultiway.tsx`;
- additions at the end of `frontend/src/index.css`;
- in `README.md`, the multiway paragraphs in "Timed practice table" (the "Opponent actions" text) and the first "Limitations" bullet (multiway);
- a new dated section at the end of `ROADMAP.md`;
- new files: `autopilot/overnight/multiway_calibration.py`, `autopilot/prereg-multiway-ranges.md`, and your results and job files.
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
- **Decision thresholds:** the multiway fold margin, the +10-point raise margin and the bet rule stay as they are. Only the opponent ranges may change.
- **No change without a setting:** when no opponent actions are entered and the implicit range (M1) is off, the answer must stay byte-identical to `main` for the same seed. Add a test for that.
- **Holdout discipline:**
  - Calibration seeds 0-49,999 are for development.
  - Seeds 13,000,000-13,099,999 are the holdout. Use them once, in M3, after the registration (item 1) and the frozen dev choices (M2) are committed.
  - Never look at holdout results before then, and never re-run the holdout to get a different answer.
- **Calibration runs** are heavy jobs. Plan them to finish before 21:45, or start them after 02:30.

## Backlog

**1. Registration.** Before any calibration data, write and commit `autopilot/prereg-multiway-ranges.md`, holding M3's arms, measures, seeds and decision rule below, word for word.

The policy families and the implicit range are chosen on dev seeds (M2). Their frozen definitions are appended to the registration, with the commit hash, before M3 runs.

**M1. Implicit range, behind its own setting.** Add `POKER_COACH_MULTIWAY_IMPLICIT=1`, off by default.
- On the flop, turn or river, an opponent with no entered actions is assumed to hold a hand that would have continued preflop, instead of a random hand. Hero has to enter nothing more.
- Build it from the product's existing range model (for example `heuristic_preflop_range` with a preflop call), not from the calibration driver's policies.
- Preflop answers do not change.
- Tests:
  - the setting off gives byte-identical answers;
  - the setting on narrows postflop ranges (fewer effective combos);
  - entered actions still apply on top of it;
  - the settings endpoint reports both settings.

**M2. The calibration driver** (research only: `autopilot/overnight/multiway_calibration.py`; nothing under `backend/` imports it).
- **Spots:**
  - 2-6 opponents, weighted toward 2-3;
  - blinds 1/2 and 100 bb stacks;
  - a decision street drawn evenly from preflop, flop, turn and river.
- **Opponent policies:** each opponent follows a policy family that acts on its own hole cards and public cards. Hero checks or calls to reach the decision point. Record every opponent action as the API's public actions (street, seat, action, pot fraction), at most 32.
- **Policy families.** At least these four, using the driver's own hand-strength measure (for example a preflop ranking plus `EVALUATOR.category` and draws), never `range_intelligence`'s likelihoods:
  - tight (about 15% of hands preflop; continues with strong made hands and draws);
  - loose-passive (about 50% preflop; calls with any pair or draw, rarely raises);
  - aggressive (about 35% preflop; bets and raises often, including some bluffs);
  - card-blind (actions drawn with fixed odds whatever the cards; reads should not help here, so it measures harm).
  - Tables mix families: each opponent's family is drawn at random.
- **Truth:** hero's equity against the opponents' actual hole cards.
  - Enumerate the remaining board where that is cheap.
  - Otherwise use a seeded Monte Carlo with at least 200,000 draws, on a stream separate from the advice's stream.
  - Report the truth's own error bound.
- **Arms**, the same spot and advice seed in every arm:
  - **A** today's default (random hands, no actions);
  - **B** entered actions (`POKER_COACH_MULTIWAY_RANGES=1`, every opponent action given);
  - **C** implicit only (M1 on, no actions given);
  - **D** B and C together.
- **Measures:**
  - **Primary:** facing a bet, the decision is fold or continue (call and raise both continue). The correct choice is to continue when the true equity is at least the required equity. A wrong choice costs regret of |true equity x (pot + to call) - to call|, in big blinds. The primary measure is the mean regret per facing-a-bet spot.
  - **Secondary:** mean absolute equity error in points, over all spots, and the decision error rate.
  - **Descriptive only:** when there is nothing to call, how often bet and check agree with the true equity.
- **Dev runs:** use seeds 0-49,999 only, with as many spots as you like.
  - Use them to debug, size the holdout (target at least 6,000 facing-a-bet spots per arm) and choose the implicit range's details.
  - Freeze the families and the implicit range, commit, and append their definitions to the registration.
  - Also save one dev-run table per family and opponent count. If the dev results show a clear, fixable flaw in B's range update (for example a street-order bug), you may fix it before freezing, with a test. Log the fix and the dev numbers before and after.

**M3. The holdout, once.** Run every arm on seeds from 13,000,000 in a background job. Apply the registered rule:
- **Sequence:**
  - Test D against A first.
  - If D fails, test B against A and C against A, with Holm's correction at 0.05.
- **An arm passes only if all of these hold:**
  - the paired mean regret difference (arm minus A) has a 95% paired bootstrap interval (10,000 resamples, seeded) entirely below 0;
  - in each policy family, the arm's mean regret is no more than 10% above A's;
  - in M4, its latency passes.
- **Defaults if it passes:**
  - If D passes, both settings become on by default.
  - If only B passes, `POKER_COACH_MULTIWAY_RANGES` becomes on by default.
  - If only C passes, `POKER_COACH_MULTIWAY_IMPLICIT` becomes on by default.
  - A setting set to `=0` turns either off.
- **If nothing passes,** the defaults stay as they are, and the result is reported as it is.
- **Also report, descriptively:** results by opponent count (2-6), street and family, and how many spots would change from today's action.
- **If a default changes:**
  - Update the advice note text in `multiway.py` so it says what the estimate now assumes.
  - The "Opponent actions" panel then shows by default. Keep it collapsed until opened, so typing actions stays optional, and make it usable on a 360-pixel-wide phone screen.
  - Run the frontend checks.
  - Update your README paragraphs in plain words.

**M4. Multiway latency** (your timing slot is 01:00-02:30, with `timing.lock`). Run `time_coach_multiway.py` for 2, 3 and 5 opponents with typical histories, plus the `--max-history` check, on `main` (a `git archive` copy) and on the branch with the new defaults.
- **Limits:** typical-history p95 at most 1.5 s for 2 and 3 opponents (the existing target), and no worse than `main` by more than 10% for 5 opponents.
- **If it fails,** the default from M3 is reverted, and both results are reported.
- **If no default changed,** time the arms that came closest anyway, for the record.

**M5. If time remains:** write a short study of where multiway advice still goes wrong, from the holdout's largest-regret spots (by family, street and hand type). Close it with plain-language recommendations for the next multiway step, for example position-aware preflop ranges, or reads per opponent seat from saved hands.

**6. Results.** Write `autopilot/overnight/multiway-result-2026-12-12.md` with:
- M3's table per arm, family, opponent count and street (regret, equity error, decision error rate);
- the rule's outcome and which defaults changed;
- M4's latency;
- M5's study;
- the plain caveat that the opponents are synthetic: this is decision quality against the driver's policies, not a strength claim.

Add a short dated section at the end of `ROADMAP.md`.
