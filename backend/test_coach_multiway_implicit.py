"""Compatibility and action overlays for implicit multiway priors."""
import hashlib
import json
from math import comb

import pytest
from fastapi.testclient import TestClient

import main
from coach.multiway import PublicAction, advise_multiway


# Canonical JSON hashes from d8a16f1, with both feature flags off.
@pytest.mark.parametrize("board, expected", [
    ([], "17b5f577aff760be266c3647a35d902aaf87bb937e5eb55bf35ec314a653bdfc"),
    (["2c", "7h", "Jd"], "67ff224939b45bc3342960fe49b00971910a00b1bdef5c20251e5e8718d1458e"),
    (["2c", "7h", "Jd", "9s"], "cda449a8d94a1c607381e10c9a52852bbcd4ffd9b703237767f9c51325297204"),
    (["2c", "7h", "Jd", "9s", "Tc"], "083bbbf2843fe521b616230eaab3673056e1df2675b96da57a0316265116d399"),
])
def test_no_action_compatibility(board, expected, monkeypatch):
    monkeypatch.setenv("POKER_COACH_MULTIWAY_RANGES", "1")
    monkeypatch.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "0" if board else "1")
    result = advise_multiway(["As", "Kh"], board, 3, 65, 22, 175, 902)
    encoded = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(encoded).hexdigest() == expected


@pytest.mark.parametrize("board", [
    ["2c", "7h", "Jd"],
    ["2c", "7h", "Jd", "9s"],
    ["2c", "7h", "Jd", "9s", "Tc"],
])
def test_implicit_ranges_narrow_postflop_and_allow_action_overlay(board, monkeypatch):
    monkeypatch.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "1")
    args = (["As", "Kh"], board, 3, 65, 22, 175, 902)
    initial = advise_multiway(*args)
    assert [row["seat"] for row in initial["opponent_ranges"]] == [1, 2, 3]
    assert all(0 < row["effective_combos"] < comb(50 - len(board), 2) for row in initial["opponent_ranges"])
    assert "called preflop" in initial["note"]

    action = PublicAction(2, "flop", "bet", 1.0)
    combined = advise_multiway(*args, actions=(action,))
    untouched = [0, 2]
    for index in untouched:
        assert combined["opponent_ranges"][index] == initial["opponent_ranges"][index]
    assert combined["opponent_ranges"][1] != initial["opponent_ranges"][1]
    assert "For opponents with recorded actions, those actions further narrow the range" in combined["note"]

    monkeypatch.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "0")
    actions_only = advise_multiway(*args, actions=(action,))
    assert actions_only["opponent_ranges"][0] != combined["opponent_ranges"][1]


def test_multiway_settings_are_independent(monkeypatch):
    client = TestClient(main.app)
    path = "/api/coach/multiway/settings"
    monkeypatch.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "1")
    monkeypatch.setenv("POKER_COACH_MULTIWAY_RANGES", "0")
    assert client.get(path).json() == {"opponent_actions": False, "implicit_range": True}
    monkeypatch.setenv("POKER_COACH_MULTIWAY_RANGES", "1")
    assert client.get(path).json() == {"opponent_actions": True, "implicit_range": True}


def test_implicit_flag_preserves_one_opponent(monkeypatch):
    args = (["As", "Kh"], ["2c", "7h", "Jd"], 1, 65, 22, 175, 902)
    monkeypatch.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "0")
    baseline = advise_multiway(*args)
    monkeypatch.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "1")
    assert advise_multiway(*args) == baseline
