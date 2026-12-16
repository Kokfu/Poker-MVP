from dataclasses import replace
from random import Random

import pytest

from multiway_engine import MultiwayHand
from multiway_engine.bots import BASELINES, choose
from multiway_engine.evaluate import (
    POSITIONS, REPORT_TYPE, default_configuration, play_group, report, run,
)
from simulation.actions import Action


@pytest.mark.parametrize("name", BASELINES)
@pytest.mark.parametrize("seat_count", [3, 4, 6])
def test_baseline_uses_observations_through_complete_hands(name, seat_count):
    for seed in range(5):
        hand = MultiwayHand([30] * seat_count, 1, 2, seed % seat_count, deck_seed=seed)
        policy = Random(seed + 5)
        state = hand.state
        while state.end is None:
            obs = hand.observe(state.actor)
            action = choose(name, obs, policy)
            assert action.type in obs.legal.actions
            state = hand.apply(obs.seat, action, state.revision)
        assert sum(hand.settle().net) == 0


@pytest.mark.parametrize("count", [3, 4, 6])
def test_seat_rotation_verifies_deals_and_collects_each_position(count, monkeypatch):
    from multiway_engine import evaluate

    candidate_seats = set()
    shown_cards = {}

    def policy(name, obs, rng):
        if obs.state.revision < count + 1:
            shown_cards.setdefault(obs.seat, obs.cards)
            assert shown_cards[obs.seat] == obs.cards
            if name == "equity":
                candidate_seats.add(obs.seat)
        return Action("check" if "check" in obs.legal.actions else "call")

    monkeypatch.setattr(evaluate, "choose", policy)
    config = replace(default_configuration(count, "equity", count, 1212), roster=("tight",) * (count - 1))
    group = play_group(config, 0)
    assert candidate_seats == set(range(count))
    assert len(set(shown_cards.values())) == count
    assert group.conserved == group.deals_verified == count
    assert group.illegal == group.fallbacks == 0
    document = report(config, [group])
    assert document["valid"]
    assert document["type"] == REPORT_TYPE
    assert tuple(document["performance"]) == (*POSITIONS[count], "overall")


def test_resume_matches_uninterrupted_result_and_refuses_different_settings(tmp_path):
    config = default_configuration(3, "tight", 19, 1212)
    checkpoint = tmp_path / "resumable.json"
    first = run(config, checkpoint, stop_after=2)
    assert len(first) == 2
    with pytest.raises(FileExistsError):
        run(config, checkpoint)
    with pytest.raises(ValueError, match="does not match"):
        run(replace(config, seed=123), checkpoint, resume=True)
    resumed = run(config, checkpoint, resume=True)
    clean = run(config, tmp_path / "clean.json")
    assert resumed[:len(first)] == first
    assert resumed == clean
    assert report(config, resumed) == report(config, clean)
    assert report(config, clean)["hands"] == 21


def test_evaluation_reports_bad_bot_before_performance(monkeypatch):
    from multiway_engine import evaluate

    monkeypatch.setattr(evaluate, "choose", lambda *_: Action("raise", 1))
    config = default_configuration(4, "legal-random", 4, 1976)
    result = report(config, [play_group(config, 0)])
    checks = result["diagnostics"]
    assert checks["illegal_actions"] == checks["fallbacks"] > 0
    assert checks["chip_conservation"] == {"passed": 4, "total": 4}
    assert checks["deal_integrity"] == {"passed": 4, "total": 4}
    assert result["performance"] is None
    assert not result["valid"]


def test_policy_random_draws_cannot_change_fixed_deals(monkeypatch):
    from multiway_engine import evaluate

    real = evaluate.choose
    seen = {}

    def policy(name, obs, rng):
        key = obs.seat, obs.state.street
        if key in seen:
            assert seen[key] == (obs.cards, obs.state.board)
        seen[key] = obs.cards, obs.state.board
        for _ in range(7):
            rng.getrandbits(64)
        return real(name, obs, rng)

    config = default_configuration(6, "equity", 6, 1212)
    with monkeypatch.context() as patch:
        patch.setattr(evaluate, "choose", policy)
        shifted = play_group(config, 0)
    initial = play_group(config, 0)
    assert shifted.deals_verified == initial.deals_verified == config.seats
    assert shifted.illegal == initial.illegal == 0
