from math import log2

import pytest

from simulation.carryover_prediction import READS, next_session_scores
from simulation.opponent_model import STREETS


def snapshot(session, n, k):
    reads = {street: {read: {"opportunities": 0, "occurrences": 0} for read in READS}
             for street in STREETS}
    reads["flop"]["bet"] = {"opportunities": n, "occurrences": k}
    return {"session": session, "counts": {"a": reads, "b": reads}}


def test_score_uses_only_prior_sessions_in_both_orientations():
    report = next_session_scores([snapshot(1, 4, 3), snapshot(2, 7, 3)])
    row, = report["results"]

    assert row["chances"] == 6
    assert row["cumulative_bits_per_chance"] == pytest.approx(log2(3))
    assert row["decay_minus_cumulative"] == 0


def test_next_session_scoring_requires_ordered_monotone_counts():
    with pytest.raises(ValueError, match="consecutive"):
        next_session_scores([snapshot(1, 4, 3), snapshot(3, 7, 3)])
    with pytest.raises(ValueError, match="invalid cumulative count"):
        next_session_scores([snapshot(1, 4, 3), snapshot(2, 3, 3)])
