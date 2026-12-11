import pytest

from multiway_engine import MultiwayHand
from multiway_engine import engine
from poker_analyzer import FULL_DECK, multiway_equity
from simulation.actions import Action


@pytest.mark.parametrize(("board", "holes"), [
    (("As", "Ks", "Qs", "Js", "Ts"), (("3c", "4d"), ("8s", "8h"), ("5c", "5d"))),
    (("Ah", "7d", "4c", "2s", "9c"), (("Ad", "As"), ("9d", "9h"), ("Kd", "Qd"), ("7h", "4h"))),
    (("5s", "6s", "7s", "2s", "Kc"), (("As", "9c"), ("Qs", "Js"), ("8s", "9s"), ("2d", "2h"), ("Kd", "Kh"))),
    (("Kc", "Kd", "7s", "7h", "2d"), (
        ("Qs", "Jh"), ("As", "4h"), ("7d", "9c"), ("2c", "2s"), ("Ac", "Qd"), ("3c", "6h"),
    )),
])
def test_fixed_boards_match_payout_shares_from_multiway_equity(monkeypatch, board, holes):
    count = len(holes)
    in_play = set(board) | {card for pair in holes for card in pair}
    remaining = [card for card in FULL_DECK if card not in in_play]
    order = (*range(1, count), 0)
    dealt = [holes[seat][round_index] for round_index in range(2) for seat in order]
    burns = [remaining.pop() for _ in range(3)]
    dealt.extend([burns[0], *board[:3], burns[1], board[3], burns[2], board[4]])

    class FixedOrder:
        def __init__(self, seed):
            assert seed == 1212

        def shuffle(self, cards):
            cards[:] = [*remaining, *reversed(dealt)]

    monkeypatch.setattr(engine, "Random", FixedOrder)
    hand = MultiwayHand([100] * count, 2, 4, 0, deck_seed=1212)
    state = hand.state
    while state.end is None:
        legal = hand.legal_actions(state.actor)
        state = hand.apply(
            state.actor, Action("check" if "check" in legal.actions else "call"), state.revision,
        )
    assert state.board == board
    assert hand.observe(0).revealed == tuple(enumerate(holes))
    [main] = hand.settle().layers
    payouts = dict(main.awards)
    for hero, cards in enumerate(holes):
        opponents = [((pair,), (1.0,)) for seat, pair in enumerate(holes) if seat != hero]
        fixed_equity = multiway_equity(
            list(cards), list(board), count - 1, iterations=4, seed=1212, opponent_ranges=opponents,
        )["equity"]
        assert payouts.get(hero, 0) == pytest.approx(fixed_equity * main.layer.amount)
