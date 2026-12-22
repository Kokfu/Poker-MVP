"""Multiway version D on by default (December 19, 2026), =0 switches, and notes that stay true."""
import pytest
from fastapi.testclient import TestClient

import main
from coach.multiway import (DEFAULT_ITERATIONS, DEFAULT_ON_MAX_OPPONENTS, MIN_DEALS, PublicAction, advise_multiway,
                            implicit_enabled, ranges_enabled)
from poker_analyzer import multiway_equity

FLAGS = ("POKER_COACH_MULTIWAY_RANGES", "POKER_COACH_MULTIWAY_IMPLICIT")
FLOP = ["2c", "7h", "Jd"]
HERO = ["As", "Kh"]


@pytest.fixture()
def defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "coach.sqlite"))
    for name in FLAGS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize("ranges, implicit, expected", [
    (None, None, (True, True)),
    ("0", None, (False, True)),
    (None, "0", (True, False)),
    ("0", "0", (False, False)),
    ("1", "1", (True, True)),
    (" 0 ", "", (False, True)),
])
def test_both_settings_are_on_unless_set_to_zero(defaults, ranges, implicit, expected):
    for name, value in zip(FLAGS, (ranges, implicit)):
        if value is not None:
            defaults.setenv(name, value)
    assert (ranges_enabled(), implicit_enabled()) == expected
    settings = TestClient(main.app).get("/api/coach/multiway/settings").json()
    assert settings == {"opponent_actions": expected[0], "implicit_range": expected[1]}


def test_api_uses_version_d_by_default_and_each_zero_turns_its_part_off(defaults):
    client = TestClient(main.app)
    path = "/api/coach/multiway"
    flop = {"hero_cards": HERO, "board": FLOP, "opponents": 3, "pot": 150, "to_call": 50}
    action = {"seat": 2, "street": "flop", "action": "bet", "pot_fraction": 0.5}

    implicit_only = client.post(path, json=flop).json()
    assert [row["seat"] for row in implicit_only["opponent_ranges"]] == [1, 2, 3]
    combined = client.post(path, json={**flop, "actions": [action]})
    assert combined.status_code == 200
    assert combined.json()["opponent_ranges"][1] != implicit_only["opponent_ranges"][1]

    defaults.setenv("POKER_COACH_MULTIWAY_RANGES", "0")
    assert client.post(path, json={**flop, "actions": [action]}).status_code == 422
    ranges_off = client.post(path, json=flop).json()  # no seed through the API, so compare what was assumed
    assert (ranges_off["opponent_ranges"], ranges_off["note"]) == (implicit_only["opponent_ranges"], implicit_only["note"])

    defaults.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "0")
    assert "opponent_ranges" not in client.post(path, json=flop).json()


def act(seat, street="preflop", action="call"):
    return PublicAction(seat, street, action, None if street == "preflop" else 0.5)


# Each case: board, opponents, recorded actions, the IMPLICIT setting, and the seats that should get a range.
CASES = {
    "preflop, nothing entered": ([], 3, (), None, []),
    "preflop, every opponent entered": ([], 2, (act(1), act(2, action="raise")), None, [1, 2]),
    "preflop, some opponents entered": ([], 3, (act(2),), None, [2]),
    "flop, nothing entered": (FLOP, 3, (), None, [1, 2, 3]),
    "flop, every opponent entered": (FLOP, 2, (act(1), act(2, "flop", "bet")), None, [1, 2]),
    "flop, some opponents entered": (FLOP, 3, (act(2, "flop", "bet"),), None, [1, 2, 3]),
    "river, some opponents entered": (FLOP + ["9s", "Tc"], 4, (act(1), act(3, "turn", "bet")), None, [1, 2, 3, 4]),
    "flop, likely range off, some entered": (FLOP, 3, (act(2, "flop", "bet"),), "0", [2]),
    "flop, likely range off, nothing entered": (FLOP, 3, (), "0", []),
    "one opponent on the flop": (FLOP, 1, (), None, []),
    "seven opponents on the flop": (FLOP, 7, (act(3, "flop", "bet"),), None, [1, 2, 3, 4, 5, 6, 7]),
    "eight opponents on the flop": (FLOP, 8, (), None, []),
}


@pytest.mark.parametrize("case", CASES)
def test_note_matches_what_the_estimate_assumed(defaults, case):
    board, opponents, actions, implicit, ranged = CASES[case]
    if implicit is not None:
        defaults.setenv("POKER_COACH_MULTIWAY_IMPLICIT", implicit)
    result = advise_multiway(HERO, board, opponents, 100, 20, 200, 5, actions=actions)
    note = result["note"]
    assert [row["seat"] for row in result.get("opponent_ranges", ())] == ranged

    recorded = {action.seat for action in actions}
    # The likely (called-preflop) range is used, and claimed, only after the flop, with 2+ opponents, setting on.
    likely = bool(board) and 1 < opponents <= DEFAULT_ON_MAX_OPPONENTS and implicit is None
    assert ("could have called preflop" in note) == likely
    # Random hands are mentioned exactly when some opponent was left with a random (uniform) range.
    assert ("random hands" in note) == (len(ranged) < opponents)
    if actions:
        assert "recorded actions" in note.lower()
        partly = len(recorded) < opponents
        assert ("without recorded actions" in note or "For opponents with recorded actions" in note) == partly
    else:
        assert "recorded" not in note.lower()


