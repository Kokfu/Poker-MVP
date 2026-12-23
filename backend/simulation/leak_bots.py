"""Opt-in test opponents: ``ExpertRuleBot`` plus one moderate, human-like mistake.

Used only to measure how much opponent reads win (autopilot/prompts/gain-over-gto.md).
Each bot takes the expert's decision and, in the spots its mistake covers, replaces it
with the mistaken action at a named rate. It sees only its own ``DecisionObservation``
(own cards and public information). Its randomness comes from a hash of the bot seed and
the public position in the session, so it never touches the deck and does not drift when
an earlier hand is played differently.

Every rate has a development and a holdout setting. Both were fixed before any strength
test was run; neither may be tuned to a result.
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256

from poker_analyzer import RANK_VALUE

from .actions import Action
from .decision_state import DecisionObservation
from .expert_bot import ExpertRuleBot

LEAK_RATES = {
    "leak_station": {"development": 0.50, "holdout": 0.60},
    "leak_overfold": {"development": 0.55, "holdout": 0.45},
    "leak_overbluff": {"development": 0.50, "holdout": 0.60},
    "leak_honest": {"development": 0.60, "holdout": 0.75},
    "leak_nit": {"development": 0.60, "holdout": 0.50},
    "leak_limper": {"development": 0.70, "holdout": 0.60},
}
# Loose preflop calls stop here, so a mistake never becomes calling off a stack with nothing.
LOOSE_CALL_STACK_SHARE = 0.25
MEDIUM_POSTFLOP = frozenset({"medium_showdown", "strong_pair", "strong_draw", "pair_plus_draw"})
RAISES = frozenset({"bet", "raise", "all_in"})


class LeakBot(ExpertRuleBot):
    """The expert with one mistake, made with probability ``rate`` where it applies."""
    name = ""

    def __init__(self, seed: int | None = None, equity_iterations: int = 1000, setting: str = "development"):
        super().__init__(seed, equity_iterations)
        self.setting = setting
        self.rate = LEAK_RATES[self.name][setting]
        self.leak_seed = 0 if seed is None else seed
        self.leak_count = 0

    def _roll(self, s) -> float:
        text = f"leak|{self.leak_seed}|{s.match_id}|{s.hand_number}|{s.street}|{len(s.hand_actions)}"
        return int.from_bytes(sha256(text.encode()).digest()[:8], "big") / 2 ** 64

    def decide_decision(self, observation: DecisionObservation) -> Action:
        base = super().decide_decision(observation)
        s, f = observation.decision_state, observation.poker_features
        strength = self.last_explanation.hand_strength_category
        change = self._mistake(s, f, strength, base.type)
        if change is None:
            return base
        preferred, chance, size = change
        if (preferred != "bet" and preferred not in s.legal_actions) or self._roll(s) >= chance:
            return base
        action = self._legalize(s, preferred, size)
        if action == base:
            return base
        self.leak_count += 1
        self.last_explanation = replace(self.last_explanation, chosen_action=action.type, target_total=action.amount,
                                        strategy_category=self.name)
        return action

    def _mistake(self, s, f, strength: str, base: str) -> tuple[str, float, float | None] | None:
        """(mistaken action, probability, pot fraction) when the mistake covers this spot."""
        raise NotImplementedError

    def _loose_preflop_call(self, s, strength: str) -> tuple[str, float, None] | None:
        if s.amount_to_call > LOOSE_CALL_STACK_SHARE * s.hero_stack:
            return None
        return "call", self.rate / 2 if strength == "weak" else self.rate, None


class StationBot(LeakBot):
    """Calls with many hands the expert folds, on every street."""
    name = "leak_station"

    def _mistake(self, s, f, strength, base):
        if base != "fold":
            return None
        if f.is_preflop:
            return self._loose_preflop_call(s, strength)
        # The expert already calls with any pair or draw, so its folds are nearly all misses.
        # High cards get called at the full rate and complete misses at half of it.
        hopeful = strength != "air" or f.overcards or max(RANK_VALUE[card[0]] for card in s.hole_cards) >= 13
        return "call", self.rate if hopeful else self.rate / 2, None


class OverfoldBot(LeakBot):
    """Folds too many medium hands to turn and river bets."""
    name = "leak_overfold"

    def _mistake(self, s, f, strength, base):
        if s.street in {"turn", "river"} and s.amount_to_call > 0 and base != "fold" and strength in MEDIUM_POSTFLOP:
            return "fold", self.rate, None
        return None


class OverbluffBot(LeakBot):
    """Bets too many weak hands after the opponent checks."""
    name = "leak_overbluff"

    def _mistake(self, s, f, strength, base):
        checked_to = bool(s.current_street_actions) and s.current_street_actions[-1].action == "check"
        if f.is_postflop and checked_to and base == "check" and strength in {"air", "medium_showdown"}:
            return "bet", self.rate, 0.60
        return None


class HonestBot(LeakBot):
    """Never bluffs after the flop, and raises only with very strong hands.

    Bluffs, semi-bluffs and one-pair raises are always given up. ``rate`` is how often two
    pair or three of a kind also just calls a bet instead of raising."""
    name = "leak_honest"

    def _mistake(self, s, f, strength, base):
        if f.is_preflop or base not in RAISES:
            return None
        if s.amount_to_call == 0:
            return ("check", 1.0, None) if strength not in {"strong_made", "strong_pair"} else None
        if strength != "strong_made":
            return "call", 1.0, None
        return ("call", self.rate, None) if f.has_two_pair or f.has_trips else None


class NitBot(LeakBot):
    """Folds too much preflop, above all to raises and 3-bets."""
    name = "leak_nit"

    def _mistake(self, s, f, strength, base):
        if not f.is_preflop or s.amount_to_call == 0 or base == "fold":
            return None
        raises = sum(item.action in RAISES for item in s.hand_actions)
        if raises == 0:
            return ("fold", self.rate / 2, None) if strength == "medium_playable" else None
        if strength != "premium":
            return "fold", self.rate, None
        ranks = sorted(RANK_VALUE[card[0]] for card in s.hole_cards)
        best = ranks[0] == ranks[1] and ranks[0] >= 12 or ranks == [13, 14]
        return ("fold", self.rate / 2, None) if raises >= 2 and not best else None


class LimperBot(LeakBot):
    """Limps and calls too much preflop, and rarely raises."""
    name = "leak_limper"

    def _mistake(self, s, f, strength, base):
        if not f.is_preflop:
            return None
        if base in RAISES:
            return "check" if s.amount_to_call == 0 else "call", self.rate, None
        return self._loose_preflop_call(s, strength) if base == "fold" else None


LEAK_BOTS = {bot.name: bot for bot in (StationBot, OverfoldBot, OverbluffBot, HonestBot, NitBot, LimperBot)}


def leak_bot_name(name: str, setting: str) -> str:
    """Registry name of a leak bot under one setting."""
    if name not in LEAK_BOTS or setting not in LEAK_RATES[name]:
        raise ValueError(f"unknown leak bot or setting: {name}, {setting}")
    return name if setting == "development" else f"{name}_{setting}"
