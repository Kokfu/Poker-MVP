"""Replay a manually entered heads-up spot through the engine and advise.

Seats are fixed: the user ("hero") is seat ``a`` and the opponent ("villain")
is seat ``b``; ``hero_position`` chooses the button.  Stacks are the stacks
at the start of the hand, bet/raise amounts are street totals (the engine's
target semantics), and board cards are entered as the streets are reached.
"""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
from os import getenv
from threading import Lock
from time import perf_counter
from typing import Any, Literal

from poker_analyzer import FULL_DECK, calculate_equity
from simulation.actions import Action
from simulation.engine import HandEngine
from simulation.opponent_model import OpponentModel, StatEstimate, confidence_for

from . import explain
from .store import HandStore, default_path, solve_cache_path

Actor = Literal["hero", "villain"]
HERO, VILLAIN = "a", "b"
STREET_BOARD = {"flop": 3, "turn": 4, "river": 5}
_PROFILES = OrderedDict()
_PROFILES_LOCK = Lock()
_PROFILES_PENDING: dict[tuple, Future] = {}  # profile builds in flight (see profile_for)
_MAX_PROFILES = 8
RECENT_PROFILE_HANDS = 50
RECENT_MIN_CHANCES = 15
RECENT_CHANGE_POINTS = 15


@dataclass
class SpotAction:
    actor: Actor
    action: str
    amount: int | None = None


@dataclass
class Spot:
    hero_cards: list[str]
    board: list[str] = field(default_factory=list)
    hero_position: Literal["button", "big_blind"] = "button"
    small_blind: int = 50
    big_blind: int = 100
    hero_stack: int = 10_000
    villain_stack: int = 10_000
    actions: list[SpotAction] = field(default_factory=list)
    villain_cards: list[str] | None = None  # optional, only when shown at showdown

    def validate(self) -> None:
        cards = list(self.hero_cards) + list(self.board) + list(self.villain_cards or [])
        if len(self.hero_cards) != 2:
            raise ValueError("enter exactly two hero cards")
        if len(self.board) not in (0, 3, 4, 5):
            raise ValueError("the board must have 0, 3, 4, or 5 cards")
        if self.villain_cards is not None and len(self.villain_cards) != 2:
            raise ValueError("villain cards must be exactly two cards when given")
        if any(card not in FULL_DECK for card in cards):
            raise ValueError("cards use notation like As, Kd, Th, 7c")
        if len(set(cards)) != len(cards):
            raise ValueError("duplicate cards are not allowed")
        if not 0 < self.small_blind <= self.big_blind:
            raise ValueError("blinds must be positive and the small blind no larger than the big blind")
        if self.hero_stack <= 0 or self.villain_stack <= 0:
            raise ValueError("stacks must be positive")
        for step in self.actions:
            if step.actor not in ("hero", "villain") or step.action not in ("fold", "check", "call", "bet", "raise", "all_in"):
                raise ValueError(f"unsupported action {step.actor}:{step.action}")
            if step.action in ("bet", "raise") and (step.amount is None or step.amount <= 0):
                raise ValueError("bet and raise need a positive street-total amount")


class _Stop(Exception):
    def __init__(self, status: str, payload: dict[str, Any]):
        super().__init__(status)
        self.status, self.payload = status, payload


class _CoachDeck:
    """Hero cards, then villain cards (real if shown, else placeholders), then the entered board."""

    def __init__(self, spot: Spot):
        known = set(spot.hero_cards) | set(spot.board) | set(spot.villain_cards or [])
        placeholder = [card for card in reversed(FULL_DECK) if card not in known][:2]
        self.seats = [list(spot.hero_cards), list(spot.villain_cards or placeholder)]
        self.board, self.calls, self.dealt = list(spot.board), 0, 0

    def deal(self, count: int = 1) -> list[str]:
        if self.calls < 2:
            self.calls += 1
            return list(self.seats[self.calls - 1])
        if self.dealt + count > len(self.board):
            street = {0: "flop", 3: "turn", 4: "river"}[self.dealt]
            raise _Stop("need_board", {"street": street, "cards_needed": STREET_BOARD[street]})
        cards = self.board[self.dealt:self.dealt + count]
        self.dealt += count
        return cards


def _state(observation, engine) -> dict[str, Any]:
    return {
        "street": observation.street,
        "pot": observation.pot,
        "to_call": observation.amount_to_call,
        "legal_actions": list(observation.legal_actions),
        "minimum_target": observation.minimum_target_to,
        "maximum_target": observation.maximum_target_to,
        "hero_stack": engine.state.stacks[HERO],
        "villain_stack": engine.state.stacks[VILLAIN],
        "board": list(engine.state.community_cards),
    }


