from dataclasses import FrozenInstanceError

import pytest

from multiway_engine import MultiwayHand, next_button
from simulation.actions import Action


def play(hand, action, amount=None):
    return hand.apply(hand.state.actor, Action(action, amount), hand.state.revision)


@pytest.mark.parametrize("seat_count", [3, 4, 5, 6])
def test_blinds_and_turn_order_for_every_button(seat_count):
    for button in range(seat_count):
        hand = MultiwayHand([100] * seat_count, 2, 4, button, deck_seed=31)
        small, big = (button + 1) % seat_count, (button + 2) % seat_count
        assert (hand.state.small_blind_seat, hand.state.big_blind_seat) == (small, big)
        assert next_button(button, seat_count) == small
        assert [seat.contribution for seat in hand.state.seats] == [
            2 if index == small else 4 if index == big else 0
            for index in range(seat_count)
        ]
        for offset in range(1, seat_count + 1):
            assert hand.state.actor == (big + offset) % seat_count
            play(hand, "check" if offset == seat_count else "call")
        for street, board_size in [("flop", 3), ("turn", 4), ("river", 5)]:
            assert hand.state.street == street
            assert len(hand.state.board) == board_size
            for offset in range(1, seat_count + 1):
                assert hand.state.actor == (button + offset) % seat_count
                play(hand, "check")
        assert hand.state.end == "showdown"
        assert hand.state.actor is None


@pytest.mark.parametrize("seat_count", [3, 4, 5, 6])
def test_folded_seats_skip_turns_and_positions_keep_the_original_button(seat_count):
    hand = MultiwayHand([100] * seat_count, 2, 4, 0, deck_seed=7)
    for offset in range(3, seat_count + 3):
        assert hand.state.actor == offset % seat_count
        play(hand, "fold" if offset < seat_count + 1 else "call" if offset == seat_count + 1 else "check")
    assert hand.state.button == 0
    assert hand.state.street == "flop"
    assert hand.state.actor == 1
    assert hand.state.seats[0].status == "folded"
    play(hand, "check")
    assert hand.state.actor == 2
    play(hand, "check")
    assert hand.state.street == "turn"
    assert hand.state.actor == 1


def test_bounds_are_inclusive_street_totals_and_reset_by_street():
    hand = MultiwayHand([37, 60, 91], 5, 10, 0, deck_seed=7)
    before = hand.state
    legal = hand.legal_actions(0)
    assert (legal.call_price, legal.min_target, legal.max_target, legal.all_in_target) == (10, 20, 37, 37)
    for action in (Action("raise", 19), Action("raise", 38), Action("raise", True),
                   Action("all_in", 36), Action("check"), Action("call", 10)):
        with pytest.raises(ValueError):
            hand.apply(0, action, before.revision)
        assert hand.state == before
    assert not hand.legal_actions(1).actions
    with pytest.raises(ValueError, match="unavailable"):
        hand.apply(1, Action("call"), before.revision)
    with pytest.raises(ValueError, match="revision"):
        hand.apply(0, Action("call"), before.revision + 1)
    with pytest.raises(FrozenInstanceError):
        before.seats[0].stack = 0

    play(hand, "raise", 20)
    assert hand.state.seats[0].street_commitment == 20
    legal = hand.legal_actions(1)
    assert (legal.call_price, legal.min_target, legal.max_target) == (15, 30, 60)
    play(hand, "call")
    assert hand.state.seats[1].stack == 40
    play(hand, "call")
    assert hand.state.wager == 0
    assert len(hand.state.board) == 3
    legal = hand.legal_actions(1)
    assert (legal.min_target, legal.max_target) == (10, 40)
    play(hand, "bet", 40)
    assert hand.state.seats[1].status == "all_in"
    assert hand.state.seats[1].contribution == 60
    assert hand.state.seats[1].street_commitment == 40


@pytest.mark.parametrize(
    "stacks, small, big, button",
    [([100, 100], 1, 2, 0), ([100] * 7, 1, 2, 0), ([1, 0, 2], 1, 2, 0),
     ([True, 2, 2], 1, 2, 0), ([100] * 3, 2, 2, 0), ([100] * 3, 1, 2, -1)],
)
def test_invalid_table_parameters(stacks, small, big, button):
    with pytest.raises(ValueError):
        MultiwayHand(stacks, small, big, button, deck_seed=1)
