from copy import copy
from random import Random

import pytest

from multiway_engine import MultiwayHand
from simulation.actions import Action


def play(hand, kind, target=None):
    return hand.apply(hand.state.actor, Action(kind, target), hand.state.revision)


def reach_flop(hand):
    while hand.state.street == "preflop":
        legal = hand.legal_actions(hand.state.actor)
        play(hand, "call" if "call" in legal.actions else "check")


@pytest.mark.parametrize("second_shove, reopens", [(200, True), (190, False)])
def test_cumulative_examples_and_seat_specific_reopening(second_shove, reopens):
    # Clockwise flop order: opener, shove to 150, caller, second shove.
    hand = MultiwayHand([900, 900, 250, 900, 100 + second_shove], 50, 100, 0, deck_seed=81)
    reach_flop(hand)
    assert hand.state.actor == 1
    play(hand, "bet", 100)
    play(hand, "all_in", 150)
    assert hand.state.last_full_raise == 100
    play(hand, "call")
    play(hand, "all_in", second_shove)
    play(hand, "call")  # Button closes its first turn.
    assert hand.state.actor == 1
    legal = hand.legal_actions(1)
    assert legal.call_price == second_shove - 100
    if reopens:
        assert legal.actions == ("fold", "call", "raise", "all_in")
        assert legal.min_target == 300
    else:
        assert legal.actions == ("fold", "call")
        with pytest.raises(ValueError):
            play(hand, "all_in")
    play(hand, "call")
    assert hand.state.actor == 3
    legal = hand.legal_actions(3)
    assert legal.call_price == second_shove - 150
    assert legal.actions == ("fold", "call")
    play(hand, "call")
    assert hand.state.street == "turn"
    assert hand.state.actor == 1


@pytest.mark.parametrize("stack, paid", [(60, 50), (55, 45)])
def test_exact_and_short_all_in_calls_remain_available_with_closed_raising(stack, paid):
    hand = MultiwayHand([400, stack, 60, 400], 5, 10, 0, deck_seed=9)
    reach_flop(hand)
    play(hand, "bet", 30)
    # A shove to 50 is short after an opening wager of 30 only if the
    # increment of 20 is measured against that 30-chip opening wager.
    play(hand, "all_in", 50)
    play(hand, "fold")
    play(hand, "call")
    assert hand.state.actor == 1
    legal = hand.legal_actions(1)
    assert legal.actions == ("fold", "all_in")
    assert legal.call_price == paid - 30
    assert legal.all_in_target == paid
    play(hand, "all_in")
    assert hand.state.seats[1].status == "all_in"
    assert hand.state.pot == 0
    assert hand.settle().contributions[1] == stack


def test_short_big_blind_keeps_nominal_wager_and_skips_all_in_seat():
    hand = MultiwayHand([80, 80, 6, 80], 5, 10, 0, deck_seed=17)
    assert hand.state.seats[2].status == "all_in"
    assert hand.state.pot == 11
    assert hand.state.wager == 10
    assert hand.state.actor == 3
    assert hand.legal_actions(3).min_target == 20
    play(hand, "call")
    play(hand, "call")
    assert hand.legal_actions(1).call_price == 5
    play(hand, "call")
    assert hand.state.street == "flop"
    assert hand.state.actor == 1
    play(hand, "check")
    assert hand.state.actor == 3


def test_single_active_seat_only_resolves_the_actual_blind():
    hand = MultiwayHand([80, 2, 6], 5, 10, 0, deck_seed=17)
    assert hand.state.wager == 10
    legal = hand.legal_actions(0)
    assert legal.actions == ("fold", "call")
    assert legal.call_price == 6
    play(hand, "call")
    assert hand.state.end == "showdown"
    assert len(hand.state.board) == 5


def test_short_opening_does_not_restore_a_checkers_raise_rights():
    hand = MultiwayHand([90, 90, 16, 90], 5, 10, 0, deck_seed=17)
    reach_flop(hand)
    play(hand, "check")
    play(hand, "all_in", 6)
    assert hand.legal_actions(3).min_target == 16
    play(hand, "call")
    play(hand, "call")
    assert hand.legal_actions(1).actions == ("fold", "call")


def fork(hand):
    # Public snapshots and dealt hands are immutable. Copy the mutable
    # per-hand containers so each alternative probes the same decision.
    branch = copy(hand)
    branch._seats = hand._seats.copy()
    branch._deck = hand._deck.copy()
    branch._pending = hand._pending.copy()
    branch._last_acted = hand._last_acted.copy()
    return branch


def advertised_actions(legal):
    for kind in legal.actions:
        if kind in ("bet", "raise"):
            for target in sorted({legal.min_target, legal.max_target, (legal.min_target + legal.max_target) // 2}):
                yield Action(kind, target)
        elif kind == "all_in":
            yield Action(kind, legal.all_in_target)
        else:
            yield Action(kind)


def assert_accounting(state, total):
    assert sum(seat.stack + seat.contribution for seat in state.seats) == total
    assert all(seat.stack >= 0 and 0 <= seat.street_commitment <= seat.contribution for seat in state.seats)


@pytest.mark.parametrize("seat_count", [3, 4, 5, 6])
def test_seeded_short_stack_sweep(seat_count):
    policy = Random(0x82CD + seat_count)
    for seed in range(10_000):
        stacks = [policy.randrange(1, 61) for _ in range(seat_count)]
        chips = sum(stacks)
        hand = MultiwayHand(stacks, 2, 5, seed % seat_count, deck_seed=seed, record_history=False)
        assert_accounting(hand.state, chips)
        for _ in range(100):
            state = hand.state
            if state.end:
                assert state.actor is None and not state.pending
                break
            legal = hand.legal_actions(state.actor)
            actions = tuple(advertised_actions(legal))
            selected = policy.choice(actions)
            for action in actions:
                branch = hand if action == selected and len(actions) == 1 else fork(hand)
                result = branch.apply(state.actor, action, state.revision)
                assert result.revision == state.revision + 1
                assert_accounting(result, chips)
                if action == selected:
                    next_hand = branch
            hand = next_hand
        else:
            pytest.fail(f"hand stalled: seats={seat_count}, seed={seed}")
