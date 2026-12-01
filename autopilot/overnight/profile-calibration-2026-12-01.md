# Opponent read and recent-play calibration

## Predicting a session from earlier reads

This check predicted each session's action rates using only earlier
saved-profile snapshots. It compared the cumulative profile with
decay at the same 300-hand half-life. The available inputs record
counts at session boundaries, so the approximation ages each
60-hand batch together. Both predictors used the solver's partial
pooling across streets. Lower log loss means the predictor assigned
more probability to what happened on the next session.

| Opponent | Snapshot sessions | Scored chances | Decay minus cumulative loss | Reads with lower loss |
| --- | ---: | ---: | ---: | ---: |
| Expert | 24 | 1,712 | +0.00172 bits per chance | 3 of 9 |
| Range expert | 11 | 897 | −0.00073 bits per chance | 4 of 9 |

The pooled changes were small and the direction varied across
reads. Range expert uses the earlier 11-session prefix with
available action snapshots. The score counts separate questions
such as whether the opponent folded or raised facing a bet, so
some questions share the same decision. This is a descriptive
frequency check on development sessions.
[Expert results](jobs/dec01-next-session-expert.summary.json)
[Range-expert results](jobs/dec01-next-session-range_expert.summary.json)

## How often the recent-play badge fired

Each of 45 synthetic scenarios sampled 20,000 histories. A hand
could independently produce one chance to make the read. The
table shows the scenarios with a 50% chance per hand and the
current threshold of 15 chances and a gap over 15 percentage
points. More than 99.8% of the histories in these rows had
enough chances to be judged.

| Saved hands | Flagged at a steady 50% rate | Flagged after 25 hands at 70% instead of 25% | Flagged after 50 hands at 70% instead of 25% |
| ---: | ---: | ---: | ---: |
| 60 | 0.06% | 0.27% | 4.08% |
| 180 | 8.28% | 56.45% | 98.60% |
| 600 | 12.24% | 72.98% | 99.66% |

With 60 saved hands, most of the all-time baseline is already
inside the recent window. A sharp change can move both averages
together. With longer histories, the flag responds to more of the
simulated shifts and also fires more on stationary histories.
The percentage and chance counts explain what the badge observed.
Owner decision: review whether these false-flag rates are suitable
for the display before changing the threshold.
[Synthetic scenarios](jobs/dec01-badge-calibration.summary.json)

Run the diagnostic tools from `backend`:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
& ./.venv/Scripts/python.exe -m simulation.carryover_prediction ../autopilot/overnight/jobs/nov28-repl-saved-expert.counts.jsonl
& ./.venv/Scripts/python.exe -m simulation.carryover_prediction ../autopilot/overnight/jobs/nov28-repl-saved-range_expert.counts.jsonl
& ./.venv/Scripts/python.exe -m coach.recent_badge_calibration --histories 20000
```

### Confirmation on disjoint windows

The follow-up applied a second check after the current badge rule.
It required at least 15 chances in the older window and
non-overlapping 95% Wilson intervals for the older and recent
rates. The inputs and random seed were the same. Numbers show
the percentage confirmed in the same nine scenarios above.

| Saved hands | Steady 50% rate | 25 shifted hands | 50 shifted hands |
| ---: | ---: | ---: | ---: |
| 60 | 0.00% | 0.00% | 0.00% |
| 180 | 0.77% | 24.92% | 89.48% |
| 600 | 1.38% | 46.12% | 97.87% |

The stricter check filtered most stationary flags and reduced
detection of shifts beginning 25 hands ago. It also suppressed
the flags in short histories with too few older chances. This
comparison gives the owner a choice between the measured
tradeoffs. [Confirmation scenarios](jobs/dec01-badge-confirmation.summary.json)
