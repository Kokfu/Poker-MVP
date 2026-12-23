# Task: measure the Coach's "gain over GTO"

You are working in the `poker-analyzer-mvp` repository, which was just copied to this PC from another one. You have no earlier chat to refer to, so everything you need is here or in the repository.

## Goal

Answer one question with evidence: **does the player analysis win more than the plain GTO-style solver, against opponents with realistic mistakes?**

Deliver:

1. A small set of test opponents with known, human-like mistakes.
2. A paired test of the Coach's current strategy against plain `solver`, on identical deals.
3. A short report with the answer, including "no" or "not proven" if that is the result.

This task measures the current strategy. Do not change or tune it.

## What is already known

- `solver` is the GTO-style baseline: preflop charts plus a real-time solve of each postflop street. It is an approximation, not true GTO.
- `solver_adaptive` is `solver` plus opponent reads. Observed frequencies partly lock the opponent's play in the solve (`backend/solver/exploit.py`).
- The Coach uses `solver_adaptive` with `lock_weighting = "capped"` (`backend/coach/service.py`). Simulations default to `"confidence"`, so a plain `solver_adaptive` run does **not** measure the Coach's strategy.
- The two were compared against the same opponents only once, in September, with 16 sessions of 60 hands and an older version. Differences (adaptive minus solver, bb/100): aggressive +417, equity +200, tight +32, expert +3, range_expert -28, random -131. By a rough estimate only `aggressive` was clearly more than luck.
- Already tested and not adopted: deviation-gated locks, bet-size reads, shorter memory windows. Do not revisit them here.

## Rules

- Read `AGENTS.md`, `.claude/skills/strength-gate/SKILL.md` and `.claude/skills/poker-regression/SKILL.md` first. The Windows path in `AGENTS.md` is the old PC's. Use the current folder.
- Create branch `research/gain-over-gto` from `main`. You may commit to that branch. Do not push, merge, tag or delete branches.
- An untracked `autopilot/prompts/gain-over-gto.md` (this file) is expected. Commit it on the branch. If anything else is uncommitted, stop and tell me.
- Leave existing bots, defaults, schemas and Coach behaviour unchanged. Existing runs must give identical results.
- Do not open or change `backend/data/coach.sqlite`. It holds my real hands.
- Everything stays in the local simulator. No poker sites, screen reading or automation of real games.
- Report results exactly, including failures. Never re-run a holdout for a better number.

## Step 1: Set up this PC

1. Check that the repository is outside OneDrive. If it isn't, stop and tell me.
2. Run `git status` and `git fsck`. If `git worktree list` shows folders that don't exist here, run `git worktree prune`.
3. From `backend`, create a fresh environment with Python 3.11: `py -3.11 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. If Python 3.11 is missing, stop and tell me.
4. Run the regular test set in the background: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -m "not machine_exact"`. Record the pass count and time.
5. If tests fail, find out whether the cause is this PC (missing tool, different CPU, path) or the code. Fix setup problems. Do not edit code to make a test pass.

Results can differ slightly between CPUs. Compare the two strategies only on this PC, and never pair new results with old ones.

## Step 2: Build the test opponents

Add them in a new module and register them in `OPT_IN_BOTS` in `backend/simulation/bots.py`. Do **not** add them to `BOT_TYPES`, because that would change default tournaments and the app.

Base them on `ExpertRuleBot`, so they play sensibly apart from one main mistake:

| Name | Mistake |
|---|---|
| `leak_station` | Calls with many hands it should fold, on every street |
| `leak_overfold` | Folds too many medium hands to turn and river bets |
| `leak_overbluff` | Bets too many weak hands when checked to |
| `leak_honest` | Raises postflop only with very strong hands, and never bluffs |
| `leak_nit` | Folds too much preflop, especially to raises and 3-bets |
| `leak_limper` | Limps and calls too much preflop, and rarely raises |

Requirements:

- Mistakes are moderate, like a real casual player, not constant. Use a named rate for each, with a **development** and a **holdout** setting that differ. Choose both before running any strength test.
- They see only their own cards and public information. Randomness is seeded and separate from the deck.
- Actions are always legal and runs are repeatable.
- Tests prove that each mistake exists: compare the bot's measured frequencies with `expert` on the same deals. Also test legality, repeatability and that `BOT_TYPES` is unchanged.

