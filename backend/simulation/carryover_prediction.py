"""Score cumulative and discounted development reads on each next session."""

from argparse import ArgumentParser
from collections import defaultdict
import json
from math import log2
from pathlib import Path

from simulation.opponent_model import OpponentStats, STREETS
from solver.exploit import _pooled_street_stats

from .carryover import DECAY_HALF_LIFE_HANDS


READS = ("bet", "fold_to_bet", "raise_vs_bet")


def _score(rate, opportunities, occurrences):
    misses = opportunities - occurrences
    return -occurrences * log2(rate) - misses * log2(1 - rate)


def next_session_scores(rows, session_hands=60):
    """Use only preceding snapshots. Approximate hand decay at session boundaries."""
    if len(rows) < 2:
        raise ValueError("at least two session snapshots are required")
    if [row["session"] for row in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("session snapshots must be consecutive and ordered")
    retention = 0.5 ** (session_hands / DECAY_HALF_LIFE_HANDS)
    scores = defaultdict(lambda: [0, 0.0, 0.0])

    for orientation in ("a", "b"):
        previous = {street: {name: OpponentStats() for name in READS} for street in STREETS}
        decayed = {street: {name: OpponentStats() for name in READS} for street in STREETS}
        for row in rows:
            current = {street: {name: OpponentStats(**row["counts"][orientation][street][name])
                                for name in READS} for street in STREETS}
            past = {street: {name: stat.snapshot() for name, stat in reads.items()}
                    for street, reads in previous.items()}
            recent = {street: {name: stat.snapshot() for name, stat in reads.items()}
                      for street, reads in decayed.items()}
            for street in STREETS:
                old_prediction = _pooled_street_stats(past, street, READS)
                recent_prediction = _pooled_street_stats(recent, street, READS)
                for name in READS:
                    oldest = previous[street][name]
                    newest = current[street][name]
                    delta_n = newest.opportunities - oldest.opportunities
                    delta_k = newest.occurrences - oldest.occurrences
                    if not 0 <= delta_k <= delta_n:
                        raise ValueError(f"invalid cumulative count at session {row['session']}")
                    if row["session"] > 1 and delta_n > 0:
                        # An older sample with zero chances still has a neutral prior.
                        baseline = old_prediction[name].smoothed_frequency if name in old_prediction else 0.5
                        candidate = recent_prediction[name].smoothed_frequency if name in recent_prediction else 0.5
                        result = scores[(street, name)]
                        result[0] += delta_n
                        result[1] += _score(baseline, delta_n, delta_k)
                        result[2] += _score(candidate, delta_n, delta_k)
                    decay = decayed[street][name]
                    decay.opportunities = retention * decay.opportunities + delta_n
                    decay.occurrences = retention * decay.occurrences + delta_k
            previous = current

    return {"sessions": len(rows), "session_hands": session_hands, "half_life": DECAY_HALF_LIFE_HANDS,
            "results": [{"street": street, "read": name, "chances": count,
                         "cumulative_bits_per_chance": baseline / count,
                         "decayed_bits_per_chance": candidate / count,
                         "decay_minus_cumulative": (candidate - baseline) / count}
                        for (street, name), (count, baseline, candidate) in sorted(scores.items())]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", type=Path)
    args = parser.parse_args()
    with args.snapshots.open(encoding="utf-8") as source:
        rows = [json.loads(line) for line in source]
    print(json.dumps(next_session_scores(rows), indent=2))


if __name__ == "__main__":
    main()
