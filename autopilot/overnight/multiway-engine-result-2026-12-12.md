# Multiway engine overnight results

## Progress through the first evaluation checkpoint

| Item | Status | Evidence |
| --- | --- | --- |
| Plan | Committed | `0522707` |
| E1 | Passed | 15 tests covering every button at 3–6 seats, turn order, skipped seats and target bounds |
| E2 | Passed | 26 cumulative tests and 20,000 short-stack traces across 3–6 seats |
| E3 | Passed | 34 cumulative tests, 50,000 reference comparisons and 512 repeated traces |
| E4 | Passed | 47 cumulative tests and 13 focused history and privacy tests |
| E5 | Implementation and focused tests passed | 62 cumulative tests. The diagnostic matrix is queued for the allowed heavy-job window. |
| E6–E7 | Pending | Practice API, browser checks and deeper checks follow the E5 matrix. |

The full CI suite and the 192 heads-up reference fingerprints are pending.
The practice tab is pending, so there are no screenshots or browser findings.

## Evaluation matrix

Every cell requests a minimum of 10,000 played hands with seed 1212.
The evaluator rounds up to complete seat rotations.

| Seats | Legal-random | Tight | Equity |
| --- | --- | --- | --- |
| 3 | Queued | Queued | Queued |
| 4 | Queued | Queued | Queued |
| 6 | Queued | Queued | Queued |

The E5 watcher records starts, progress, exits, and the resource preflight
under `C:/Users/kokfu/AppData/Local/Temp/poker-1212-engine`.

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
