# Multiway range estimate: new latency limit (December 19, 2026)

Written before any of the timing it governs. It applies only to the December 19
re-test of the optional multiway range estimate (arms B, C and D against the
default, arm A). It does not change the original registration
([prereg-multiway-ranges.md](prereg-multiway-ranges.md)) or any verdict made
under it. Night 13's registered latency fail and December 18's re-measurement
stay as written.

## What changed, and why it is still a fair test

On December 19 the owner replaced the 5-opponent rule ("p95 no more than 10%
above the default") with a flat limit for every opponent count from 2 to 6.

This limit was chosen **after seeing the December 18 numbers**, which showed
every arm under 1,500 ms with 5 opponents on typical hands. That is said
openly here. The test is still fair for two reasons:

- the timing data is fresh: every request is timed again, in new processes,
  after this file was written;
- 4 and 6 opponents have never been timed for any arm, so nobody knows yet
  whether those counts meet the limit.

## The limit

Percentiles use the driver's own method (nearest rank). "Pooled" means all
requests from all four passes together.

**Typical histories.** An arm passes only if its pooled p95 is at most
**1,500 ms** with each of **2, 3, 4, 5 and 6 opponents**. All five must pass.

- **Borderline pass:** every pooled value passes, but at least one single pass
  (one opponent count in one pass) has a p95 over 1,500 ms. This is reported
  as a borderline pass, not a clean pass.
- **Fail:** any pooled value over 1,500 ms.

**Long (32-action) histories.** Report only, with no limit, as before. The
result says plainly how many long-history requests took over 1.5 s and over
2 s, per arm and opponent count.

**More than one arm passing.** The registered order applies: **D first, then
B, then C.** The recommended arm is the first in that order that passes.

**Labels.** If the quiet check never passes before a job, or the normal-speed
checks before or after the multiway job show a median over 1,881 ms, the
results carry that label (noisy, somewhat slow or slow). A labelled result is
reported as it is and is weaker evidence for a recommendation.

## What a pass does and does not mean

A pass means the arm is fast enough under this limit. It does not turn
anything on. Turning an arm on stays the owner's decision. The accuracy gain
behind the arms (night 13: D cut mean fold-or-continue regret by about 24%)
was measured against simulated opponents only.