class _ScriptedSeat:
    def __init__(self, script: "_Script", seat: str):
        self.script, self.seat = script, seat

    def decide(self, observation) -> Action:
        return self.script.next(self.seat, observation)


class _Script:
    def __init__(self, spot: Spot, advisor=None):
        self.actions, self.position, self.advisor, self.engine = list(spot.actions), 0, advisor, None

    def next(self, seat: str, observation) -> Action:
        actor = "hero" if seat == HERO else "villain"
        if self.position >= len(self.actions):
            status = "hero_to_act" if actor == "hero" else "villain_to_act"
            raise _Stop(status, {"state": _state(observation, self.engine)})
        step = self.actions[self.position]
        if step.actor != actor:
            raise ValueError(f"action {self.position + 1}: it is {actor}'s turn, but {step.actor} was entered")
        if step.action not in observation.legal_actions:
            raise ValueError(f"action {self.position + 1}: {step.action} is not legal here; legal: {', '.join(observation.legal_actions)}")
        if step.action in ("bet", "raise"):
            low, high = observation.minimum_target_to, observation.maximum_target_to
            if low is None or not low <= step.amount <= high:
                raise ValueError(f"action {self.position + 1}: {step.action} total must be between {low} and {high}")
        self.position += 1
        return Action(step.action, step.amount if step.action in ("bet", "raise") else None)


class _AdvisorSeat(_ScriptedSeat):
    """Hero seat: replays entered actions, then asks the solver at the first open decision."""

    def decide_decision(self, observation) -> Action:
        script = self.script
        if script.position >= len(script.actions) and script.advisor is not None:
            advisor = script.advisor
            action = advisor.decide_decision(observation)
            raise _Stop("hero_to_act", {"advice": {"action": action.type, "amount": action.amount}, "explanation": advisor.last_explanation})
        return self.decide(script.engine.observe(HERO))


def _replay(spot: Spot, advisor=None, profile=None):
    spot.validate()
    script = _Script(spot, advisor)
    engine = HandEngine(
        _AdvisorSeat(script, HERO), _ScriptedSeat(script, VILLAIN),
        starting_stacks={HERO: spot.hero_stack, VILLAIN: spot.villain_stack},
        bb=spot.big_blind, small_blind=spot.small_blind,
        button=HERO if spot.hero_position == "button" else VILLAIN,
        hand_id="coach-hand", deck=_CoachDeck(spot),
        opponent_profile_provider=(lambda player: profile if player == HERO else None) if profile is not None else None,
    )
    script.engine = engine
    try:
        result = engine.play()
    except _Stop as stop:
        if stop.status == "need_board":
            stop.payload["pot"] = engine.state.pot  # so the UI can keep showing the pot while the board is entered
        return stop.status, stop.payload, engine
    if result["illegal_actions"]:
        raise ValueError(f"illegal entry: {result['illegal_diagnostics'][0]}")
    if script.position != len(script.actions):
        raise ValueError(f"the hand ended after action {script.position}; remove the later actions")
    return "hand_complete", {"result": result}, engine


def _hand_complete_payload(spot: Spot, payload: dict[str, Any]) -> dict[str, Any]:
    result = payload["result"]
    showdown = result["showdown"]
    summary = {"showdown": showdown, "board": list(result["state"].community_cards)}
    if not showdown or spot.villain_cards:
        summary["hero_net"] = result["stacks"][HERO] - spot.hero_stack
    return {"status": "hand_complete", "summary": summary}


def hand_result(spot: Spot) -> dict[str, Any] | None:
    """Showdown flag and hero's net chips for a stored hand; ``None`` if it no longer replays to the end."""
    try:
        status, payload, _ = _replay(spot)
    except ValueError:
        return None
    if status != "hand_complete":
        return None
    summary = _hand_complete_payload(spot, payload)["summary"]
    return {"showdown": summary["showdown"], "hero_net": summary.get("hero_net")}


def advice_profile_window() -> int | None:
    try:
        return max(0, int(getenv("POKER_COACH_PROFILE_WINDOW", ""))) or None
    except ValueError:
        return None


