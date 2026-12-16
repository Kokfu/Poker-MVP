import json
from dataclasses import asdict

import pytest

from multiway_engine import MultiwayHand
from multiway_engine.history import HandHistory
from simulation.actions import Action


def play(hand, kind):
    hand.apply(hand.state.actor, Action(kind), hand.state.revision)


def check_down(hand):
    while hand.state.end is None:
        legal = hand.legal_actions(hand.state.actor)
        play(hand, "check" if "check" in legal.actions else "call")


@pytest.mark.parametrize("count", [3, 4, 5, 6])
def test_observations_only_include_own_cards_on_every_street(count):
    hand = MultiwayHand([100] * count, 2, 4, 0, deck_seed=92)
    private = [hand.observe(seat).cards for seat in range(count)]
    for street, length in [("preflop", 0), ("flop", 3), ("turn", 4), ("river", 5)]:
        assert hand.state.street == street
        while hand.state.street == street and hand.state.end is None:
            for seat in range(count):
                obs = hand.observe(seat)
                data = json.dumps(asdict(obs))
                assert obs.cards == private[seat]
                assert len(obs.state.board) == length
                assert not obs.revealed
                assert bool(obs.legal.actions) == (seat == hand.state.actor)
                assert not any(f'"{card}"' in data for rival, pair in enumerate(private) if rival != seat for card in pair)
                assert not any(f'"{card}"' in data for card in hand._deck)
            play(hand, "check" if "check" in hand.legal_actions(hand.state.actor).actions else "call")
    assert hand.observe(0).revealed == tuple(enumerate(private))


def test_history_roundtrip_and_backwards_without_future_or_folded_cards(tmp_path):
    hand = MultiwayHand([100] * 4, 2, 4, 0, deck_seed=72)
    folded = hand.observe(3).cards
    play(hand, "fold")
    check_down(hand)
    history = HandHistory.from_hand(hand)
    path = tmp_path / "multiway.json"
    history.write(path)
    reloaded = HandHistory.read(path)
    assert history == reloaded
    with pytest.raises(FileExistsError):
        history.write(path)
    with pytest.raises(IndexError):
        history.frame(-1)
    revealed = set(hand.observe(0).revealed)
    assert all(seat != 3 for seat, _ in revealed)
    assert reloaded.frame(len(reloaded.events) - 1).revealed == hand.observe(0).revealed
    showdown = next(i for i, e in enumerate(history.events) if e.kind == "showdown")
    for index in range(showdown - 1, -1, -1):
        frame = reloaded.frame(index)
        serialized = json.dumps(asdict(history.events[index]))
        assert frame.revealed == ()
        future = set(hand.state.board) - set(frame.state.board)
        hidden = {card for _, pair in revealed for card in pair}
        assert all(f'"{card}"' not in serialized for card in future | hidden | set(folded))
        assert frame.state == history.events[index].after
    assert len(reloaded.frame(0).state.board) == 0
    assert all(f'"{card}"' not in reloaded.to_json() for card in (*folded, *hand._deck))
    assert reloaded.events[-1].result == hand.result


def test_fold_history_reveals_no_hands():
    hand = MultiwayHand([100] * 3, 2, 4, 0, deck_seed=72)
    cards = [card for seat in range(3) for card in hand.observe(seat).cards]
    play(hand, "fold")
    play(hand, "fold")
    history = HandHistory.from_hand(hand)
    assert hand.observe(0).revealed == ()
    assert all(f'"{card}"' not in history.to_json() for card in cards)
    assert HandHistory.from_json(history.to_json()) == history


@pytest.mark.parametrize("tamper", ["schema", "deck", "board", "reveal", "chips", "award"])
def test_reader_rejects_privacy_and_accounting_tampering(tamper):
    hand = MultiwayHand([100] * 3, 2, 4, 0, deck_seed=72)
    check_down(hand)
    document = json.loads(HandHistory.from_hand(hand).to_json())
    events = document["events"]
    if tamper == "schema":
        document["schema"] = "1.0"
    elif tamper == "deck":
        events[0]["before"]["deck"] = ["As"]
    elif tamper == "board":
        events[0]["after"]["board"] = [hand.state.board[0]]
    elif tamper == "reveal":
        events[1]["revealed"] = [[0, list(hand.observe(0).cards)]]
    elif tamper == "chips":
        events[1]["after"]["seats"][0]["stack"] += 1
    else:
        events[-1]["result"]["layers"][0]["awards"][0][1] += 1
    with pytest.raises(ValueError):
        HandHistory.from_json(json.dumps(document))


def test_passive_observation_and_history_validation_before_settlement():
    hand = MultiwayHand([100] * 3, 2, 4, 0, deck_seed=1)
    for bad_seat in (-1, 3, True):
        with pytest.raises(ValueError):
            hand.observe(bad_seat)
    with pytest.raises(ValueError):
        HandHistory.from_hand(hand)