`simulation/diagnostic_bots.py` has extreme examples. They are too simple for this test.

## Step 3: Build the paired test

- **Arm A:** `solver`, with no opponent reads.
- **Arm B:** `solver_adaptive` with capped locks. `CarryoverResearch(cap=True)` in `backend/simulation/carryover.py` already sets this for the strategy side.
- Both arms play the same opponent, seeds, cards and seats. Everything else is equal.
- Session length: 200 hands per seat orientation, starting with an empty profile. The older 60-hand sessions give reads little time to form.
- Opponents: the six `leak_*` bots, plus `expert` and `range_expert` as sensible controls.
- Reuse `backend/simulation/duplicate_evaluation.py`. `cap_gate.py` is a good example of resumable blocks.
- Save each completed session, so a stopped run resumes without repeating or losing work. Write results to `benchmark-results/gain-over-gto/`.
- Record net chips per hand, so gain can also be reported for hands 1-50, 51-100 and 101-200.
- Statistic: B minus A per session, in bb/100, with a 95% bootstrap interval over sessions (2,000 resamples, seed 91,002).
- Verify with tests that both arms receive the same deals, that arm B really uses capped locks, and that arm A receives no reads.

## Step 4: Development pilot

- Use the development seed set, starting at offset 4,000,000, and the development mistake settings. First search the repository for that range and choose another if it was used.
- Run a small pilot. Check for illegal actions, fallbacks and deal mismatches. Measure hands per hour and the spread of the paired differences.
- Choose the number of parallel workers from free memory and CPU cores. Leave at least 2 GB of memory and two cores free. Set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1`.
- The pilot may reveal bugs in the test or in the new opponents. It must not be used to tune the strategy.

## Step 5: Register the holdout test

Write `autopilot/prereg-gain-over-gto.md` and commit it **before** any holdout data exists. Include:

- the exact commit, arms, opponents, mistake settings, seeds, sessions, hands and expected hours;
- holdout seed set starting at offset 20,000,000, after checking that the range is unused (see `RESERVED` in `backend/simulation/cap_gate_plan.py` and search the docs). Give each opponent its own range;
- the number of sessions: as many as fit in about 10 hours on this PC, with at least 12 per opponent. If 12 don't fit, stop and ask me;
- the smallest difference the test can reliably detect, estimated from the pilot.

Use these decision rules:

- **Primary:** the pooled B minus A difference over the six `leak_*` bots, each weighted equally. "Beats GTO-style play against leaky opponents" requires the lower bound to be above 0. An upper bound below 0 means it is worse. Anything else is "not proven".
- **Safety:** the pooled difference over `expert` and `range_expert`. "No meaningful harm" requires the lower bound to be above -25 bb/100. An upper bound below -25 means harm. Anything else is "not proven".
- The test is valid only with 0 illegal actions, 0 fallbacks and 0 deal mismatches.
- Results per opponent and per hand range are descriptive. They don't decide the verdict.

## Step 6: Run it once

- Run in the background with a log. Do not look at win rates until it has finished. Checking progress, errors and memory is fine.
- If it stops, resume it. If a bug makes the data invalid, report that and use a new unused range only after committing the reason.

## Step 7: Report

Write `autopilot/reports/gain-over-gto.md`, starting with the answer in plain words. Then include:

- the primary and safety verdicts with intervals;
- one table: opponent, `solver` bb/100, Coach version bb/100, difference, interval;
- the gain by hands 1-50, 51-100 and 101-200, to show how quickly reads start to pay;
- which mistakes the Coach exploits well and which it misses;
- what the test can't show. For example, simulated mistakes are not real players, and the test is heads-up only;
- one recommended next step. The main candidate is starting reads from a typical player type instead of near 50%. Say whether the hands 1-50 results support it.

Add a short entry to `ROADMAP.md`. Then run the full regular test set again, compare it with step 1, commit, and give me a short summary in simple English.

Work through all the steps without waiting for me, except where this prompt says to stop.
