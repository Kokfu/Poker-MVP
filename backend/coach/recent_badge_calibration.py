"""Calibrate the Coach change badge with reproducible synthetic histories."""

from argparse import ArgumentParser
import json

import numpy as np

from .service import RECENT_CHANGE_POINTS, RECENT_MIN_CHANCES, RECENT_PROFILE_HANDS


def _wilson_bounds(successes, chances):
    n = np.maximum(chances, 1)
    proportion = successes / n
    z = 1.959963984540054
    denominator = 1 + z ** 2 / n
    center = (proportion + z ** 2 / (2 * n)) / denominator
    spread = z * np.sqrt(proportion * (1 - proportion) / n + z ** 2 / (4 * n ** 2)) / denominator
    return center - spread, center + spread


def measure(rng, hands, chance_rate, original_rate, recent_rate, shifted_hands, repeats, *, confirm=False):
    recent_hands = min(hands, RECENT_PROFILE_HANDS)
    older = rng.binomial(hands - recent_hands, chance_rate, size=repeats)
    unshifted = rng.binomial(recent_hands - shifted_hands, chance_rate, size=repeats)
    shifted = rng.binomial(shifted_hands, chance_rate, size=repeats)
    older_actions = rng.binomial(older, original_rate)
    recent_actions = rng.binomial(unshifted, original_rate) + rng.binomial(shifted, recent_rate)

    total_n, recent_n = older + unshifted + shifted, unshifted + shifted
    total_k = older_actions + recent_actions
    eligible = (recent_n >= RECENT_MIN_CHANCES) & (total_n >= RECENT_MIN_CHANCES)
    difference = np.abs(recent_actions * total_n - total_k * recent_n)
    flagged = eligible & (difference * 100 > RECENT_CHANGE_POINTS * recent_n * total_n)
    result = {"hands": hands, "chance_per_hand": chance_rate, "old_rate": original_rate,
              "new_rate": recent_rate, "shifted_hands": shifted_hands, "histories": repeats,
              "eligible_percent": 100 * float(eligible.mean()),
              "flagged_percent": 100 * float(flagged.mean())}
    if confirm:
        old_lo, old_hi = _wilson_bounds(older_actions, older)
        recent_lo, recent_hi = _wilson_bounds(recent_actions, recent_n)
        confirmed = flagged & (older >= RECENT_MIN_CHANCES) & ((recent_lo > old_hi) | (old_lo > recent_hi))
        result["confirmed_percent"] = 100 * float(confirmed.mean())
    return result


def run(repeats, *, confirm=False):
    rng = np.random.default_rng(20261201)
    scenarios = ((0.25, 0.25, 0), (0.50, 0.50, 0), (0.80, 0.80, 0),
                 (0.25, 0.70, 25), (0.25, 0.70, 50))
    return [measure(rng, hands, chance, old, new, shifted, repeats, confirm=confirm)
            for hands in (60, 180, 600) for chance in (0.3, 0.5, 0.8)
            for old, new, shifted in scenarios]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--histories", type=int, default=20000)
    parser.add_argument("--compare-confirmation", action="store_true",
                        help="also report the flag with disjoint Wilson intervals")
    args = parser.parse_args()
    if args.histories < 1:
        parser.error("histories must be positive")
    print(json.dumps({"seed": 20261201, "scenarios": run(args.histories, confirm=args.compare_confirmation)}, indent=2))


if __name__ == "__main__":
    main()
