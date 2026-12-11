# Multiway engine overnight results

## Progress through the first evaluation checkpoint

| Item | Status | Evidence |
| --- | --- | --- |
| Plan | Committed | `0522707` |
| E1 | Passed | 15 tests covering every button at 3–6 seats, turn order, skipped seats and target bounds |
| E2 | Passed | 26 cumulative tests and 20,000 short-stack traces across 3–6 seats |
| E3 | Passed | 34 cumulative tests, 50,000 reference comparisons and 512 repeated traces |
| E4 | Passed | 47 cumulative tests and 13 focused history and privacy tests |
| E5 | Passed | 62 cumulative tests, nine configurations, 90012 hands and zero fallbacks |
| E6 | Passed | 19 targeted backend tests, 18 frontend tests, TypeScript, Vite build and two browser hands |
| E7 | Passed | 23 tests in 72.07 s. 40,000 betting traces, 100,000 reference settlements, 1,024 trace repeats and four fixed-board payout comparisons. |

Full backend CI passed after the final backend change with 1,348 passed, 5 deselected, and 8 warnings in 717.05 s. An early December 12 run matched all 192 heads-up reference fingerprints exactly. [Reference summary](jobs/dec12-13c-reference-early.txt) [CI summary](jobs/dec12-13c-ci.txt)
## Browser verification

At a 360-pixel viewport the six chairs surrounded the felt. The board,
pot, dealer badge, active-seat outline, hole cards and action buttons
fit inside the page. Pressing C called and A went all-in. The settled
hand showed the board, surviving opponents’ cards, separate pot awards
and the human net result. Next hand cleared the prior cards. Entering
125 and pressing B committed a 125-chip raise, then F folded and the
result recorded a 125-chip loss. The browser reported zero console errors.

## Evaluation matrix

Every cell requests a minimum of 10,000 played hands with seed 1212.
The evaluator rounds up to complete seat rotations.

| Seats | Candidate | Hands | Overall bb/100 | 95% interval |
| --- | --- | ---: | ---: | --- |
| 3 | legal-random | 10002 | -36.4577 | -89.1224 to 12.2428 |
| 3 | tight | 10002 | 27.8744 | 6.9385 to 47.8597 |
| 3 | equity | 10002 | 234.5231 | 186.6011 to 282.9044 |
| 4 | legal-random | 10000 | -198.45 | -259.2757 to -136.578 |
| 4 | tight | 10000 | 21.4 | 0.3614 to 42.9667 |
| 4 | equity | 10000 | 206.33 | 164.0962 to 251.808 |
| 6 | legal-random | 10002 | -124.935 | -197.4893 to -45.3283 |
| 6 | tight | 10002 | 64.1022 | 34.1515 to 97.3028 |
| 6 | equity | 10002 | 170.3759 | 122.2329 to 215.7587 |

All 555615 actions were legal. Every hand conserved chips and matched its fixed deal schedule. See the [diagnostic JSON](jobs/dec12-13c-e5-summary.json) for all position estimates and intervals.

The E5 watcher records starts, progress, exits, and the resource preflight
under `C:/Users/kokfu/AppData/Local/Temp/poker-1212-engine`.

An additional short-stack audit replayed every advertised integer bet and raise target across 20000 seeded hands. It checked 177428 integer targets and 424720 total action alternatives. [Exhaustive audit summary](jobs/dec12-13c-exhaustive.json)

## Reproduce the verified checks

From the worktree’s `backend` folder:

```powershell
$python = 'C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp/backend/.venv/Scripts/python.exe'
$env:COACH_DB_PATH = 'C:/Users/kokfu/AppData/Local/Temp/poker-1212-engine/coach-scratch.sqlite'
& $python -m pytest -q -p no:cacheprovider (Get-ChildItem -Name 'test_multiway_engine_*.py')
```

The most recent full focused run reported **62 passed, 7 warnings in 60.69 s**.
The seven warnings are from eval7’s calls to deprecated Pyparsing APIs.

## Proposed README paragraph after E6 acceptance

Open **6-max practice** to play timed, no-limit Hold’em hands with play chips
against two to five local bots. Choose the table size, use the visible action
buttons or F/C/B/A shortcuts, and review the result and each side pot after
the hand. The table saves its completed histories in a dedicated local store.

## Checkout

`overnight/2026-12-12-engine` is attached at
`C:/Users/kokfu/.codex/worktrees/poker-1212-engine/poker-analyzer-mvp`.
All committed changes so far are new files within this task’s scope.
