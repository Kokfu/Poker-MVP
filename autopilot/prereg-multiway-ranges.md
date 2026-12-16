# Multiway range calibration registration — 2026-12-12 MYT

The protocol below is copied from the overnight runbook. It is registered before any calibration results.

## Seeds

- **Holdout discipline:**
  - Calibration seeds 0-49,999 are for development.
  - Seeds 13,000,000-13,099,999 are the holdout. Use them once, in M3, after the registration (item 1) and the frozen dev choices (M2) are committed.
  - Never look at holdout results before then, and never re-run the holdout to get a different answer.

## Arms and measures

- **Arms**, the same spot and advice seed in every arm:
  - **A** today's default (random hands, no actions);
  - **B** entered actions (`POKER_COACH_MULTIWAY_RANGES=1`, every opponent action given);
  - **C** implicit only (M1 on, no actions given);
  - **D** B and C together.
- **Measures:**
  - **Primary:** facing a bet, the decision is fold or continue (call and raise both continue). The correct choice is to continue when the true equity is at least the required equity. A wrong choice costs regret of |true equity x (pot + to call) - to call|, in big blinds. The primary measure is the mean regret per facing-a-bet spot.
  - **Secondary:** mean absolute equity error in points, over all spots, and the decision error rate.
  - **Descriptive only:** when there is nothing to call, how often bet and check agree with the true equity.

**M3. The holdout, once.** Run every arm on seeds from 13,000,000 in a background job. Apply the registered rule:
- **Sequence:**
  - Test D against A first.
  - If D fails, test B against A and C against A, with Holm's correction at 0.05.
- **An arm passes only if all of these hold:**
  - the paired mean regret difference (arm minus A) has a 95% paired bootstrap interval (10,000 resamples, seeded) entirely below 0;
  - in each policy family, the arm's mean regret is no more than 10% above A's;
  - in M4, its latency passes.
- **Defaults if it passes:**
  - If D passes, both settings become on by default.
  - If only B passes, `POKER_COACH_MULTIWAY_RANGES` becomes on by default.
  - If only C passes, `POKER_COACH_MULTIWAY_IMPLICIT` becomes on by default.
  - A setting set to `=0` turns either off.
- **If nothing passes,** the defaults stay as they are, and the result is reported as it is.
- **Also report, descriptively:** results by opponent count (2-6), street and family, and how many spots would change from today's action.
- **If a default changes:**
  - Update the advice note text in `multiway.py` so it says what the estimate now assumes.
  - The "Opponent actions" panel then shows by default. Keep it collapsed until opened, so typing actions stays optional, and make it usable on a 360-pixel-wide phone screen.
  - Run the frontend checks.
  - Update your README paragraphs in plain words.

**M4. Multiway latency** (your timing slot is 01:00-02:30, with `timing.lock`). Run `time_coach_multiway.py` for 2, 3 and 5 opponents with typical histories, plus the `--max-history` check, on `main` (a `git archive` copy) and on the branch with the new defaults.
- **Limits:** typical-history p95 at most 1.5 s for 2 and 3 opponents (the existing target), and no worse than `main` by more than 10% for 5 opponents.
- **If it fails,** the default from M3 is reverted, and both results are reported.
- **If no default changed,** time the arms that came closest anyway, for the record.

## Analysis conventions

- Differences are paired by spot. Bootstrap percentiles use a common NumPy generator seed of 121213 and 10,000 resamples of the facing-a-bet spots. Report the two-sided 95% percentile interval. For Holm, use one-sided p-values from the centered paired bootstrap, testing for lower regret, with the finite-resample plus-one correction. A Holm rejection is required for a fallback arm in addition to the registered gates.
- Family checks attribute a facing-a-bet spot to the policy of the opponent who set the amount to call. In descriptions of no-bet spots, use the first opponent to act on that street as the family label. Report counts so the representation of each family is visible.
- If both fallback arms pass, use the arm with lower primary holdout regret, with B first for an exact tie. When an arm has no usable latency measurement, it cannot pass.
- The holdout starts at seed 13,000,000 and consumes consecutive seeds. Its fixed size will be recorded with the frozen development choices. Keep the complete paired output in the run folder and report synthetic-policy decision quality.

## Frozen definitions after development — 2026-12-12 MYT

Driver commit `2e91714b496416fb79e0dbab36d968630efe1e60`. The development pilot used seeds 0–639 and 20,000 advice draws. It yielded 241 facing-a-bet spots. The pilot's lower sizing rate subtracts three standard errors from its observed facing-a-bet fraction. Round its sample-size estimate up to the next multiple of 250.

The single holdout will use 19,000 consecutive spots, seeds 13,000,000–13,018,999 inclusive, with the production 20,000 advice draws. Each spot has a separate advice seed and truth stream. Cheap runouts are exact. Preflop truth uses 200,000 draws and carries a per-spot 95% Hoeffding bound of 0.304 percentage points.

### Synthetic table and policy model

Start every seat with 100 big blinds and blinds of 1/2. Draw 2 through 6 active opponents with weights 32, 31, 17, 12, and 8. Draw the decision street uniformly and assign each opponent one of the four policies uniformly. Hero posts the big blind and checks or calls until the decision. The small blind is the designated opener. Other seats can limp or fold before the small blind acts and can call or fold if a raise brings the action back. On completed postflop streets they can check behind or call or fold. The current street stops on Hero's first action. Prior wagering ends one chip short of stack exhaustion, so the sample requires no side pots. The generator conditions each dealt opponent and their policy draws on staying active, excluding every previously dealt card. It conditions on the board at the decision and gives each policy only cards visible when it acts.

The independent preflop score for a pocket pair is 18 + 1.15 × rank. For other hands it is high rank + 0.63 × low rank + 2.25 if suited + 0.55 × max(0, 4 − rank difference). Rank cutoffs use physical combos, keeping tied scores together. The three card-aware policies continue 98% of the time above their cutoff and 1.4% below. Facing a raise, they use 70% of their unraised cutoff fraction and continue 22% of the time in the hands between those two cutoffs. The card-blind policy continues 55% regardless of cards or the raise.

Postflop buckets in the table are strong made hand, draw, pair, and air. Evaluated hands use private card involvement for paired made hands. On the flop and turn, draws are four cards toward a flush or a missing rank in a five-rank straight that uses a hole rank. The card-aware call probabilities below are multiplied by 0.78 against bets larger than 0.8 pot for the draw, pair, and air buckets.

| Policy | Preflop cutoff | Preflop raise when eligible | Postflop bet probabilities | Postflop call probabilities |
| --- | ---: | ---: | --- | --- |
| Tight | 15% | 55% | .78, .45, .25, .04 | .98, .77, .35, .015 |
| Loose-passive | 50% | 12% | .32, .13, .11, .05 | .98, .94, .94, .12 |
| Aggressive | 35% | 82% | .94, .79, .72, .47 | .99, .87, .72, .20 |
| Card-blind | 55% fixed continuation | 35% | .37 in every bucket | .55 in every bucket |

A raise adds 4, 6, or 8 chips to the big blind with equal odds. The opener chooses postflop sizing uniformly from 0.35, 0.55, 0.75 and 1.1 pots, then the size is rounded and capped to leave chips behind. All public actions are recorded through the decision.

### Frozen implicit range

The implicit arm uses `heuristic_preflop_range(hero, action="call")` on every active seat postflop. It removes public board blockers. The action arm uses the existing tracker with the supplied street-by-street observations. The combined arm applies those observations on top of the call prior. Both implicit arms use the corresponding original behavior preflop. The dev comparison used these definitions and the holdout uses the same choices.
