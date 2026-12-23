# Multiway Hold’em engine

The standalone engine covers three to six ordered seats. Its rules and
acceptance criteria come from [the design](DESIGN_MULTIWAY_ENGINE.md).

## Modules and API

- `multiway_engine.engine` owns the hand and private deal. Construct
  `MultiwayHand(stacks, small_blind, big_blind, button, *, deck_seed)` with
  stacks in clockwise seat order. Seat IDs are zero-based. The first
  snapshot shows the blinds posted. `next_button(button, seat_count)`
  rotates to the next fixed seat.
- `hand.state` provides an immutable public snapshot and current
  revision. `hand.legal_actions(seat)` advertises the actor’s actions and
  inclusive street-total bounds. `hand.apply(seat, action, revision)`
  shares the existing `Action` type. Failed actions leave state intact.
- `hand.settle()` returns the terminal result and is safe to call again.
  Settlement runs automatically when betting resolves. The settlement
  module calculates contributions, contenders, awards, refunds and nets.
- `hand.observe(seat)` supplies the common snapshot, the requested
  seat’s hole cards, its legal actions if acting, and legitimate showdown
  reveals. The history module writes and reads `multiway-history 1.0`
  and reconstructs a frame from a selected transition.
- `multiway_engine.bots` consumes observations. The evaluation CLI
  separates deck, policy and statistics streams and checkpoints completed
  duplicate groups. The practice router owns capabilities, per-table
  clocks and a separate SQLite history store.

## Acceptance checks

| Item | Evidence |
| --- | --- |
| E1 | Scripted blind and turn order for 3–6 seats, skipped players and total-target validation, including stale and out-of-turn submissions |
| E2 | Exact and short calls, nominal short big blind, reopening at each last-action level and at least 20,000 seeded legal traces |
| E3 | Fold, automatic runout, side-pot eligibility, refunds, ties, odd chips, the 500/300/100/300 example, repeatable traces and at least 50,000 settlements compared to an independent reference |
| E4 | Before/after event continuity, strict versioned history, card privacy on every seat and street and backwards replay |
| E5 | Fixed-deal seat rotation, resume equivalence, independent RNG streams and nine diagnostic runs with at least 10,000 hands each |
| E6 | Router hands, stale requests, independent timers, SQLite isolation, frontend checks and a 360-pixel browser flow |
| E7 | Larger sweeps, evaluator cross-check and Coach handoff notes |

## Rule choices

- Ordered, typed actions implement the design’s betting model. The
  interface offers check when there is no wager to call. [Poker TDA rules](https://www.pokertda.com/view-poker-tda-rules/)
- At showdown the local engine tables all remaining hands together once
  the full board is public. An uncontested fold settlement keeps all
  private cards concealed. [Poker TDA rules 17–18](https://www.pokertda.com/view-poker-tda-rules/)

- A short opening all-in leaves the full increment at one big blind. A
  seat with raising rights must add that increment to the current wager
  for a normal raise. A player who checked reopens only once the wager
  reaches the full increment. [Poker TDA rules 45 and 49](https://www.pokertda.com/view-poker-tda-rules/)
- An exact or short all-in call uses the `all_in` action. The reported
  call price is the amount the seat can actually pay.
- A pot is one group of contenders. A folded seat's smaller contribution
  joins the pot below it, so odd chips are split once per pot. The design's
  per-level layers could pay a tied pot unevenly by a chip or two.
- When only one seat with chips remains, its call target is capped at
  the largest opposing live street commitment. This resolves a short
  big blind at the amount that can still be contested.

## Reproducing seat-rotation diagnostics

Run from `backend` using the project interpreter.

```powershell
python -m multiway_engine.evaluate --seats 6 --candidate equity --hands 10000 --seed 1212 --output multiway-equity-6.json
```

Use `--resume` with the same arguments after interruption. The CLI saves
complete duplicate groups to the report’s sibling checkpoint file. Each
group uses the same complete deal across all seat orientations. The
candidate and roster rotate together, keeping the relative order of
opponents fixed. Each position gets the same number of hands. Requested
hand counts round up to a complete group.

The diagnostic roster repeats legal-random, tight and equity in that
order. Each starts with 50 big blinds. The equity baseline uses twelve
samples per decision and caps the pot for its price calculation by the
seat’s contribution plus its call price. Reports give bb/100 and 95%
intervals from resampling complete deal groups. The development seed
results describe this roster and schedule.

To run the focused backend checks from `backend` in PowerShell:

```powershell
python -m pytest -q -p no:cacheprovider (Get-ChildItem -Name 'test_multiway_engine_*.py')
```

## Timed practice

Open **6-max practice** to select 3–6 seats, one baseline per bot seat, and
a turn timer of 1–120 seconds. Each hand starts everyone with 5,000 play
chips and 25/50 blinds. The button rotates one fixed seat each hand.

The local router lives at `/api/practice/multiway/table`. Open returns a
capability for the human seat and its table state. Subsequent reads,
actions, next-hand requests, and close pass that capability as a bearer
header. Writes require the current table revision. When a turn expires,
the server checks or folds through the same engine validator as a
submitted action. Each table owns its own timer and lock.

Completed public histories go into a SQLite database beside the configured
Coach database. For `coach.sqlite`, the separate file is
`coach.multiway.sqlite`. `MULTIWAY_HISTORY_DB_PATH` overrides this path
for a scratch run. Only tables opened on the host computer or a paired device
are stored. Guest hands last as long as the table. No route reads this file. An idempotent table-and-hand key preserves one record
per completed hand.

## Coach review handoff

Start from the selected human decision’s history frame and the hero cards
retained by the human-facing client or saved explicitly with their
authorization. Reconstruct a distinct candidate range for each active
opponent from public actions through that decision and from the board
visible in the frame. Later board cards and tabling events are unavailable
to decision-time range inference.

Derive the human’s eligible contribution layers and any prospective call
layers from the selected frame. Estimate outcome shares per layer against
its eligible opponents, sharing one compatible deal draw where layers
overlap. Sum the layer-specific expected awards, account for refunds, and
compare against the cost of the legal action. Uncontested pots need no
equity estimate. Use the multiway history store as the read-only input to this
review.
