# Opponent profile carryover

Carryover hurt on the matched development schedules. Against expert,
the full replication confirmed the original result. Against range
expert, the original schedule and the available pool both favored
fresh profiles, while the incomplete replication alone was
inconclusive. The first session for each matchup matched with both
profiles empty.

## Comparison

Each schedule uses 24 sessions of 60 hands in each seat orientation.
The two arms receive the same deal schedule and both learn between
hands within a session. The saved arm also keeps each orientation's
profile between sessions. The fresh arm starts each session with
empty profiles. This compares the whole profile policy for both seats.
The expert can also read its opponent's public model.

| Opponent | Original development offset | Replication development offset |
| --- | ---: | ---: |
| Expert | 113700 | 147200 |
| Range expert | 116700 | 153800 |

The primary quantity is saved minus fresh in bb/100, paired within
each session after combining the two orientations. Report all
sessions, the first 12 and the last 12. Pool each opponent across both
offsets with a percentile bootstrap stratified by offset, using 2,000
resamples and statistics seed 91002. These intervals describe session
variation on the observed development schedules. Later saved-profile
sessions depend on earlier ones.

## Original matched schedules

| Opponent | Sessions | Saved bb/100 | Fresh bb/100 | Saved minus fresh, bb/100 [95% interval] |
| --- | --- | ---: | ---: | ---: |
| Expert | All 24 | −5.51 | +100.27 | −105.78 [−187.28, −27.12] |
| Expert | First 12 | +16.53 | +120.86 | −104.33 [−225.98, +14.66] |
| Expert | Last 12 | −27.55 | +79.68 | −107.23 [−229.34, +7.84] |
| Range expert | All 24 | −71.24 | +7.88 | −79.12 [−158.60, −1.18] |
| Range expert | First 12 | −47.38 | −37.51 | −9.87 [−117.06, +99.04] |
| Range expert | Last 12 | −95.10 | +53.26 | −148.36 [−259.62, −54.08] |

Each arm contributed 2,880 hands per opponent. All 11,520 hands
passed duplicate-deal verification. Illegal actions, engine
fallbacks and solver fallbacks were all zero. The overall intervals
were below zero for both opponents. The range-expert penalty was
concentrated in its second half, while the expert estimates were
similar in both halves. These are development diagnostics for the
observed schedules.

## How the profile uses history

The model counts each completed hand's public actions. One old
opportunity and one recent opportunity contribute equally. An action
estimate starts with one occurrence and one non-occurrence as prior
counts. For postflop reads the solver partially pools across streets
using ten pseudo-observations toward the combined rate. Its confidence
uses pooled opportunity counts. It weights locks by the weakest read
in the group, with weights 0, 0.30, 0.55 and 0.75 at opportunity counts
of 0–4, 5–19, 20–49 and 50 or more, respectively.

The Coach builds its profile by replaying logged hands in order. In a
saved simulation arm a later session can inherit high-confidence
counts even when the mix of situations has shifted. The replication
captures counts at each session boundary so the analysis can compare
early and late action frequencies with the cumulative read and its
pooled estimate.

## Expert replication and pooled estimate

| Comparison | Matched sessions | Saved minus fresh, bb/100 [95% interval] |
| --- | ---: | ---: |
| Replication overall | 24 | −146.14 [−219.88, −70.71] |
| Replication first half | 12 | −173.35 [−284.84, −53.42] |
| Replication second half | 12 | −118.93 [−221.23, −11.01] |
| Pooled overall | 48 | −125.96 [−180.98, −71.37] |
| Pooled first half | 24 | −138.84 [−225.00, −60.98] |
| Pooled second half | 24 | −113.08 [−187.32, −33.37] |

The expert replication verified all 5,760 hands and recorded zero
illegal actions, engine fallbacks and solver fallbacks.

## Expert action counts on the replication schedule

These reads come from the saved-profile arm, measured separately for
each solver seat. The midpoint read is the solver's partially pooled
estimate after session 12. Late counts describe sessions 13–24.

| Solver seat | Read | First-half actions | Midpoint estimate | Second-half actions | Final estimate |
| --- | --- | ---: | ---: | ---: | ---: |
| B | Turn fold facing a bet | 12/41 (29.3%) | 31.4% | 3/24 (12.5%) | 25.5% |
| A | River bets when checked to | 19/35 (54.3%) | 53.7% | 21/31 (67.7%) | 59.7% |
| A | Turn bets when checked to | 42/66 (63.6%) | 61.8% | 42/57 (73.7%) | 67.1% |
| B | Turn raise facing a bet | 12/41 (29.3%) | 27.5% | 4/24 (16.7%) | 23.9% |

