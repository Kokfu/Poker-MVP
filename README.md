# Poker Analyzer MVP

Poker Analyzer MVP is a local, educational, offline-first Texas Hold'em analyzer and heads-up simulator. It accepts manually entered poker states, performs mathematical analysis, and runs deterministic bot-versus-bot experiments on the local machine. It does not play poker for the user.

## Status (2026-11-25)

Phase 5 is COMPLETE under the owner's revised criterion. The original pool-score criterion remains open. Opponent-model proposals A (`solver_adaptive_gated`) and B (`solver_adaptive_sized`, bet-size-conditioned reads) failed their pre-registered tests and remain opt-in. See [ROADMAP.md](ROADMAP.md) and [DEVELOPMENT.md](DEVELOPMENT.md).

## Phase 5 at a glance

- **`solver` bot** — preflop charts solved offline plus a real-time range solve of every postflop street (discounted CFR over both players' public ranges). Select it anywhere a bot is chosen.
- **`solver_adaptive` bot** — the same solver, adjusting to confident reads of its opponent's public tendencies (node locking), learned hand by hand.
- **Coach tab** — enter heads-up hands by clicking cards in a four-colour deck or using the keyboard. The solver recommends a play with action frequencies, postflop EV, and an estimated opponent range. Logging finished hands under an opponent's name builds their profile. **Review** shows your results and possible leaks. **Saved data** shows the database path and controls for deleting logged hands. With **Opponents 2–8**, the advice compares your equity with pot odds. With 2 to 7 opponents, from the flop on, it gives more weight to hands the opponents could have called with before the flop, and you can also enter what each opponent did, which is optional. Both are described below.
- **Duplicate-deal evaluation** — every deal is replayed with seats swapped to cancel card luck; learning sessions measure opponent adaptation; a Slumbot bridge benchmarks against a strong outside bot.

### Fast entry in the Coach

Every step of a hand can be entered from the keyboard (on a phone, the same steps are one tap each):

| Step | Keys |
| --- | --- |
| Cards (yours, board, their shown cards) | rank then suit, e.g. `a` `s` = A♠, `t` `d` or `1` `0` `d` = 10♦; `Backspace` removes the last card |
| Start the hand / add a street | automatic once the cards are in (turn off under **Speed**) |
| You followed the advice | `Enter` |
| Fold / check or call / bet or raise / all-in | `F` / `C` / `B` / `A` |
| A bet or raise of a given total | type the number, then `Enter` (or click a size chip: one click records it) |
| Undo (steps back through cards too) | `Z` |
| Next hand | `N`; the finished hand is saved to the opponent's profile and stacks carry over |
| Flip position before the hand | `P` |

Blinds, stacks, opponent name and the Speed options are remembered in the browser between visits.

Manual heads-up drafts and unconfirmed saves stay in this browser. Open the same address and choose **Resume**. Retry a save to reuse its original ID. **Saved data** lets the host export, preview imports, restore verified backups and erase history. Erasing history removes all prior managed backups. Coach then tries to back up any remaining hands immediately. See [Recovering Coach hands](docs/coach-recovery.md) for privacy, retention and recovery steps.

On the opponent's turn, **Recent** records a legal bet or raise from their saved hands in one click. The total is scaled to the current big blind.

The Coach is manual entry for study, review, and practice. Using real-time assistance while playing on a poker site breaks most sites' rules; this project does not automate or assist play on any site.

### How opponent learning works

Log finished heads-up hands under the same opponent name. Coach counts
the actions you saw, such as how often that opponent bets when checked to
or folds when facing a bet. It keeps those counts across visits and gives
more weight to a read when it has seen more chances for that action.
Showdown cards you enter help it estimate how closely bets and calls
track hand strength. The opponent profile shows each observed rate and
its sample size over the last 50 hands and over all saved hands. It says
**Changed recently** when each column has at least 15 chances and the
rates differ by more than 15 percentage points. By default, advice uses
all saved hands.

When reads change the advice, Coach also shows the **GTO-style (no reads)**
play for the same spot, with a table of how often each action is played
without and with the reads. It loads after the main advice. Both plays are
picked at random from their mix, so compare the percentages as well as the
actions. GTO-style here means the solver's own approximation, with a few bet
sizes and one street solved at a time. It is not an exact GTO solution.

In offline development games with the same deals, carrying profiles
between sessions cost 126 bb/100 against expert and 100 bb/100 against
range expert across 48 matched sessions each. A lower cap on how much
the solver acts on those reads recovered much of that loss. Comparisons
with fresh profiles remain inconclusive for the cap.
[Opponent learning results](autopilot/overnight/learning-verdict-2026-12-01.md)

On fresh simulator deals, capped weighting passed the registered test
against the earlier uncapped weighting on cumulative profiles. The pooled
gain was 63.44 bb/100 with a 95% interval of +30.11 to +97.33. The secondary comparison favored
fresh profiles in the pool. Since 2026-12-03 the Coach uses capped weighting
by default. Set `POKER_COACH_LOCK_WEIGHTING=confidence` before starting the
API to restore the earlier, uncapped weights.
[Capped-lock holdout results](autopilot/overnight/cap-gate-result-2026-12-02.md)

The December 4 development study ran on matched simulator deals.
It compared using all saved hands, starting each session with a fresh
profile, keeping only the last 120 or 240 hands, and giving saved reads
less weight. All eight blocks finished cleanly (46,080 hands). On
these development deals, less memory did better: fresh profiles each
session gained 66.10 bb/100 [+19.16, +117.67] over using all saved
hands, and keeping only the last 120 hands gained 39.52 [+8.62, +75.21].
This is not yet a strength claim; a registered holdout test would be
needed before changing the Coach default.
[Study results](autopilot/overnight/memory-study-result-2026-12-04.md)
[Study plan](autopilot/memory-study-plan-2026-12-04.md) ·
[Study status](autopilot/overnight/progress-2026-12-04.md)

That registered holdout test then ran. It compared keeping only each
opponent's last 120 hands against using all saved hands, on fresh
simulator deals that no earlier test used, with fresh profiles each
session as a side comparison. The rules for passing were written down
and committed before it started. It finished on December 5: all 16
blocks were clean (46,080 hands), and the result is a **FAIL** under
the registered rule. Over sessions 2–8, keeping the last 120 hands
scored +19.55 bb/100 against using all saved hands, with a 95% interval
of [−8.83, +50.31] (expert +29.90 [−14.98, +79.53], range expert +9.19
[−26.87, +43.05]). The interval includes zero, so this test does not
show that a 120-hand window helps. The Coach default is unchanged:
advice uses all saved hands.
[Gate result](autopilot/overnight/window-gate-result-2026-12-05.md) ·
[Gate registration](autopilot/prereg-window-120.md) ·
[Gate status](autopilot/overnight/progress-2026-12-05.md)

Most of the December 4 gap did not hold up on fresh deals, so a smaller
follow-up started on December 5, on development deals only. "Fresh
profiles each session" changes two things at once: the solver forgets
what it learned about the opponent, and the simulated opponent forgets
what it learned about the solver. Only the first is something the Coach
could copy, because a real opponent's memory cannot be reset. The
follow-up resets each side on its own, and also tries keeping only the
last 60 hands. A further holdout test is worth running only if
the solver forgetting its own read gains at least 30 bb/100 with a 95%
lower bound above zero, and neither opponent loses more than 30 bb/100.
The bar is high because the December 4 estimates roughly halved or
vanished on fresh deals. Otherwise the plan is to stop tuning opponent
memory. The study finished cleanly on December 6 (all 8 blocks,
38,400 hands). The solver forgetting its own read gained +11.29 bb/100
[−13.70, +34.25], well below the bar. The simulated opponent forgetting
its read changed almost nothing (−2.70 [−10.65, +4.39]). So the decision
is to stop tuning opponent memory and keep using all saved hands.
Keeping only the last 60 hands scored +12.52 [−20.99, +51.71]. These are
development results, not a strength claim, and the Coach default is
unchanged.
[Follow-up result](autopilot/overnight/memory-followup-result-2026-12-06.md) ·
[Follow-up plan](autopilot/memory-followup-plan-2026-12-06.md) ·
[Follow-up status](autopilot/overnight/progress-2026-12-06.md)

For local testing, set `POKER_COACH_PROFILE_WINDOW` to a positive number
of hands before starting the API. Coach advice then uses that many of
the opponent's most recent saved hands. Leave it unset to use all saved
hands. The profile panel still shows the last 50 hands and the all-time
rates.

In the 24-per-street cold-advice repeat, 95% of flop, turn and river
requests finished within 1.14, 1.80 and 2.28 seconds, respectively.
The Coach now prepares disk-cache entries before taking the write
lock, so another cache operation can proceed while an entry is packed.
[Overnight speed measurements](autopilot/overnight/postflop-speed-options.md)

Since December 8 the Coach answers about 10-20% faster on a first look at
a turn or river spot, with the same advice. It starts two small helper
processes for board equity; set `POKER_COACH_EQUITY_WORKERS=0` before
starting the API to turn them off. Setting `POKER_COACH_PRESOLVE_WORKERS=1`
also prepares answers for the opponent's one-click bet sizes while you
enter the hand (off by default).
Since December 12 the Coach prepares the next hand's preflop advice right
after a hand is logged (on by default; set
`POKER_COACH_REFRESH_AFTER_LOG=0` to turn it off). A rebuild gives way to
a request in progress.
[Speed results](autopilot/overnight/coach-speed-result-2026-12-08.md),
[December 11 results](autopilot/overnight/coach-speed-result-2026-12-11.md)

## Analyzer

The Analyzer supports:

- two manually entered hero cards;
- valid Hold'em board states of 0, 3, 4, or 5 cards;
- duplicate-card and input validation;
- one random unknown opponent;
- Treys made-hand evaluation after the flop;
- Monte Carlo equity on preflop, flop, and turn;
- exact enumeration of all 990 opponent hands on the river;
- win, tie, loss, equity, pot-odds, and basic recommendation output;
- hero-specific flush and straight-draw labels.

The recommendation is an educational heuristic. It does not model opponent ranges, rake, tournament ICM, player tendencies, or future-street strategy.

## Simulator

Phase 2 adds a deterministic, local-only, heads-up No-Limit Texas Hold'em simulator with:

- independent starting-stack reset for every hand;
- button and blind rotation;
- preflop and postflop betting;
- engine-authoritative legal actions and target bounds;
- all-in classification, automatic runout, fold settlement, and showdown settlement;
- per-hand and aggregate zero-sum statistics;
- JSONL dataset schema 2.0 generation and strict validation;
- CLI, API, and React Simulator interfaces.

The original baseline bots are `RandomBot`, `TightBot`, `AggressiveBot`, and `EquityBot`; later phases add `expert`, `adaptive`, `range_expert`, `solver`, and `solver_adaptive` (plus two experimental variants that are off by default: `solver_adaptive_gated`, not adopted, and `solver_adaptive_sized`, bet-size-conditioned reads, tested and not adopted; see ROADMAP). All are research strategies, not claims of optimal play.

Chip amounts are integer internal units:

```text
1 BB = 100 internal chip units
net_chips = final_stack - starting_stack
net_bb = net_chips / big_blind_units
bb_per_100 = net_bb / hands_played * 100
```

Each hand begins from a fresh configured stack, normally 100 BB. Results are not a persistent bankroll.

Phase 3 adds a separate persistent match mode: settled stacks carry between hands, positions alternate, and the match stops on elimination or a configured hand limit. Independent simulation mode still resets both stacks every hand. Open the **Match** tab in the local frontend to configure and run this mode.

## One-click start (you and friends on the same Wi-Fi)

Double-click **`Start Poker Coach.cmd`** in this folder.

- The first run creates `backend/.venv`, installs the locked web packages, and builds the frontend. Later starts reuse the build while its inputs stay the same.
- Coach serves the built frontend and API from one process. It opens the local page and prints the address friends can use on the same Wi-Fi, such as `http://192.168.1.20:5173`.
- Press **Enter** in the window to stop. If you closed the window instead, double-click **`Stop Poker Coach.cmd`** (the next start also cleans up).
- The page is shared only when Windows marks the network **Private**. On a Public network (cafe, hotspot) it stays on this computer.
- Other devices start as guests: anonymous advice and practice, nothing saved. Share only on trusted networks.
- **To use your own phone fully, pair it once.** On this computer open the localhost address, then **Coach → Saved data → Pair a phone**. On the phone open the Wi-Fi address, tap **Pair this device** and enter the code. The phone can then save hands and use named reads, history, Drills and My leaks. It stays paired after a restart. Exports, backups, erasing and the device list stay on this computer. See [Pair your phone](docs/coach-recovery.md#pair-your-phone).
- Different ports: set `POKER_API_PORT` / `POKER_WEB_PORT` before starting. Logs are in `.run/`.
- For a phone home-screen install, see the [HTTPS setup options](docs/https-options.md).

## Timed practice table

From the repository root in PowerShell, the following starts Coach with a disposable saved-hands database:

```powershell
$env:COACH_DB_PATH = Join-Path $env:TEMP ('poker-practice-' + [guid]::NewGuid() + '.sqlite')
& '.\Start Poker Coach.cmd'
```

1. Open **Practice table**, enter a name for the opponent labelled **BOT**, and click **Start practice table**.
2. The clock starts at 20 seconds on each turn. Set **Seconds per action** before starting to choose a different limit, from 1 to 120 seconds. At expiry, the table checks if possible and otherwise folds. Sized actions use the total committed on the current street.
3. After each hand, Coach shows what it would have played. Practice on the host computer or a paired device saves hands under the opponent's name. Guests keep session review only. **Review last session** lists differences and the estimated chip cost where the solver provides comparable EVs. Postflop custom sizes can show cost unavailable.
4. Use **New table** to open a second table. Refresh in the same browser tab to reconnect to the selected seat while the server is running. Each table's clock continues while the other table is selected.

Use **F** to fold, **C** to check or call, **B** to bet or raise, and **A** to
go all-in. With focus outside text fields and buttons, type the total for
this street and press **Enter**. **Enter** on a focused button activates that
button. Press **N** after the hand to deal the next one.

To test on a second device, follow the [LAN checklist](docs/practice-table-lan-checklist.md).

With 2 to 7 opponents, the multiway Coach uses two settings. Both are on unless you turn them off:

- **Likely hands** (`POKER_COACH_MULTIWAY_IMPLICIT`). Before the flop, the Coach counts every hand as equally likely for each opponent. From the flop on, it gives more weight to hands they could have called with before the flop, because players who stay in usually hold better than random hands.
- **Opponent actions** (`POKER_COACH_MULTIWAY_RANGES`). Under the cards there is a closed **Opponent actions (optional)** panel. Open it if you want to enter what each opponent did, in street order. Each entered action narrows that opponent's likely hands. You can leave it closed. Opponents with no entered actions keep the default estimate.

With 8 opponents, both stay off and the Coach uses random hands, because they were too slow in a timing test with 8 opponents. Setting either one to `1` still turns it on with 8 opponents.

The note under each piece of advice says which of these the estimate used. To turn either one off, set it to `0` before starting. For example, this turns both off, which goes back to equity against random hands:

```powershell
$env:POKER_COACH_MULTIWAY_IMPLICIT = '0'
$env:POKER_COACH_MULTIWAY_RANGES = '0'
& '.\Start Poker Coach.cmd'
```

How far to trust it: the settings made the advice more accurate against simulated opponents with made-up playing styles. Real players may differ. Typical answers take under a second with up to 6 opponents, and up to about 1.5 seconds with 7. With 6 or 7 opponents and a very long entered history (for example 32 raises), one answer can take 2 to 4.5 seconds. If the entered actions leave few possible deals, the Coach uses the ones it found (at least 1,000) and says so in the note.

## Offline agent CLI

From the repository root in PowerShell, run a paired session diagnostic. Each hand is replayed with the agent in the other seat. To continue an interrupted run, repeat the same command and include `--resume`.

```powershell
Set-Location backend
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -m simulation.agent_cli --run practice-demo --opponent tight --sessions 3 --session-hands 4 --seed-offset 27000
.\.venv\Scripts\python.exe -m simulation.agent_cli --run practice-demo --opponent tight --sessions 3 --session-hands 4 --seed-offset 27000 --resume
```

The ledger and summary are under `benchmark-results/agent/`. The summary includes bb/100, a bootstrap interval, per-session results, illegal actions, engine and solver fallbacks, and deal mismatches. For a local learning experiment, use the same `--profile-dir` and opponent across runs. Give each run a unique name and a fresh, non-overlapping seed offset.

```powershell
# From backend
.\.venv\Scripts\python.exe -m simulation.agent_cli --run learning-1 --opponent tight --sessions 3 --session-hands 4 --seed-offset 61000 --profile-dir ..\benchmark-results\agent\profiles
.\.venv\Scripts\python.exe -m simulation.agent_cli --run learning-2 --opponent tight --sessions 3 --session-hands 4 --seed-offset 62000 --profile-dir ..\benchmark-results\agent\profiles
```

Learning reports include early and late bb/100 and the numbers of hands in each profile. Sessions share learning state, so their results are descriptive. [Agent architecture and replay contract](AUTONOMOUS_AGENT.md)

## Faster solver (optional)

Poker Coach normally uses NumPy. To try the faster solver, install numba from the project folder:

```powershell
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-kernel.txt
powershell -ExecutionPolicy Bypass -File scripts/start-coach.ps1 -FastSolver
```

For a direct server start, set `$env:POKER_COACH_SOLVER_KERNEL = 'numba'`
before starting the server. Open `/api/coach/storage` on the running Coach
and look for `"solver_kernel": "numba"`.

Coach checks the kernel at startup and uses NumPy if it cannot load or
match the regular solver. The storage response then includes
`solver_kernel_fallback_reason`. The first start can take longer while
numba compiles and caches the kernel.

To turn it off, restart without `-FastSolver` and clear the setting with
`Remove-Item Env:POKER_COACH_SOLVER_KERNEL`, or set it to `numpy`.

## Requirements

- Python 3.11; the accepted Windows environment uses Python 3.11.9.
- Node.js 20.19 or later on the 20.x line, or 22.12 or later, plus npm.
- Docker Desktop with Docker Compose for the containerized workflow.

## Local development

Replace `path\to\poker-analyzer-mvp` below with the folder of your own clone. First-time setup, tested from a fresh `git clone`:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -m "not machine_exact"   # takes several minutes
cd ..\frontend
npm.cmd ci
npm.cmd run build
```

From `backend`, run `./.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -m "not slow and not machine_exact"`
for the fast test selection. Five exact-number tests need a
[separate command](DEVELOPMENT.md#exact-number-tests).
[Development commands](DEVELOPMENT.md)

The [Coach reference set](backend/coach/reference_spots.json) freezes 192
heads-up decisions with synthetic histories, expected actions, sizes,
probabilities, and response hashes. From `backend`, run
`./.venv/Scripts/python.exe -m coach.reference_spots` to verify every full
answer and report quick-answer agreement. Set `OPENBLAS_CORETYPE` to `Prescott`
first, as the [exact-number tests](DEVELOPMENT.md#exact-number-tests) describe.

Backend:

```powershell
cd path\to\poker-analyzer-mvp\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

Frontend:

```powershell
cd path\to\poker-analyzer-mvp\frontend
npm.cmd install
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. The backend listens on `http://127.0.0.1:8000`. When running the frontend outside Docker, point Vite at the local backend with `$env:API_PROXY = "http://127.0.0.1:8000"` before `npm.cmd run dev`. The tabs are Coach (default), Practice table, Equity calculator, Bot simulator, Bot match, and Replay.

## Docker

```powershell
cd path\to\poker-analyzer-mvp
docker compose config
docker compose up --build -d
docker compose ps
docker compose logs --tail 200
docker compose down
```

The configured ports bind to localhost. The frontend proxies `/api` requests to the backend service.

## API

- `GET /api/health`
- `POST /api/analyze` — equity and pot-odds check; `opponents` is 1-8 (1 = the original heads-up calculation, exact on the river; 2-8 = Monte Carlo against that many random hands, ties split)
- `POST /api/simulations/run`
- `POST /api/matches/simulate`
- `POST /api/histories/hand`
- `POST /api/histories/match`
- `POST /api/coach/advise` — replay a manually entered spot; returns advice, the villain's legal actions, or the next board cards needed
- `POST /api/coach/hands` — log a completed hand under an opponent name
- `GET /api/coach/review[?opponent=name]` — stats (VPIP, PFR, 3-bet, fold-to-raise, fold-to-bet, showdown results), net result, and heuristic leak flags over your logged hands
- `GET /api/coach/opponents`, `GET /api/coach/opponents/{name}` — logged opponents and their profiles
- `GET /api/coach/opponents/{name}/hands` — that opponent's logged hands, newest first, each with its `id` and `created_at`
- `DELETE /api/coach/hands/{id}` — delete one logged hand (404 if the id does not exist)
- `DELETE /api/coach/opponents/{name}` — delete every logged hand for that opponent
- `GET /api/coach/storage` — database file path, size, hand and opponent counts
- `GET /api/coach/access` — this device's level (`host`, `paired` or `guest`) and, unless it is a guest, a target identifier for manual saves
- `POST /api/coach/pair` — exchange a one-time `code` and a device `name` for a device token, sent afterwards as `X-Coach-Device`
- `GET /api/coach/devices`, `POST` or `DELETE /api/coach/devices/code`, `DELETE /api/coach/devices/{id}`, `DELETE /api/coach/devices?confirm=remove-all` — host only: list paired devices, make or cancel a code, remove one or all
- `GET /api/coach/export`, `POST /api/coach/import` — host only: JSON download and preview or confirmed merge
- `GET /api/coach/backups`, `POST /api/coach/backups`, `POST /api/coach/backups/{name}/restore`, `DELETE /api/coach/backups?confirm=delete-backups` — list, create, preview or confirm restore, and erase managed copies
- `DELETE /api/coach/hands?confirm=delete-all` — delete every logged hand for every opponent (the file is compacted afterwards)
- `POST /api/coach/multiway` — equity and pot-odds advice for `hero_cards`, `board`, `opponents` (1-8), `pot`, `to_call` and optional `actions` (up to 32 opponent actions). Before the flop, or with one opponent, opponents hold random hands unless actions narrow them
- `GET /api/coach/multiway/settings?opponents=N` — whether opponent actions and likely hands are on for that many opponents (without `opponents`: for 2-7)

Every registered bot (`random`, `tight`, `aggressive`, `equity`, `expert`, `adaptive`, `range_expert`, `solver`, `solver_adaptive`, `solver_adaptive_gated`, `solver_adaptive_sized`) is accepted wherever the API takes a bot name.

The simulation API accepts 1 through 10,000 hands per request. Representative Analyzer request:

```powershell
$body = @{
  hero_cards = @("As", "Qs")
  board_cards = @("Js", "8s", "3d")
  opponents = 1
  pot = 100
  amount_to_call = 40
  hero_stack = 850
  iterations = 10000
} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/analyze -Method Post -ContentType application/json -Body $body
```

Persistent match request:

```powershell
$match = @{
  bot_a = "tight"
  bot_b = "aggressive"
  starting_stack = 10000
  small_blind = 50
  big_blind = 100
  max_hands = 100
  seed = 42
  equity_iterations = 500
} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/matches/simulate -Method Post -ContentType application/json -Body $match
```

Match defaults are `random` versus `random`, 10,000-unit stacks, 50/100 blinds, 100 hands, seed 0, and 1,000 EquityBot iterations. Stack and blinds must be positive integers, the small blind cannot exceed the big blind, `max_hands` is 1–10,000, and EquityBot iterations are 500, 1,000, or 2,000. Bot names are case-normalized.

The response contains match configuration, final stacks, winner, termination reason, net chips, showdown/fold totals, diagnostics, and settled per-hand summaries without private hole cards. The Match tab renders these aggregate results, explicit chip-conservation and zero-sum checks, and every returned hand summary in a horizontally scrollable table.

The equivalent CLI command is:

```powershell
cd backend
.\.venv\Scripts\python.exe -m simulation.cli match --bot-a tight --bot-b aggressive --starting-stack 10000 --small-blind 50 --big-blind 100 --max-hands 100 --seed 42 --equity-iterations 500
```

## Action-level history JSON

History schema `1.0` is separate from dataset schema 2.0. Dedicated history interfaces validate the engine-generated event stream before returning or writing it; existing Analyzer, Simulator, and Match response shapes remain unchanged.

Run or export one deterministic hand:

```powershell
cd backend
.\.venv\Scripts\python.exe -m simulation.cli history-hand --bot-a tight --bot-b aggressive --seed 42 --equity-iterations 500
.\.venv\Scripts\python.exe -m simulation.cli history-hand --seed 42 --output ..\history-output\hand-seed42.json --overwrite
```

Run or export a persistent match with every completed hand history:

```powershell
.\.venv\Scripts\python.exe -m simulation.cli history-match --bot-a tight --bot-b aggressive --max-hands 25 --seed 42 --equity-iterations 500 --output ..\history-output\match-seed42.json
```

Validate either JSON document type:

```powershell
.\.venv\Scripts\python.exe -m simulation.cli validate-history ..\history-output\hand-seed42.json
```

Exports use UTF-8 JSON. An existing output is refused unless `--overwrite` is supplied. `hand_history` documents contain one validated history; `match_history` documents contain the unchanged public match summary plus one validated history per completed hand and aggregate validation evidence.

Fold histories contain no private cards. Showdown events may contain only legitimately revealed hole cards. Histories never contain future board cards, deck order, remaining-deck contents, or burn cards.

## Dataset schema 2.0

Generate and validate a dataset:

```powershell
cd path\to\poker-analyzer-mvp\backend
.\.venv\Scripts\python.exe -m simulation.cli run --bot-a random --bot-b tight --hands 100 --seed 42 --dataset-output ..\benchmark-results\sample.jsonl --overwrite
.\.venv\Scripts\python.exe -m simulation.cli validate-dataset ..\benchmark-results\sample.jsonl
```

Schema 2.0 stores only the acting bot's observation and final reward. The validator rejects malformed records, unsupported schema versions, multiple simulation IDs in one file, and privacy-leaking fields. Schema 1.0 migration is not supported, and there is no separate dataset manifest.

## Retained acceptance evidence

- Valid dataset: `benchmark-results/dataset-valid-seed42.jsonl`
- Five-seed stress: `benchmark-results/post-dataset-runtime/five-seed-stress.json`
- Ordered pairwise matrix: `benchmark-results/post-dataset-runtime/pairwise-results.json`
- Required benchmarks: `benchmark-results/post-dataset-runtime/benchmark-results.json`

The final Phase 2 backend suite contains 275 passing tests. Retained runtime evidence covers 5,000 stress hands, 4,000 ordered-pairwise hands, and 22,000 benchmark hands with zero illegal actions, zero built-in fallback diagnostics, and zero-sum results.

## Limitations

- The solver Coach is heads-up only. Multiway pots (2-8 opponents) get a simpler equity and pot-odds estimate. Before the flop it uses random hands, which overstates equity against players who chose to stay in. Its likely-hands model was tested only against simulated opponents.
- The solver's flop and turn solves value the end of the street by equity over the remaining cards; future-street betting and position after that street are not modelled. Preflop charts value a seen flop by raw equity.
- Solver decisions take about 1-3 seconds each on a desktop CPU.
- No tournament structure, rake, antes, or ICM.
- No general side pots beyond heads-up matched-chip settlement and unmatched-excess return.
- No persistent bankroll across independent hands.
- No AI-training pipeline.
- No schema 1.0 migration, separate dataset manifest, or multiple simulation IDs per dataset file.
- EquityBot is computationally expensive, especially in long runs.
- Monte Carlo analysis is approximate and varies unless seeded.
- The frontend Analyzer has no loading or disabled submission state.
- Persistent matches have no dataset output, database persistence, or saved-match browser; results exist only in the current frontend session or API/CLI response.
- Simulation history JSON can be returned or written explicitly and replayed in the Replay tab. Simulation histories stay separate from Coach hands, backups, browser drafts and drill records.
- Browser verification covers only the local application.
- No real-money integration, external poker-site automation, automatic clicking, OCR, screen scraping, screenshot card extraction, or hidden-card extraction.

See [SIMULATION.md](SIMULATION.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DEVELOPMENT.md](DEVELOPMENT.md), [SECURITY.md](SECURITY.md), and [ROADMAP.md](ROADMAP.md) for further details.

### Single-hand Replay

The Replay tab has Single Hand and Persistent Match modes. Persistent Match calls `POST /api/histories/match`, provides the match form, overview and aggregate checks, completed-hand controls, a responsive stack-progression table, and the shared event replay panel. Histories are local to the current browser session: there is no storage, lookup, upload, or resumption. Folded cards remain hidden and board cards appear only at their reveal event.