def profile_for(store: HandStore, opponent: str, observer=None, *, through_id: int | None = None,
                window: int | None = None):
    """Rebuild the opponent model; ``observer`` (a bot) also sees each history."""
    profile_key = leader = None
    if observer is not None and getattr(observer, "cache_solves", False):
        rows = store.hand_payloads(opponent, through_id=through_id) if through_id is not None else store.hand_payloads(opponent)
        if window is not None:
            rows = rows[-window:]
        digest = sha256()
        for row in rows:
            encoded = row.encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big"))
            digest.update(encoded)
        # A fresh query catches inserts, deletes and direct database edits. The
        # cache retains derived statistics without storing the original rows.
        profile_key = (window, digest.digest())
        # With the rebuild after a logged hand on, a request that finds the
        # same profile being built (by the rebuild) waits for that build
        # instead of repeating it; the result is the one a cache hit returns.
        from .refresh import enabled as share_builds

        share = share_builds()
        waiter = None
        with _PROFILES_LOCK:
            cached = _PROFILES.get(profile_key)
            if cached is not None:
                _PROFILES.move_to_end(profile_key)
                model, observer.showdown_model = cached
                return model
            if share:
                waiter = _PROFILES_PENDING.get(profile_key)
                if waiter is None:
                    leader = _PROFILES_PENDING[profile_key] = Future()
        if waiter is not None:
            try:
                model, observer.showdown_model = waiter.result()
                return model
            except Exception:
                pass  # the other build failed: build it here
        hands = map(json.loads, rows)
    else:
        hands = store.hands(opponent, through_id=through_id) if through_id is not None else store.hands(opponent)
        if window is not None:
            hands = hands[-window:]
    try:
        model = _build_profile(hands, observer)
    except BaseException as error:
        if leader is not None:
            with _PROFILES_LOCK:
                del _PROFILES_PENDING[profile_key]
            leader.set_exception(error)
        raise
    if profile_key is not None:
        # Advice reads these models. Training only happens while building a miss.
        with _PROFILES_LOCK:
            _PROFILES[profile_key] = (model, observer.showdown_model)
            _PROFILES.move_to_end(profile_key)
            if len(_PROFILES) > _MAX_PROFILES:
                _PROFILES.popitem(last=False)
            if leader is not None:
                del _PROFILES_PENDING[profile_key]
        if leader is not None:
            leader.set_result((model, observer.showdown_model))
    return model


def _build_profile(hands, observer=None, *, recent_model=None, recent_start=0) -> OpponentModel:
    model = OpponentModel(VILLAIN)
    for index, stored in enumerate(hands):
        spot = spot_from_dict(stored)
        status, payload, _ = _replay(spot)
        if status != "hand_complete":
            continue
        history = payload["result"]["history"]
        if payload["result"]["showdown"] and not spot.villain_cards:
            # _CoachDeck fills the missing pair for settlement. Keep every public
            # action opportunity, but never teach the observer a synthetic reveal.
            history = replace(history, events=[
                replace(event, revealed_hole_cards=None) if event.revealed_hole_cards else event
                for event in history.events
            ])
        model.update(history)
        if recent_model is not None and index >= recent_start:
            recent_model.update(history)
        if observer is not None:
            observer.observe_completed_hand(history, HERO)
    return model


def _display_models(store: HandStore, opponent: str) -> tuple[OpponentModel, OpponentModel]:
    return _models_from_hands(store.hands(opponent))


def _models_from_hands(hands):
    recent = OpponentModel(VILLAIN)
    all_time = _build_profile(hands, recent_model=recent, recent_start=len(hands) - RECENT_PROFILE_HANDS)
    return all_time, recent


def display_profile_for(store: HandStore, opponent: str) -> dict[str, Any] | None:
    all_time, recent = _display_models(store, opponent)
    return profile_summary(all_time.snapshot(), recent=recent.snapshot()) if all_time.hands_observed else None


def quick_advice(spot: Spot) -> dict[str, Any] | None:
    """Give a legal postflop preview from public cards and pot odds."""
    status, payload, _ = _replay(spot)
    if status != "hero_to_act" or payload["state"]["street"] == "preflop":
        return None
    state = payload["state"]
    if "check" in state["legal_actions"]:
        action = "check"
        basis = "Checking is free."
    else:
        equity = calculate_equity(spot.hero_cards, state["board"], iterations=160, seed=0, exact_river=False)["equity"]
        call = min(state["to_call"], state["hero_stack"])
        contested_pot = state["pot"] - (state["to_call"] - call)
        required = call / (contested_pot + call)
        call_action = "call" if "call" in state["legal_actions"] else "all_in"
        action = call_action if equity >= required else "fold"
        basis = "Pot odds against an unknown hand."
    return {"status": "quick", "advice": {"action": action, "amount": None}, "reason": basis, "state": state}


