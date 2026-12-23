"""The opt-in opponents with one human-like mistake each."""
from functools import lru_cache

import pytest

from simulation.bots import BOT_TYPES, OPT_IN_BOTS
from simulation.duplicate_evaluation import DuplicateConfig, _play_sessions, _same_deal
from simulation.engine import HandEngine
from simulation.evaluation import _bot
from simulation.leak_bots import LEAK_BOTS, LEAK_RATES, RAISES, leak_bot_name
from simulation.opponent_model import STREETS

HANDS = 600
NAMES = tuple(LEAK_BOTS)


@lru_cache(maxsize=None)
def played(name, foe="aggressive", hands=HANDS, first_seed=300_000):
    """Play fixed deals and return (decisions of ``name``, illegal actions, public action log)."""
    bot, other = _bot(name, 5, "opponent", 20), _bot(foe, 5, "strategy", 20)
    decisions, log, illegal = [], [], 0
    decide = bot.decide_decision

    def record(observation):
        action = decide(observation)
        decisions.append((observation.decision_state, observation.poker_features, action,
                          bot.last_explanation.hand_strength_category))
        return action

    bot.decide_decision = record
    for index in range(hands):
        engine = HandEngine(bot, other, stack=10_000, bb=100, seed=first_seed + index, hand_number=index + 1,
                            button="a" if index % 2 == 0 else "b", match_id="leak-test")
        result = engine.play()
        illegal += result["illegal_actions"]
        log.append(tuple((event.actor, event.applied_action, event.target_total) for event in result["history"].events))
        assert sum(result["stacks"].values()) == 20_000
    return decisions, illegal, log


def rate(name, spot, wanted, foe="aggressive"):
    """(share, count) of decisions in ``spot`` where the bot's action is in ``wanted``."""
    actions = [action.type for state, features, action, strength in played(name, foe)[0]
               if spot(state, features, strength)]
    return sum(action in wanted for action in actions) / max(len(actions), 1), len(actions)


def gap(name, spot, wanted, foe="aggressive"):
    """The bot's frequency minus the expert's on the same deals."""
    (leak, n), (expert, m) = rate(name, spot, wanted, foe), rate("expert", spot, wanted, foe)
    assert n >= 40 and m >= 40, f"too few spots: {n}, {m}"
    return leak - expert


def facing(street):
    return lambda s, f, strength: s.street == street and s.amount_to_call > 0


def raises_before(state):
    return sum(item.action in RAISES for item in state.hand_actions)


def test_bots_are_opt_in_only_and_defaults_are_unchanged():
    assert list(BOT_TYPES) == ["random", "tight", "aggressive", "equity", "expert", "adaptive", "range_expert", "solver",
                               "solver_adaptive", "solver_adaptive_gated", "solver_adaptive_sized"]
    names = {leak_bot_name(name, setting) for name in NAMES for setting in ("development", "holdout")}
    assert len(names) == 12 and set(OPT_IN_BOTS) == names | {"solver_adaptive_interpolated"}
    with pytest.raises(ValueError):
        leak_bot_name("expert", "holdout")


@pytest.mark.parametrize("name", NAMES)
def test_settings_are_named_moderate_and_different(name):
    rates = LEAK_RATES[name]
    assert set(rates) == {"development", "holdout"} and rates["development"] != rates["holdout"]
    assert all(0.3 <= value <= 0.8 for value in rates.values())
    for setting in rates:
        assert OPT_IN_BOTS[leak_bot_name(name, setting)](seed=1).rate == rates[setting]


@pytest.mark.parametrize("name", [leak_bot_name(name, setting) for name in NAMES for setting in ("development", "holdout")])
def test_actions_are_legal_and_repeatable(name):
    decisions, illegal, log = played(name, hands=200)
    assert illegal == 0
    for state, _, action, _ in decisions:
        assert action.type in state.legal_actions
        if action.type in {"bet", "raise"}:
            assert state.minimum_legal_target <= action.amount <= state.maximum_legal_target
    played.cache_clear()
    assert played(name, hands=200)[2] == log


@pytest.mark.parametrize("name", NAMES)
def test_play_uses_only_the_observation_and_not_the_deck(name):
    # The same observations give the same actions in a new bot that has no engine or deck.
    decisions, _, _ = played(name)
    from simulation.decision_state import DecisionObservation

    replayed = _bot(name, 5, "opponent", 20)
    for state, features, action, _ in decisions[:400]:
        assert replayed.decide_decision(DecisionObservation(state, features)) == action


