import json

from simulation.agent_profiles import encode_profiles, restore_profiles
from simulation.carryover import CarryoverResearch
from simulation.duplicate_evaluation import DuplicateConfig, play_duplicate_pair
from solver.exploit import CONFIDENCE_WEIGHT, LOW_CONFIDENCE_WEIGHT, _weight


def _run(research=None, *, resume=False):
    config = DuplicateConfig(pairs=2, session_hands=4, seed_offset=230_000)
    profiles = restore_profiles(None)
    pairs = []
    for seed in config.seeds():
        if resume:
            profiles = restore_profiles(json.loads(json.dumps(encode_profiles(profiles))))
        options = {} if research is None else {"research": research}
        diagnostics = {}
        pair = play_duplicate_pair(config, "solver_adaptive", "expert", seed, learning=profiles,
                                   diagnostics=diagnostics, **options)
        pairs.append((pair, diagnostics))
    return pairs, profiles


def test_flags_off_and_long_window_reproduce_all_hands():
    baseline, profiles = _run()
    assert _run(CarryoverResearch()) == (baseline, profiles)
    pairs, windowed = _run(CarryoverResearch(window=8), resume=True)
    assert pairs == baseline
    for seat in profiles:
        assert windowed[seat].models == profiles[seat].models
        assert windowed[seat].showdowns == profiles[seat].showdowns


def test_window_keeps_exact_public_actions_and_showdown_evidence_across_sessions():
    from simulation.opponent_model import OpponentModel
    from solver.showdown import ShowdownModel

    research = CarryoverResearch(window=3, weights="capped")
    pairs, profiles = _run(research, resume=True)
    assert _run(research) == (pairs, profiles)
    for seat, profile in profiles.items():
        assert [hand.hand_number for hand in profile.window_hands] == [2, 3, 4]
        opponent = "b" if seat == "a" else "a"
        actions = OpponentModel(opponent)
        showdown = ShowdownModel()
        for hand in profile.window_hands:
            actions.update(hand)
            showdown.observe(hand, opponent)
        assert profile.models[opponent] == actions
        assert profile.showdowns[seat] == showdown
        assert profile.models[seat].hands_observed == 8


def test_low_weight_table_scales_confidence_to_quarter_maximum():
    assert LOW_CONFIDENCE_WEIGHT == {"very_low": 0, "low": .10, "medium": .18, "high": .25}
    for level, weight in CONFIDENCE_WEIGHT.items():
        assert _weight([(level, 100)], "low") == round(weight * (.25 / .75), 2)