def advise(spot: Spot, opponent: str | None = None, exploit: bool = True, store: HandStore | None = None,
           seed: int = 0, *, through_id: int | None = None, include_preflop_ev: bool = False,
           cancelled=None, preflop_stop=None) -> dict[str, Any]:
    shadow = getenv("POKER_COACH_RIVER_SHADOW") == "1"
    started = perf_counter() if shadow else None
    status, payload, engine = _replay(spot)
    if status == "hand_complete":
        return _hand_complete_payload(spot, payload)
    if status != "hero_to_act":
        return {"status": status, **payload}

    from solver.bot import AdaptiveSolverBot, SolverBot

    profile_snapshot = None
    # Custom history providers, including research fixtures, expose hands()
    # and may instrument individual solves. Use the original path for them.
    cache_solves = getenv("POKER_COACH_SOLVE_CACHE") != "0" and (store is None or type(store) is HandStore)
    use_exploit = bool(exploit and opponent)
    if cache_solves:
        from .advisor import CoachAdvisor

        disk_path = None
        if getenv("POKER_COACH_SOLVE_DISK_CACHE") != "0":
            database = store.path if store is not None else default_path()
            if database.name:
                disk_path = solve_cache_path(database)
        advisor = CoachAdvisor(seed=seed, exploit=use_exploit, cache_solves=True, disk_path=disk_path, cancelled=cancelled,
                               preflop_stop=preflop_stop)
        if payload["state"]["street"] != "preflop":
            # Every street board's equity matrix depends only on the board. Start
            # them in the helper processes while the profile and earlier streets load.
            from . import equity_pool

            board = tuple(payload["state"]["board"])
            equity_pool.prefetch([board[:count] for count in (3, 4, 5) if count <= len(board)], advisor.flop_runouts)
    else:
        advisor = AdaptiveSolverBot(seed=seed) if use_exploit else SolverBot(seed=seed)
    window = advice_profile_window()
    if opponent:
        history_options = {"through_id": through_id} if through_id is not None else {}
        model = profile_for(store or HandStore(), opponent, advisor if advisor.exploit else None,
                            window=window, **history_options)
        profile_snapshot = model.snapshot() if model.hands_observed else None
    if advisor.exploit and profile_snapshot is None:
        advisor = (CoachAdvisor(seed=seed, exploit=False, cache_solves=True, disk_path=disk_path, cancelled=cancelled,
                                preflop_stop=preflop_stop)
                   if cache_solves else SolverBot(seed=seed))
    # Capped locks passed the registered holdout gate (autopilot/prereg-cap-locks.md).
    # POKER_COACH_LOCK_WEIGHTING=confidence restores the earlier, uncapped weights.
    advisor.lock_weighting = "confidence" if getenv("POKER_COACH_LOCK_WEIGHTING") == "confidence" else "capped"
    advisor.profile_window = window
    advisor.persistent_ranges = getenv("POKER_COACH_PERSISTENT_RANGES") == "1"
    postflop_iterations = getenv("POKER_COACH_POSTFLOP_ITERATIONS")
    if postflop_iterations in {"8", "16", "32", "48"}:
        advisor.iterations = dict.fromkeys(advisor.iterations, int(postflop_iterations))
    advisor.explain_ev = True
    advisor.explain_preflop_ev = include_preflop_ev
    if shadow:
        advisor.capture_river_shadow = True
    observation = replace(engine.decision_observation(HERO), opponent_profile=profile_snapshot)
    action = advisor.decide_decision(observation)
    advice = {"action": action.type, "amount": action.amount}
    explanation = explain.concretize(advisor.last_explanation)
    response = {
        "status": status, **payload, "advice": advice, "explanation": explanation,
        "explain": explain.build(advice, explanation), "exploiting": advisor.exploit,
        # A profile can be present without locking any nodes.
        "adjusted": bool(((explanation or {}).get("exploit") or {}).get("locked_nodes")),
        "opponent_profile": profile_summary(profile_snapshot),
    }
    if shadow and response["state"]["street"] == "river":
        _observe_river(advisor, engine, profile_snapshot, started)
    return response


def _observe_river(advisor, engine, profile, started):
    # This boundary includes import, snapshot and output errors, outside both
    # the production fallback handler and construction of the Coach response.
    try:
        from research.holdem.river_shadow import observe

        context = advisor.river_shadow_context
        ds = context[0] if context is not None else engine.decision_observation(HERO).decision_state
        observe(ds, advisor, profile if advisor.exploit else None, started)
    except Exception as error:
        from logging import getLogger

        getLogger(__name__).warning("River shadow output failed (%s)", type(error).__name__)


