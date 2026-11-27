# Opponent profile carryover

The matched development runs are in progress. The first expert
session reproduced the saved arm exactly, including its scores and
diagnostic counts, with both arms starting from empty profiles.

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

## Initial expert schedule, first half

The first 12 matched expert sessions reached the checkpoint at
17:23 MYT on November 27. The saved arm scored +16.53 bb/100 and the
fresh arm scored +120.86 bb/100. Their paired difference was
−104.33 bb/100 with a 95% interval from −225.98 to +14.66 bb/100.
Each arm contributed 1,440 hands. All duplicate deals verified and
both arms recorded zero illegal actions, engine fallbacks and solver
fallbacks. The interval still includes zero. The rest of the original
schedule and the replication are in progress.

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
