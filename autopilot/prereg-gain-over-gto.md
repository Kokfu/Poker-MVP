# Pre-registration: the Coach's gain over the plain solver

Written before any holdout deal was played. The code under test is commit
`9b46dc876143a2b005c8a421b747d8469f7d3ea2`. This registration changes no code, and the runner
refuses to start if `backend/` differs from that commit.

**Question.** Does the Coach's opponent-reading strategy win more than the plain GTO-style
`solver` against opponents with realistic mistakes?

## Arms

- **solver:** the registered `solver` bot, with no opponent reads.
- **coach:** `solver_adaptive` with `CarryoverResearch(cap=True)`, the capped lock weights that
  `backend/coach/service.py` uses.

Both arms meet the same opponent on the same seeds, cards and seats. Stacks reset to 10,000 chips
every hand, with blinds of 50/100 and 100 opponent equity iterations. A session is 200 hands in
each of the two seat orientations. Profiles start empty in every session and orientation. The
preflop solve cache is emptied before every arm, so results do not depend on the running order.

## Opponents and mistake settings

The six `leak_*` bots are `expert` plus one mistake (`backend/simulation/leak_bots.py`). They use
the holdout rates, which were committed before any strength run and differ from the development
rates.

| Opponent | Mistake | Development rate | Holdout rate |
|---|---|---:|---:|
| `leak_station` | Calls with hands it should fold | 0.50 | 0.60 |
| `leak_overfold` | Folds medium hands to turn and river bets | 0.55 | 0.45 |
| `leak_overbluff` | Bets weak hands when checked to | 0.50 | 0.60 |
| `leak_honest` | Never bluffs after the flop; the rate is how often two pair or trips only calls | 0.60 | 0.75 |
| `leak_nit` | Folds too much preflop | 0.60 | 0.50 |
| `leak_limper` | Limps and calls too much preflop, rarely raises | 0.70 | 0.60 |

The controls are `expert` and `range_expert`, unchanged.

## Seeds and size

Holdout seed set (base 7,000,000), starting at offset 20,000,000. Each opponent has its own range
of 100,000 seeds, of which the first 7,200 are used. No earlier plan, report or stored result uses
seeds from 27,000,000 to 27,799,999, including every `RESERVED` range in
`backend/simulation/cap_gate_plan.py`.

- 36 sessions per opponent, 8 opponents, 2 arms, 400 hands per arm and session.
- 230,400 hands in total.
- 8 workers with one BLAS thread each, limited to four of the six CPU cores. Expected time is
  **about 9.5 to 10 hours** on this PC. That is as many sessions as fit in about 10 hours.

```json
{
  "setting": "holdout",
  "sessions": 36,
  "hands_per_seat": 200,
  "arms": ["solver", "coach"],
  "opponents": {
    "leak_station": {"first_seed": 27000000, "rate": 0.6},
    "leak_overfold": {"first_seed": 27100000, "rate": 0.45},
    "leak_overbluff": {"first_seed": 27200000, "rate": 0.6},
    "leak_honest": {"first_seed": 27300000, "rate": 0.75},
    "leak_nit": {"first_seed": 27400000, "rate": 0.5},
    "leak_limper": {"first_seed": 27500000, "rate": 0.6},
    "expert": {"first_seed": 27600000, "rate": null},
    "range_expert": {"first_seed": 27700000, "rate": null}
  },
  "revision": "9b46dc876143a2b005c8a421b747d8469f7d3ea2"
}
```

## Statistic

For each session, the difference is coach minus solver in bb/100 over both seat orientations.
A pooled result is the mean of the opponents' means, so every opponent weighs the same. The 95%
interval is a percentile bootstrap with 2,000 resamples and seed 91,002. It resamples sessions
within each opponent.

## Decision rules

- **Primary**, pooled over the six `leak_*` bots. A lower bound above 0 means "beats GTO-style play
  against leaky opponents". An upper bound below 0 means "worse". Anything else is "not proven".
- **Safety**, pooled over `expert` and `range_expert`. A lower bound above -25 bb/100 means "no
  meaningful harm". An upper bound below -25 means "harm". Anything else is "not proven".
- **Validity:** 0 illegal actions, 0 engine fallbacks, 0 solver fallbacks and 0 deal mismatches,
  within and between arms. The solver arm must have no reads or locks, and the coach arm must use
  capped locks.
- Results per opponent and for hands 1-50, 51-100 and 101-200 are descriptive. They do not decide
  a verdict.

## Precision

The development pilot (seeds from 5,000,000, 3 sessions per opponent, 19,200 hands) had 0 illegal
actions, fallbacks and mismatches. It played about 21,800 hands per hour. The session differences
had a root-mean-square standard deviation of 83 bb/100 for the leaky bots and 59 for the controls.

| Pool | Standard error | 95% half-width | Smallest reliable difference (80% power) |
|---|---:|---:|---:|
| Six leaky bots | 5.7 | 11 | **about 16 bb/100** |
| Two controls | 7.0 | 14 | about 20 bb/100 |

The spread comes from only three sessions per opponent. The real figures could be about 1.5 times
as large, which would make the smallest reliable difference about 25 bb/100 for the primary test.

The pilot's own estimates were +28 bb/100 [-6, +58] for the leaky bots and +14 [-19, +56] for the
controls. They were seen before this plan was written. Nothing in the strategy, opponents or rules
was changed because of them, and pilot data is not part of the final result.

## Running and stopping

Run once, from `backend`:

```powershell
.\.venv\Scripts\python.exe -m simulation.gain_over_gto run --setting holdout --registration ..\autopilot\prereg-gain-over-gto.md --root ..\benchmark-results\gain-over-gto\holdout --workers 8
```

Each finished arm is saved, and a stopped run resumes from the missing arms with the same command.
Nobody looks at win rates before every arm is saved. The holdout is not extended, retuned or
repeated for a better number. If a bug makes the data invalid, the reason is committed before a new
unused range is chosen.