def test_eight_opponents_keep_the_old_default(defaults):
    """D failed the 1.5 s limit with 8 opponents (autopilot/overnight/multiway-d-on-result-2026-12-19.md)."""
    assert DEFAULT_ON_MAX_OPPONENTS == 7
    client = TestClient(main.app)
    path = "/api/coach/multiway"
    settings = path + "/settings?opponents="
    assert client.get(settings + "7").json() == {"opponent_actions": True, "implicit_range": True}
    assert client.get(settings + "8").json() == {"opponent_actions": False, "implicit_range": False}
    assert client.get(settings + "9").status_code == 422
    assert (ranges_enabled(8), implicit_enabled(8), ranges_enabled(7), implicit_enabled(7)) == (False, False, True, True)

    eight = {"hero_cards": HERO, "board": FLOP, "opponents": 8, "pot": 150, "to_call": 50}
    action = {"seat": 8, "street": "flop", "action": "bet", "pot_fraction": 0.5}
    body = client.post(path, json=eight).json()
    assert "opponent_ranges" not in body and "random hands" in body["note"]
    assert client.post(path, json={**eight, "actions": [action]}).status_code == 422
    seven = client.post(path, json={**eight, "opponents": 7}).json()
    assert len(seven["opponent_ranges"]) == 7

    # As before December 19, setting exactly 1 still turns them on with 8 opponents.
    defaults.setenv("POKER_COACH_MULTIWAY_RANGES", "1")
    defaults.setenv("POKER_COACH_MULTIWAY_IMPLICIT", "1")
    assert client.get(settings + "8").json() == {"opponent_actions": True, "implicit_range": True}
    response = client.post(path, json={**eight, "actions": [action]})
    assert response.status_code == 200 and len(response.json()["opponent_ranges"]) == 8
    defaults.setenv("POKER_COACH_MULTIWAY_RANGES", "0")
    assert client.get(settings + "8").json() == {"opponent_actions": False, "implicit_range": True}


# Real hands from the December 19 timing run (32 pot-sized raises, 7 opponents) that ended in an error.
LONG_STREETS = ["preflop"] * 8 + ["flop"] * 8 + ["turn"] * 8 + ["river"] * 8
LONG = tuple(PublicAction(index % 7 + 1, street, "raise", 1.0) for index, street in enumerate(LONG_STREETS))
LONG_HAND = (["Kh", "Jd"], ["Ks", "5h", "As", "Jh", "6h"], 7, 1200, 550)


def test_long_hand_gives_advice_from_the_deals_it_found(defaults):
    result = advise_multiway(*LONG_HAND, seed=1, actions=LONG)
    assert MIN_DEALS <= result["iterations"] < DEFAULT_ITERATIONS
    assert f"used {result['iterations']:,} simulated deals instead of 20,000" in result["note"]
    # Seven raising opponents: a clear fold. Dropping the actions would say raise, so that is no safe fallback.
    assert result["action"] == "fold" and result["equity"] < 0.05
    assert advise_multiway(*LONG_HAND, 2_000, seed=1)["action"] == "raise"


def test_ordinary_hand_uses_every_deal_and_does_not_mention_it(defaults):
    result = advise_multiway(HERO, FLOP, 3, 100, 20, 2_000, 5, actions=(act(2, "flop", "bet"),))
    assert result["iterations"] == 2_000 and "simulated deals" not in result["note"]


def test_too_few_possible_deals_is_still_an_error():
    same = ([("2c", "2d")], [1.0])
    with pytest.raises(ValueError, match="overlap too heavily"):
        multiway_equity(HERO, FLOP, 2, 50, 1, opponent_ranges=[same, same], minimum=1)
    # Without a minimum, every requested deal is still required.
    rare = ([("2d", "2h"), ("3c", "3d")], [0.999, 0.001])
    with pytest.raises(ValueError, match="overlap too heavily"):
        multiway_equity(HERO, FLOP, 2, 500, 1, opponent_ranges=[rare, rare])
    partial = multiway_equity(HERO, FLOP, 2, 500, 1, opponent_ranges=[rare, rare], minimum=20)
    assert 20 <= partial["hands_checked"] < 500
    assert partial["win_rate"] + partial["tie_rate"] + partial["loss_rate"] == pytest.approx(1)
