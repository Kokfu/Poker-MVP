from collections import Counter
from random import Random

import pytest

from multiway_engine import MultiwayHand
from multiway_engine.settlement import award_layers, layers_for
from poker_analyzer import EVALUATOR
from simulation.actions import Action


def play(hand, kind, target=None):
    return hand.apply(hand.state.actor, Action(kind, target), hand.state.revision)


def test_design_side_pot_with_folded_contribution_and_unmatched_refund():
    layers = layers_for([500, 300, 100, 300], {0, 1, 2})
    assert [(layer.cap, layer.amount, layer.eligible) for layer in layers] == [
        (100, 400, (0, 1, 2)), (300, 600, (0, 1)), (500, 200, (0,)),
    ]
    main, side, refund = award_layers(layers, {0: 100, 1: 50, 2: 10}, [1, 2, 3, 0])
    assert main.awards == ((2, 400),)
    assert side.awards == ((1, 600),)
    assert refund.awards == ((0, 200),)
    assert refund.refund_to == 0


def test_tie_and_odd_chips_are_awarded_independently_per_layer():
    layers = layers_for([4, 4, 1, 4, 4], {0, 1, 2})
    main, side = award_layers(layers, {0: 1, 1: 1, 2: 10}, [1, 2, 3, 4, 0])
    assert main.awards == ((1, 3), (0, 2))
    assert side.awards == ((1, 6), (0, 6))
    layers = layers_for([5, 5, 2, 5, 1], {0, 1, 2})
    main, middle, side = award_layers(layers, {0: 1, 1: 1, 2: 10}, [1, 2, 3, 4, 0])
    assert main.awards == ((1, 3), (0, 2))
    assert middle.awards == ((1, 2), (0, 2))
    assert side.awards == ((1, 5), (0, 4))


def test_uncontested_hand_pays_and_clears_once_without_runout():
    hand = MultiwayHand([100, 100, 100], 5, 10, 0, deck_seed=3)
    with pytest.raises(ValueError, match="in progress"):
        hand.settle()
    play(hand, "fold")
    state = play(hand, "fold")
    result = hand.settle()
    assert result is hand.settle()
    assert state.end == "fold"
    assert state.board == ()
    assert state.pending == ()
    assert state.pot == state.wager == 0
    assert all(s.street_commitment == s.contribution == 0 for s in state.seats)
    assert result.final_stacks == (100, 95, 105)
    assert result.net == (0, -5, 5)


def test_runout_from_all_in_blinds_settles_side_pot_and_scores_each_hand_once(monkeypatch):
    calls = []
    score = EVALUATOR.score

    def count(hole, board):
        calls.append(tuple(hole))
        return score(hole, board)

    monkeypatch.setattr(EVALUATOR, "score", count)
    hand = MultiwayHand([25, 2, 8], 5, 10, 0, deck_seed=94)
    state = play(hand, "call")
    assert state.end == "showdown"
    assert len(state.board) == len(set(state.board)) == 5
    assert len(calls) == len(set(calls)) == 3
    assert state.actor is None and state.pot == 0
    assert [layer.layer.amount for layer in hand.settle().layers] == [6, 12]
    assert sum(hand.settle().final_stacks) == 35
    assert sum(hand.settle().net) == 0


def reference_payouts(contributions, scores, button):
    # Enumerate physical chip heights, then group equal ownership before splits.
    groups = Counter(
        tuple(seat for seat, paid in enumerate(contributions) if paid > height)
        for height in range(max(contributions))
    )
    payouts = [0] * len(contributions)
    for owners, height_count in groups.items():
        award = len(owners) * height_count
        if len(owners) == 1:
            payouts[owners[0]] += award
            continue
        low = min(scores[seat] for seat in owners if seat in scores)
        winners = sorted(
            [seat for seat in owners if scores.get(seat) == low],
            key=lambda seat: (seat - button - 1) % len(contributions),
        )
        for individual_chip in range(award):
            payouts[winners[individual_chip % len(winners)]] += 1
    return payouts


def settled_trace(seed, seat_count):
    policy = Random(seed ^ 0x237D)
    stacks = [policy.randrange(1, 32) for _ in range(seat_count)]
    hand = MultiwayHand(stacks, 2, 5, seed % seat_count, deck_seed=seed, record_history=False)
    trace = [hand.state]
    for _ in range(200):
        state = trace[-1]
        if state.end:
            return hand, trace
        legal = hand.legal_actions(state.actor)
        kind = policy.choice(legal.actions)
        target = policy.randint(legal.min_target, legal.max_target) if kind in ("bet", "raise") else None
        trace.append(play(hand, kind, target))
    pytest.fail(f"settlement stalled: seed {seed}, seats {seat_count}")


@pytest.mark.parametrize("seat_count", [3, 4, 5, 6])
def test_50k_random_settlements_against_reference(seat_count):
    for seed in range(12_500):
        hand, trace = settled_trace(seed, seat_count)
        end = trace[-1]
        scores = {
            i: EVALUATOR.score(list(hand._holes[i]), list(end.board)) if end.end == "showdown" else 0
            for i, seat in enumerate(end.seats) if seat.status != "folded"
        }
        result = hand.settle()
        payouts = reference_payouts(result.contributions, scores, end.button)
        assert result.net == tuple(payout - paid for payout, paid in zip(payouts, result.contributions, strict=True))
        assert result.final_stacks == tuple(seat.stack for seat in end.seats)
        assert sum(result.net) == 0
        if seed < 128:
            second, repeat = settled_trace(seed, seat_count)
            assert trace == repeat and result == second.settle()
