"""Multiway equity-and-pot-odds advice with optional public action likelihoods."""
from __future__ import annotations

from dataclasses import dataclass
from os import getenv
from typing import Any

from poker_analyzer import EVALUATOR, FULL_DECK, detect_draws, multiway_equity, starting_hand_label  # noqa: F401 (re-exported)
from poker_analyzer import MAX_OPPONENTS, MIN_OPPONENTS
from simulation.range_intelligence import PublicRangeTracker, RangeUpdater, WeightedRange, heuristic_preflop_range

DEFAULT_ITERATIONS = 20_000
# Many strong actions can leave few deals that fit together. This many are still enough for advice: the
# standard error is at most 1.6 percentage points. Ignoring the actions instead would badly overstate equity.
MIN_DEALS = 1_000
BOARD_AT_STREET = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}
MAX_PUBLIC_ACTIONS = 32


@dataclass(frozen=True)
class PublicAction:
    seat: int
    street: str
    action: str
    pot_fraction: float | None = None


# Version D (both settings) failed the 1.5 s p95 limit with 8 opponents on December 19, 2026 (7 was a
# borderline pass): see autopilot/overnight/multiway-d-on-result-2026-12-19.md. Above this count the old
# default stays: both settings are off unless set to exactly "1".
DEFAULT_ON_MAX_OPPONENTS = 7


def _setting_on(name: str, opponents: int | None) -> bool:
    """On unless set to 0 ("version D", on by default since December 19, 2026), up to DEFAULT_ON_MAX_OPPONENTS."""
    value = getenv(name)
    if opponents is not None and opponents > DEFAULT_ON_MAX_OPPONENTS:
        return value == "1"
    return value is None or value.strip() != "0"


def ranges_enabled(opponents: int | None = None) -> bool:
    """Whether entered opponent actions are accepted; `opponents=None` means a count where D is on by default."""
    return _setting_on("POKER_COACH_MULTIWAY_RANGES", opponents)


def implicit_enabled(opponents: int | None = None) -> bool:
    return _setting_on("POKER_COACH_MULTIWAY_IMPLICIT", opponents)


def _opponent_ranges(hero, board, opponents, actions, *, implicit=False):
    prior = heuristic_preflop_range(hero, action="call") if implicit else None
    trackers = {}
    previous_count = 0
    for event in actions:
        count = BOARD_AT_STREET[event.street]
        if not 1 <= event.seat <= opponents:
            raise ValueError("action seat is outside the active opponents")
        if not previous_count <= count <= len(board):
            raise ValueError("actions must be in street order and have the required public board cards")
        previous_count = count
        if event.seat not in trackers:
            if prior is None:
                trackers[event.seat] = PublicRangeTracker.uniform(hero)
            else:
                trackers[event.seat] = PublicRangeTracker(tuple(hero), prior, RangeUpdater())
        tracker = trackers[event.seat]
        if count == 0 and event.action in ("call", "limp"):
            likelihood = dict(heuristic_preflop_range(hero, action=event.action).weights)
            tracker.weighted_range = WeightedRange(tuple(
                (combo, weight * likelihood[combo]) for combo, weight in tracker.weighted_range.weights
            )).normalized()
        else:
            tracker.observe(event.action, board[:count], event.pot_fraction)

    def prepare(tracker):
        tracker.sync_board(board)
        tracker.assert_invariants(board)
        combos, weights = zip(*tracker.weighted_range.weights)
        distribution = ([combo.cards for combo in combos], weights)
        effective_combos = round(1 / sum(weight**2 for weight in weights), 1)
        return distribution, effective_combos

    prepared = {seat: prepare(tracker) for seat, tracker in trackers.items()}
    if prior is not None and len(prepared) < opponents:
        # Seats without recorded actions share the same board-conditioned prior.
        unobserved = prepare(PublicRangeTracker(tuple(hero), prior, RangeUpdater()))
        for seat in range(1, opponents + 1):
            prepared.setdefault(seat, unobserved)

    distributions = []
    summary = []
    for seat, (distribution, effective_combos) in sorted(prepared.items()):
        distributions.append(distribution)
        summary.append({"seat": seat, "effective_combos": effective_combos})
    return distributions, summary


