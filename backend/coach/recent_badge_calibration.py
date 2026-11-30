"""Calibrate the Coach change badge with reproducible synthetic histories."""

from argparse import ArgumentParser
import json

import numpy as np

from .service import RECENT_CHANGE_POINTS, RECENT_MIN_CHANCES, RECENT_PROFILE_HANDS


def measure(rng, hands, chance_rate, original_rate, recent_rate, shifted_hands, repeats):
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
    return {"hands": hands, "chance_per_hand": chance_rate, "old_rate": original_rate,
            "new_rate": recent_rate, "shifted_hands": shifted_hands, "histories": repeats,
            "eligible_percent": 100 * float(eligible.mean()),
            "flagged_percent": 100 * float(flagged.mean())}


def run(repeats):
    rng = np.random.default_rng(20261201)
    scenarios = ((0.25, 0.25, 0), (0.50, 0.50, 0), (0.80, 0.80, 0),
                 (0.25, 0.70, 25), (0.25, 0.70, 50))
    return [measure(rng, hands, chance, old, new, shifted, repeats)
            for hands in (60, 180, 600) for chance in (0.3, 0.5, 0.8)
            for old, new, shifted in scenarios]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--histories", type=int, default=20000)
    args = parser.parse_args()
    if args.histories < 1:
        parser.error("histories must be positive")
    print(json.dumps({"seed": 20261201, "scenarios": run(args.histories)}, indent=2))


if __name__ == "__main__":
    main()
