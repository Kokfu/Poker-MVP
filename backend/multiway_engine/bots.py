"""Small study baselines that consume only a seat's observation."""

from random import Random

from poker_analyzer import EVALUATOR, RANK_VALUE, multiway_equity
from simulation.actions import Action

from .engine import Observation

BASELINES = ("legal-random", "tight", "equity")


def passive(obs: Observation, *, continue_hand: bool) -> Action:
    legal = obs.legal.actions
    if "check" in legal:
        return Action("check")
    if continue_hand and "call" in legal:
        return Action("call")
    if continue_hand and obs.legal.all_in_target is not None:
        commitment = obs.state.seats[obs.seat].street_commitment
        if obs.legal.all_in_target == commitment + obs.legal.call_price:
            return Action("all_in")
    return Action("fold")


def _raise_or_continue(obs: Observation, aggressive: bool, continue_hand: bool) -> Action:
    legal = obs.legal
    if aggressive and legal.min_target is not None:
        kind = "bet" if "bet" in legal.actions else "raise"
        return Action(kind, legal.min_target)
    return passive(obs, continue_hand=continue_hand)


def choose(name: str, obs: Observation, rng: Random) -> Action:
    if not obs.legal.actions:
        raise ValueError("baseline received an observation without an action")
    if name == "legal-random":
        kind = rng.choice(obs.legal.actions)
        target = rng.randint(obs.legal.min_target, obs.legal.max_target) if kind in ("bet", "raise") else None
        return Action(kind, target)
    if name == "tight":
        if obs.state.street == "preflop":
            high, low = sorted((RANK_VALUE[card[0]] for card in obs.cards), reverse=True)
            suited = obs.cards[0][1] == obs.cards[1][1]
            strong = high == low and high >= 10
            playable = high == low or (high >= 12 and low >= 10 and suited)
        else:
            score = EVALUATOR.score(list(obs.cards), list(obs.state.board))
            strong, playable = score <= 1609, score <= 3325  # Straight-plus or two-pair-plus.
        return _raise_or_continue(obs, strong, playable)
    if name == "equity":
        others = sum(
            index != obs.seat and seat.status != "folded"
            for index, seat in enumerate(obs.state.seats)
        )
        equity = multiway_equity(
            list(obs.cards), list(obs.state.board), others, iterations=12, seed=rng.getrandbits(64),
        )["equity"]
        price = obs.legal.call_price
        cap = obs.state.seats[obs.seat].contribution + price
        contestable = sum(min(seat.contribution, cap) for seat in obs.state.seats)
        required = price / (contestable + price) if price else 0.0
        return _raise_or_continue(obs, equity >= max(0.45, 1.5 / (others + 1)), equity >= required)
    raise ValueError(f"unknown multiway baseline {name!r}")