def log_hand(spot: Spot, opponent: str, store: HandStore | None = None, *, save_id: str | None = None,
             target: str | None = None) -> dict[str, Any]:
    store = store or HandStore()
    status, payload, _ = _replay(spot)
    if status != "hand_complete":
        raise ValueError("only completed hands can be logged; finish entering the actions")
    if spot.villain_cards and not payload["result"]["showdown"]:
        raise ValueError("only enter shown cards at showdown")
    if list(payload["result"]["state"].community_cards) != list(spot.board):
        raise ValueError("remove any cards after the end of the hand")
    store.add(opponent, spot_to_dict(spot), save_id=save_id, target=target)
    hands = store.hands(opponent)
    model, recent = _models_from_hands(hands)
    store.save_sized_reads(opponent, {bucket: (v.opportunities, v.folds, v.calls, v.raises)
                                     for bucket, v in model.sized_stats.items()}, expected_history=hands)
    return {"logged": True, "opponent_profile": profile_summary(model.snapshot(), recent=recent.snapshot())}


def _compare_read(all_time: StatEstimate, recent: StatEstimate) -> dict[str, Any]:
    """Mark an observed gap over 15 points when both samples have at least 15 chances."""
    total_n, recent_n = all_time.opportunities, recent.opportunities
    cross_gap = abs(recent.occurrences * total_n - all_time.occurrences * recent_n)
    return {
        "all_time": {"frequency": round(all_time.raw_frequency, 3), "opportunities": total_n},
        "recent": {"frequency": round(recent.raw_frequency, 3), "opportunities": recent_n},
        "changed": (min(total_n, recent_n) >= RECENT_MIN_CHANCES
                    and cross_gap * 100 > RECENT_CHANGE_POINTS * recent_n * total_n),
    }


def profile_summary(snapshot, *, recent=None) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    stats = {name: {"frequency": round(value.smoothed_frequency, 3), "opportunities": value.opportunities, "confidence": value.confidence}
             for name, value in snapshot.statistics.items()
             if name in ("vpip", "preflop_raise", "limp", "three_bet", "fold_to_raise", "aggressive")}
    streets = {street: {name: {"frequency": round(value.smoothed_frequency, 3), "opportunities": value.opportunities, "confidence": value.confidence}
                        for name, value in values.items() if name in ("bet", "fold_to_bet", "call_vs_bet", "raise_vs_bet")}
               for street, values in snapshot.street_statistics.items()}
    summary = {"hands_observed": snapshot.hands_observed, "classification": snapshot.classification,
               "label": type_label(snapshot), "preflop": stats, "postflop": streets}
    if recent is not None:
        window = advice_profile_window()
        if window is not None:
            summary["advice_window"] = window
        summary["recent_play"] = {
            "hands_observed": recent.hands_observed,
            "preflop": {name: _compare_read(snapshot.statistics[name], recent.statistics[name]) for name in stats},
            "postflop": {
                street: {name: _compare_read(snapshot.street_statistics[street][name], recent.street_statistics[street][name])
                         for name in reads}
                for street, reads in streets.items()
            },
        }
    return summary


def type_label(snapshot) -> dict[str, Any]:
    """The player-type label with how much evidence stands behind it.

    The label is only assigned from 20+ hands and 20+ voluntary-play
    opportunities; its confidence follows the thinner of the two statistics
    it rests on (very_low < 5, low < 20, medium < 50, high otherwise).
    """
    basis = min(snapshot.statistics["vpip"].opportunities, snapshot.statistics["aggressive"].opportunities)
    return {"type": snapshot.classification, "confidence": confidence_for(basis), "hands": snapshot.hands_observed,
            "decisions": basis, "assigned": snapshot.classification != "unknown"}


def spot_to_dict(spot: Spot) -> dict[str, Any]:
    return {
        "hero_cards": list(spot.hero_cards), "board": list(spot.board), "hero_position": spot.hero_position,
        "small_blind": spot.small_blind, "big_blind": spot.big_blind, "hero_stack": spot.hero_stack,
        "villain_stack": spot.villain_stack, "villain_cards": spot.villain_cards,
        "actions": [{"actor": a.actor, "action": a.action, "amount": a.amount} for a in spot.actions],
    }


def spot_from_dict(values: dict[str, Any]) -> Spot:
    return Spot(
        hero_cards=list(values["hero_cards"]), board=list(values.get("board") or []),
        hero_position=values.get("hero_position", "button"), small_blind=int(values.get("small_blind", 50)),
        big_blind=int(values.get("big_blind", 100)), hero_stack=int(values.get("hero_stack", 10_000)),
        villain_stack=int(values.get("villain_stack", 10_000)), villain_cards=values.get("villain_cards"),
        actions=[SpotAction(a["actor"], a["action"], a.get("amount")) for a in values.get("actions") or []],
    )