def _note(opponents: int, actions: tuple[PublicAction, ...], *, implicit: bool) -> str:
    """Say what the estimate assumed for this request: every sentence must hold for every opponent."""
    recorded = {action.seat for action in actions}
    unrecorded = len(recorded) < opponents
    if implicit:
        if not actions:
            return ("The estimate gives more weight to hands that could have called preflop, "
                    "and compares showdown equity with pot odds.")
        return ("The estimate gives more weight to hands that could have called preflop. "
                + ("For opponents with recorded actions, those actions further narrow the range"
                   if unrecorded else "Recorded actions further narrow each opponent's range")
                + ", using only the cards visible at the time. "
                "The estimate compares showdown equity with pot odds.")
    if not actions:
        return ("Multiway advice uses equity against random hands and pot odds only. Players who stay in a pot "
                "usually hold better than random hands, so treat close spots more cautiously.")
    return ("Recorded actions narrow each acting opponent's range, using only the cards visible at the time. "
            + ("Opponents without recorded actions are treated as holding random hands. " if unrecorded else "")
            + "The estimate compares showdown equity with pot odds.")


def advise_multiway(hero: list[str], board: list[str], opponents: int, pot: float, to_call: float,
                    iterations: int = DEFAULT_ITERATIONS, seed: int | None = None, *,
                    actions: tuple[PublicAction, ...] = ()) -> dict[str, Any]:
    cards = list(hero) + list(board)
    if len(hero) != 2:
        raise ValueError("enter exactly two hero cards")
    if len(board) not in (0, 3, 4, 5):
        raise ValueError("the board must have 0, 3, 4, or 5 cards")
    if any(card not in FULL_DECK for card in cards):
        raise ValueError("cards use notation like As, Kd, Th, 7c")
    if len(set(cards)) != len(cards):
        raise ValueError("duplicate cards are not allowed")
    if pot < 0 or to_call < 0:
        raise ValueError("pot and amount to call cannot be negative")

    if not MIN_OPPONENTS <= opponents <= MAX_OPPONENTS:
        raise ValueError(f"opponents must be {MIN_OPPONENTS}-{MAX_OPPONENTS}")

    implicit = opponents >= 2 and bool(board) and implicit_enabled(opponents)
    distributions, summary = _opponent_ranges(hero, board, opponents, actions, implicit=implicit)
    result = multiway_equity(list(hero), list(board), opponents, iterations, seed, opponent_ranges=distributions,
                             minimum=min(MIN_DEALS, iterations))
    dealt = result["hands_checked"]
    equity = result["equity"]
    fair_share = 1 / (opponents + 1)
    required = 0.0 if to_call == 0 else to_call / (pot + to_call)
    if to_call == 0:
        strong = equity >= min(0.6, 2 * fair_share)
        action = "bet" if strong else "check"
        reason = (
            f"Your estimated equity against {opponents} {'hand' if opponents == 1 else 'hands'} is {equity:.0%}, "
            f"well above an even share ({fair_share:.0%}). Bet for value." if strong else
            f"Your {equity:.0%} is not far enough above an even share ({fair_share:.0%}) to bet into {opponents} "
            f"{'player' if opponents == 1 else 'players'}. "
            + ("Check. The board is complete." if len(board) == 5 else "Check and see the next card.")
        )
    elif equity < required - 0.02:
        action = "fold"
        reason = f"Calling {to_call:g} into {pot:g} needs {required:.0%} equity; you have about {equity:.0%}."
    elif equity < required + 0.10:
        action = "call"
        if equity < required:
            reason = (
                f"Your estimated {equity:.0%} equity is below the {required:.0%} needed to break even "
                f"when calling {to_call:g} into {pot:g}. The Coach still suggests calling because "
                "the shortfall is within 2 percentage points."
            )
        else:
            reason = f"Calling {to_call:g} into {pot:g} needs {required:.0%} equity; your {equity:.0%} is enough to call."
    else:
        action = "raise"
        reason = f"Your {equity:.0%} is far above the {required:.0%} a call needs. Raise for value."

    note = _note(opponents, actions, implicit=implicit)
    if dealt < iterations:
        note += (f" The assumed hands rarely fit together, so this used {dealt:,} simulated deals instead of "
                 f"{iterations:,} and is less precise.")

    return {
        "opponents": opponents,
        "equity": equity,
        "win_rate": result["win_rate"],
        "tie_rate": result["tie_rate"],
        "fair_share": fair_share,
        "required_equity": required,
        "action": action,
        "reason": reason,
        "hand_label": starting_hand_label(list(hero)) if not board else EVALUATOR.category(list(hero), list(board)),
        "draws": detect_draws(list(hero), list(board)) if board else [],
        "iterations": dealt,
        "note": note,
        **({"opponent_ranges": summary} if summary else {}),
    }
