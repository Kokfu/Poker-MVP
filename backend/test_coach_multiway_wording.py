"""Explanation regressions on a guaranteed three-way split."""
import pytest

from coach.multiway import advise_multiway


def royal_board(to_call):
    return advise_multiway(["2s", "3h"], ["As", "Ks", "Qs", "Js", "Ts"], 2,
                           pot=65, to_call=to_call, iterations=100, seed=1)


def test_river_check_has_no_next_card():
    check = royal_board(0)
    assert check["action"] == "check"
    assert "Check" in check["reason"] and "next card" not in check["reason"]


def test_close_call_explains_the_shortfall_and_tolerance():
    call = royal_board(35)
    assert call["action"] == "call"
    assert call["equity"] == pytest.approx(1 / 3)
    assert call["required_equity"] == pytest.approx(.35)
    assert all(word in call["reason"] for word in ("33%", "below", "35%", "2 percentage points"))
    assert "enough" not in call["reason"]
    assert royal_board(36)["action"] == "fold"
    assert "below" not in royal_board(30)["reason"]