@pytest.mark.parametrize("name", NAMES)
def test_short_stacks_stay_legal(name):
    for stack in (100, 150, 400, 1_500):
        bot, other = _bot(name, 9, "opponent", 20), _bot("aggressive", 9, "strategy", 20)
        for index in range(60):
            engine = HandEngine(bot, other, stack=stack, bb=100, seed=310_000 + index, hand_number=index + 1,
                                button="a" if index % 2 == 0 else "b", match_id="short")
            assert engine.play()["illegal_actions"] == 0


def test_station_calls_more_on_every_street():
    assert gap("leak_station", facing("preflop"), {"call"}) > 0.08
    # The station reaches later streets with weaker hands, so postflop percentages are not
    # comparable. Count calls over the same deals instead.
    for street in ("preflop", *STREETS):
        calls = {name: sum(action.type == "call" and state.street == street for state, _, action, _ in played(name)[0])
                 for name in ("leak_station", "expert")}
        assert calls["leak_station"] > 1.25 * calls["expert"] >= 25, (street, calls)
    # Give the expert the station's own spots: it must fold many that the station calls.
    from simulation.decision_state import DecisionObservation

    expert = _bot("expert", 5, "opponent", 20)
    called = {street: [] for street in ("preflop", *STREETS)}
    for state, features, action, _ in played("leak_station", hands=3_000)[0]:
        if state.amount_to_call > 0 and expert.decide_decision(DecisionObservation(state, features)).type == "fold":
            assert action.type in {"fold", "call"}
            called[state.street].append(action.type == "call")
    for street, values in called.items():
        assert len(values) >= 30, (street, len(values))
        assert 0.2 < sum(values) / len(values) < 0.7, (street, sum(values) / len(values))


def test_overfold_folds_medium_hands_on_later_streets_only():
    from simulation.leak_bots import MEDIUM_POSTFLOP

    later = lambda s, f, strength: s.street in {"turn", "river"} and s.amount_to_call > 0 and strength in MEDIUM_POSTFLOP
    assert gap("leak_overfold", later, {"fold"}) > 0.25
    assert abs(gap("leak_overfold", facing("preflop"), {"fold"})) < 0.03
    assert abs(gap("leak_overfold", facing("flop"), {"fold"})) < 0.05


def test_overbluff_bets_weak_hands_when_checked_to():
    weak = lambda s, f, strength: (f.is_postflop and s.amount_to_call == 0 and strength in {"air", "medium_showdown"}
                                   and bool(s.current_street_actions))
    assert gap("leak_overbluff", weak, {"bet"}, "tight") > 0.25
    assert abs(gap("leak_overbluff", facing("preflop"), {"fold"})) < 0.03


def test_honest_never_bluffs_and_raises_only_strong_hands():
    decisions, _, _ = played("leak_honest")
    raised = [strength for state, features, action, strength in decisions
              if features.is_postflop and action.type in RAISES and state.amount_to_call > 0]
    opened = [strength for state, features, action, strength in decisions
              if features.is_postflop and action.type in RAISES and state.amount_to_call == 0]
    assert raised and set(raised) == {"strong_made"}
    assert set(opened) <= {"strong_made", "strong_pair"}
    postflop_facing = lambda s, f, strength: f.is_postflop and s.amount_to_call > 0
    assert gap("leak_honest", postflop_facing, RAISES) < -0.08


def test_nit_folds_more_to_raises():
    raised = lambda s, f, strength: f.is_preflop and s.amount_to_call > 0 and raises_before(s) >= 1
    assert gap("leak_nit", raised, {"fold"}) > 0.08
    playable = lambda s, f, strength: raised(s, f, strength) and strength in {"strong", "medium_playable"}
    assert gap("leak_nit", playable, {"fold"}) > 0.25


def test_limper_limps_and_calls_more_and_raises_less():
    unopened = lambda s, f, strength: f.is_preflop and s.amount_to_call > 0 and raises_before(s) == 0
    assert gap("leak_limper", unopened, {"call"}) > 0.25
    assert gap("leak_limper", facing("preflop"), {"call"}) > 0.15
    assert gap("leak_limper", lambda s, f, strength: f.is_preflop, RAISES) < -0.05


def test_session_records_each_hand_without_changing_totals():
    config = DuplicateConfig(pairs=1, session_hands=12, seed_offset=330_000)
    for side in _play_sessions(config, "expert", "leak_station", config.seeds()[0]):
        assert len(side["nets"]) == 12 and sum(side["nets"]) == side["net"] and side["illegal"] == 0
    first, second = _play_sessions(config, "expert", "leak_limper", config.seeds()[0])
    assert all(_same_deal(x, y) for x, y in zip(first["deals"], second["deals"]))