All four midpoint reads had high confidence because lock confidence
uses pooled opportunities. The cumulative read moved toward the
observed late frequency and retained some of the earlier rate.
The action samples also depend on how the solver and opponent played,
so the differences can reflect changes in the situations they reached.

## Range-expert replication stopped after 11 saved sessions

The first attempt ran out of memory after its first completed session.
The retry reached 11 sessions, then Windows denied an atomic checkpoint
replacement. The fresh arm completed all 24 sessions with zero illegal
actions, engine or solver fallbacks, and deal mismatches. The saved
prefix can diagnose profile lag and be compared with the matching fresh
prefix. The 24-session replication and its late half remain incomplete.

| Comparison | Matched sessions | Saved minus fresh, bb/100 [95% interval] |
| --- | ---: | ---: |
| Replication sessions 1–11 | 11 | −78.95 [−219.66, +44.65] |
| All available sessions across both schedules | 35 | −79.06 [−150.61, −10.39] |
| Available first-half sessions across both schedules | 23 | −42.91 [−132.31, +40.15] |
| Original second-half sessions only | 12 | −148.36 [−259.62, −54.08] |

All 11 replication pairs verified with zero illegal actions and
fallbacks. The pooled intervals resample within each schedule and
weight each available session equally. The replication prefix alone
includes zero, and the pool has no second-half replication evidence.

The following comparison uses sessions 1–5 and 6–11 of that saved arm.

| Solver seat | Read | Sessions 1–5 | Estimate after 5 | Sessions 6–11 | Estimate after 11 |
| --- | --- | ---: | ---: | ---: | ---: |
| B | Flop call facing a bet | 4/19 (21.1%) | 22.1% | 19/47 (40.4%) | 34.0% |
| A | Flop fold facing a bet | 42/92 (45.7%) | 45.1% | 21/65 (32.3%) | 40.0% |
| B | Turn bet with no wager to call | 19/31 (61.3%) | 58.0% | 26/37 (70.3%) | 64.2% |
| A | Preflop raise | 44/311 (14.1%) | 14.4% | 16/406 (3.9%) | 8.5% |

## Development follow-up

The late range-expert penalty motivates a recency diagnostic. The
candidate retains each seat's action counts from the previous three
sessions and adds the current session as it plays. The candidate
changes only the solver's model of its opponent. The opposing bot's
model and the solver's showdown read continue to accumulate. This
isolates the effect of remembering fewer action opportunities.

The candidate ran 12 sessions against range expert at development
offset 153800. Its first four sessions matched the cumulative
saved arm exactly. All candidate deals verified with zero illegal
actions, engine fallbacks and solver fallbacks.

| Candidate minus control | Matched sessions | Difference in bb/100 [95% interval] |
| --- | ---: | ---: |
| Fresh, all matched | 12 | −71.97 [−178.05, +31.55] |
| Fresh, window active | 8 | −100.76 [−258.02, +56.13] |
| Cumulative saved, all available | 11 | +20.44 [−13.20, +64.50] |
| Cumulative saved, window active | 7 | +32.12 [−21.31, +96.12] |

The window's point estimate favored it over cumulative carryover and
favored fresh profiles over the window. Every interval included zero.
Keep the window as a development option. Owner review can determine
whether another development schedule warrants a frozen strength gate.
No holdout deals were used. [Strength-gate draft](recency-strength-gate-draft-2026-11-28.md)

## December 1 follow-up on the range-expert replication

The saved arm resumed at session 12 and completed the 24-session
schedule at development offset 153800. Both arms played 2,880 hands
with zero deal mismatches, illegal actions, engine fallbacks or solver
fallbacks. The first-session result matched with empty profiles.

| Comparison | Matched sessions | Saved minus fresh, bb/100 [95% interval] |
| --- | ---: | ---: |
| Replication overall | 24 | −120.84 [−204.90, −40.24] |
| Replication first half | 12 | −107.66 [−238.41, +22.48] |
| Replication second half | 12 | −134.01 [−236.83, −24.50] |
| Pooled overall | 48 | −99.98 [−158.09, −40.64] |
| Pooled first half | 24 | −58.77 [−148.82, +26.91] |
| Pooled second half | 24 | −141.18 [−215.35, −70.40] |

The pool includes the original development offset 116700. The
late penalty appears in both schedules, while both early intervals
include zero. The comparison measures the effect of cumulative carryover
on these schedules. The decay, lock-cap and expert read experiments test
how much of that penalty can be attributed to each mechanism.
