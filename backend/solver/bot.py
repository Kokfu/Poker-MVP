"""``SolverBot``: preflop charts plus real-time postflop range re-solving.

At every decision the bot rebuilds the hand from the public action history in
its ``DecisionState`` (never from engine internals):

* Both players' public ranges start uniform.  Each preflop action multiplies
  the actor's range by the chart probability of that action; each postflop
  action multiplies it by the strategy of a solve of that street from the
  street's start.  Off-tree sizes map to the nearest tree size (log scale).
* For its own decision the bot solves the current street from the *actual*
  current state (exact pot, stacks, and the opponent's real bet size) with
  both public ranges, then samples its combo's mixed strategy with a seeded
  RNG that is independent of the deck and of every other RNG.
* River leaves are exact showdowns; flop/turn leaves are equity over the
  remaining runouts (a documented approximation of later-street play).

Any unexpected state falls back to ``ExpertRuleBot`` and is counted.

``AdaptiveSolverBot`` (registry name ``solver_adaptive``) additionally reads
the public ``OpponentModel`` profile supplied with each observation and node
locks the opponent toward its observed frequencies (``solver.exploit``):
postflop street solves, range updates, and — when preflop reads are
confident — a re-solve of the preflop chart game all respond to that play.
"""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from hashlib import sha256
import math
import random
from threading import Lock
import time
from typing import Any

import eval7
import numpy as np

from simulation.actions import Action
from simulation.bots import PokerBot
from simulation.expert_bot import ExpertRuleBot

from .cfr import RangeSolver
from .combos import CLASS_COMBO_COUNT, COMBO_CLASS, COMBO_COUNT, COMBOS, HAND_CLASSES, card_mask, combo_index
from .equity import equity_matrix, rank_vector, symmetric_equity_from_parts, symmetric_tally_part
from .exact_cache import ExactCache
from .exploit import gate_locks, locks_key, node_aggregates, sized_locks, sized_needs_aggregates, tree_locks
from .showdown import ShowdownModel
from .preflop import CHART_BB, PreflopCharts, load_charts, load_class_equity
from .tree import POSTFLOP_MENU, SizeMenu, StreetState, StreetTree

STREETS = ("preflop", "flop", "turn", "river")
# Session play touches many distinct boards; 6 entries thrashed within a few
# hands and forced a full equity_matrix recompute on every new board even
# when the same board recurs later in the same session. Worst case (a
# river/turn board with no combos pruned) is ~6MB/entry (float32 d + bool
# compat at up to ~1,081 live combos), so 12 entries stays well under 75MB.
_EQUITY_CACHE = ExactCache[tuple[np.ndarray, np.ndarray, np.ndarray]](12)
_PREFLOP_CACHE: OrderedDict[tuple, dict[int, np.ndarray]] = OrderedDict()
_PREFLOP_CACHE_LOCK = Lock()
_PREFLOP_PENDING: dict[tuple, Future[dict[int, np.ndarray]]] = {}
_PREFLOP_CACHE_SIZE = 128
PREFLOP_LOCKED_ITERATIONS = 250
_CLASS_REPRESENTATIVES = np.unique(COMBO_CLASS, return_index=True)[1]


class ReplayError(ValueError):
    """The public history cannot be reconstructed consistently."""


@dataclass
class Step:
    street: str
    before: StreetState
    player: int  # 0 = button/small blind, 1 = big blind
    kind: str
    target: int | None


@dataclass
class Replay:
    steps: list[Step]
    streets: dict[str, StreetState]  # state at the start of each street reached
    current: StreetState
    street: str
    start_stacks: tuple[int, int]


def _advance(state: StreetState, kind: str, target: int | None) -> tuple[StreetState, bool]:
    """Apply one public action; returns (new state, street closed)."""
    p, o = state.to_act, 1 - state.to_act
    commit, stack, acted = list(state.commit), list(state.stack), list(state.acted)
    acted[p] = True
    if kind == "check":
        return replace(state, acted=tuple(acted), to_act=o), acted[o]
    if kind == "call":
        amount = min(state.highest - commit[p], stack[p])
        commit[p] += amount
        stack[p] -= amount
        closed = acted[o] or stack[p] == 0 or stack[o] == 0
        return replace(state, commit=tuple(commit), stack=tuple(stack), acted=tuple(acted), to_act=o), closed
    if kind in ("bet", "raise", "all_in"):
        # The public total is needed when replaying with provisional stacks.
        if target is None:
            if kind != "all_in":
                raise ReplayError("bet or raise is missing its public target")
            target = commit[p] + stack[p]
        if target <= state.highest and kind == "all_in":
            # An all-in for less than a call behaves as a call.
            stack[p] -= target - commit[p]
            commit[p] = target
            return replace(state, commit=tuple(commit), stack=tuple(stack), acted=tuple(acted), to_act=o), True
        raise_size = target - state.highest
        full = raise_size >= state.last_full_raise
        stack[p] -= target - commit[p]
        commit[p] = target
        if stack[p] < 0:
            raise ReplayError("replayed target exceeds stack")
        return replace(state, commit=tuple(commit), stack=tuple(stack), acted=tuple(acted), to_act=o,
                       last_full_raise=raise_size if full else state.last_full_raise, depth=state.depth + 1), False
    raise ReplayError(f"unexpected action {kind}")


def replay_hand(ds) -> Replay:
    """Reconstruct street structure and stacks from a DecisionState."""
    hero = 0 if ds.acting_player == ds.button_player else 1
    player_index = {ds.button_player: 0, ds.big_blind_player: 1}
    actions = [(player_index[a.player], a.action, a.amount) for a in ds.hand_actions]
    sb, bb = ds.small_blind, ds.big_blind

    def run(start_stacks: tuple[int, int]) -> Replay:
        state = StreetState("preflop", 0, (sb, bb), (start_stacks[0] - sb, start_stacks[1] - bb), (0, 0), bb)
        streets, steps, street_index = {"preflop": state}, [], 0
        for player, kind, amount in actions:
            if player != state.to_act:
                raise ReplayError("actor order does not match betting rules")
            steps.append(Step(STREETS[street_index], state, player, kind, amount))
            if kind == "fold":
                raise ReplayError("hand already folded")
            state, closed = _advance(state, kind, amount)
            if closed:
                if street_index == 3 or 0 in state.stack:
                    raise ReplayError("no decision can follow a closed river or all-in")
                street_index += 1
                base = (state.base[0] + state.commit[0], state.base[1] + state.commit[1])
                state = StreetState(STREETS[street_index], 1, (0, 0), state.stack, base, bb)
                streets[STREETS[street_index]] = state
        return Replay(steps, streets, state, STREETS[street_index], start_stacks)

    # First pass with ample stacks recovers contributions; second pass is exact.
    probe = run((10**12, 10**12))
    spent = [probe.current.base[i] + probe.current.commit[i] for i in (0, 1)]
    stacks_now = {hero: ds.hero_stack, 1 - hero: ds.opponent_stack}
    replay = run((stacks_now[0] + spent[0], stacks_now[1] + spent[1]))
    now = replay.current
    if (replay.street != ds.street or now.to_act != hero or now.commit[hero] != ds.hero_street_commitment
            or now.commit[1 - hero] != ds.opponent_street_commitment or now.pot != ds.pot):
        raise ReplayError("replay does not match the observed state")
    return replay


def _log_distance(a: float, b: float) -> float:
    return abs(math.log(max(a, 1e-9)) - math.log(max(b, 1e-9)))


def map_action(tree: StreetTree, node_index: int, kind: str, target: int | None, scale: float = 1.0) -> int:
    """Index of the tree action closest to an actual (kind, target)."""
    node = tree.nodes[node_index]
    labels = node.labels
    if kind in ("fold", "check", "call"):
        if kind in labels:
            return labels.index(kind)
        if kind == "check" and "call" in labels:
            return labels.index("call")
        if kind == "call" and "check" in labels:
            return labels.index("check")
        raise ReplayError(f"{kind} is not available at node {node_index}")
    aggressive = [i for i, (k, _) in enumerate(node.actions) if k in ("bet", "raise", "all_in")]
    if not aggressive:
        # The tree ends aggression here (e.g. facing all-in); treat as a call.
        return labels.index("call") if "call" in labels else labels.index("check")
    if kind == "all_in" and "all_in" in labels:
        return labels.index("all_in")
    scaled = (target or 0) * scale
    return min(aggressive, key=lambda i: _log_distance(node.actions[i][1], scaled))


def _size_bracket(actions, kind: str, target: int | None) -> tuple[int, int, float] | None:
    """Return adjacent same-kind sizes and the target's fraction in log space."""
    if kind not in ("bet", "raise") or target is None:
        return None
    sizes = sorted((amount, index) for index, (action, amount) in enumerate(actions)
                   if action == kind and amount is not None)
    for (low, left), (high, right) in zip(sizes, sizes[1:]):
        if 0 < low < target < high:
            return left, right, math.log(target / low) / math.log(high / low)
    return None


def compute_full_equity(board: tuple[str, ...], flop_runouts: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Live combos, float32 equity and compatibility for ``board`` (no caching)."""
    live = np.where(~card_mask(board))[0]
    d, compat = equity_matrix(list(board), live, live, samples=flop_runouts if len(board) == 3 else None)
    return live, d.astype(np.float32), compat


def compute_full_equity_part(board: tuple[str, ...], flop_runouts: int, part: int, parts: int):
    """Integer pieces of ``compute_full_equity`` from every ``parts``-th runout (None if not split-able)."""
    live = np.where(~card_mask(board))[0]
    return symmetric_tally_part(list(board), live, flop_runouts if len(board) == 3 else None, part, parts)


def full_equity_from_parts(board: tuple[str, ...], pieces) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``compute_full_equity`` from all of its parts' pieces (identical arrays)."""
    live = np.where(~card_mask(board))[0]
    d, compat = symmetric_equity_from_parts(list(board), live, pieces)
    return live, d.astype(np.float32), compat


def _full_equity(board: tuple[str, ...], flop_runouts: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return _EQUITY_CACHE.get_or_compute((board, flop_runouts), lambda: compute_full_equity(board, flop_runouts))


@dataclass
class StreetSolve:
    tree: StreetTree
    combos: tuple[np.ndarray, np.ndarray]
    average: dict[int, np.ndarray]
    exploitability: float | None
    seconds: float
    locked_nodes: int = 0
    solver: Any = None  # kept for read-only action values (explain_ev)
    candidate_locks: int = 0  # locks before the deviation gate
    unlocked_average: dict[int, np.ndarray] | None = None  # gated mode only
    sized_info: dict[str, Any] | None = None  # sized-reads mode only


@dataclass
class _HandMemory:
    key: tuple
    street_solves: dict[tuple, StreetSolve] = field(default_factory=dict)


class SolverBot(PokerBot):
    uses_range_equity = False
    # Measured on 700-combo turn spots: 60 DCFR iterations leave under 1% of
    # the pot exploitable inside the abstraction, 100 iterations about 0.3%.
    exploit = False
    lock_weighting = "confidence"  # or "evidence" (see solver.exploit._weight)
    profile_window: int | None = None
    pool_streets = False  # partial pooling of postflop reads across streets
    gated_locks = False  # deviation-gated locking (DESIGN_OPPONENT_MODEL.md, proposal A); off = today's behaviour
    sized_reads = False  # bet-size-conditioned reads (DESIGN_OPPONENT_MODEL.md, proposal B); off = today's behaviour
    interpolate_sizes = False  # opt-in postflop opponent range experiment
    range_selection = None  # optional bounded research projection override
    persistent_ranges = False  # enabled independently by the local Coach and Match services
    explain_ev = False  # add per-action EV to postflop explanations (read-only; the Coach turns it on)
    explain_preflop_ev = False  # approximate class-chart EV for settled practice review
    exact_preflop_cache = False  # the original bots retain their rounded lock-cache policy
    capture_river_shadow = False  # Coach-only handoff after the incumbent action is selected
    river_shadow_context = None
    iterations = {"flop": 60, "turn": 70, "river": 80}
    flop_runouts = 30
    prune = 5e-3
    postflop_menu: SizeMenu = POSTFLOP_MENU

    def __init__(self, seed: int | None = None, equity_iterations: int = 1000, charts: PreflopCharts | None = None,
                 gated_locks: bool | None = None, sized_reads: bool | None = None):
        super().__init__(seed, equity_iterations)
        if gated_locks is not None:
            self.gated_locks = bool(gated_locks)
        if sized_reads is not None:
            self.sized_reads = bool(sized_reads)
        self._info: dict[str, Any] = {}
        self.seed_base = 0 if seed is None else seed
        self.charts = charts or load_charts()
        self.fallback = ExpertRuleBot(seed, equity_iterations)
        self.memory: _HandMemory | None = None
        self.decision_count = self.fallback_count = self.solve_count = 0
        self.last_explanation: dict[str, Any] | None = None
        self.decision_trace: list[dict[str, Any]] = []
        self.showdown_model = ShowdownModel()

    def observe_completed_hand(self, history, seat: str) -> None:
        """Post-hand public evidence (showdown reveals) for strength modelling."""
        if self.exploit:
            self.showdown_model.observe(history, "b" if seat == "a" else "a")

    def _strength_correlation(self) -> dict[str, float]:
        return {group: self.showdown_model.correlation(group) for group in ("aggressive", "call")}

    # ------------------------------------------------------------- interface
    def decide(self, observation) -> Action:
        return self.fallback.decide(observation)

    def decide_decision(self, observation) -> Action:
        self.decision_count += 1
        ds = observation.decision_state
        profile = getattr(observation, "opponent_profile", None) if self.exploit else None
        try:
            action, explanation = self._decide(ds, profile)
        except (ReplayError, ValueError, KeyError, IndexError, FloatingPointError) as error:
            self.fallback_count += 1
            if not self.exploit and getattr(observation, "opponent_profile", None) is not None:
                observation = replace(observation, opponent_profile=None)
            action = self.fallback.decide_decision(observation)
            explanation = {"source": "fallback", "reason": f"{type(error).__name__}: {error}"}
        self.last_explanation = explanation
        self.decision_trace.append({"hand_number": ds.hand_number, "street": ds.street, "action": action.type, "target": action.amount, **{k: v for k, v in explanation.items() if k in ("source", "reason", "probabilities", "solve_seconds", "instrumentation")}})
        return action


    # ---------------------------------------------------------------- engine
    def _decide(self, ds, profile=None) -> tuple[Action, dict[str, Any]]:
        key = (ds.match_id, ds.hand_id, ds.hand_number)
        if self.memory is None or self.memory.key != key:
            self.memory = _HandMemory(key)
        self._info = {"cache_hit": None, "unlocked_action_differs": None}
        replay = replay_hand(ds)
        hero = replay.current.to_act
        hero_combo = combo_index(ds.hole_cards)
        beliefs = None
        if self.persistent_ranges:
            from research.holdem.live_persistent import ReplayBeliefs
            beliefs = ReplayBeliefs(hero, ds.hole_cards)
        ranges = [np.ones(COMBO_COUNT), np.ones(COMBO_COUNT)] if beliefs is None else None
        depth = self.charts.nearest_depth(min(replay.start_stacks) / ds.big_blind)
        scale = CHART_BB / ds.big_blind

        opponent = 1 - hero
        exploit_info = self._profile_summary(profile)

        # Preflop: walk the chart tree, updating ranges with the preflop policy
        # (the stored chart, or a re-solve against confident opponent reads).
        chart_tree = self.charts.trees[depth]
        preflop_reads: dict[int, list] | None = {} if self.gated_locks else None
        preflop_locks = tree_locks(chart_tree, opponent, "preflop", profile, self._strength_correlation(), self.lock_weighting, self.pool_streets, preflop_reads) if profile is not None else {}
        preflop_candidates = len(preflop_locks)
        if self.gated_locks and preflop_locks:
            chart = {n.index: self.charts.strategy(depth, n.index) for n in chart_tree.nodes if n.kind == "decision" and n.player == opponent}
            preflop_locks = gate_locks(preflop_locks, preflop_reads, node_aggregates(chart_tree, opponent, np.ones(COMBO_COUNT), chart))
        policy = self._preflop_policy(depth, opponent, preflop_locks)
        node = chart_tree.root
        preflop_steps = [s for s in replay.steps if s.street == "preflop"]
        for step in preflop_steps:
            if chart_tree.nodes[node].kind != "decision":
                raise ReplayError("preflop history left the chart tree")
            choice = map_action(chart_tree, node, step.kind, step.target, scale)
            likelihood = policy(node)[choice]
            if beliefs is None:
                ranges[step.player] = ranges[step.player] * likelihood
            else:
                beliefs.observe(step.player, likelihood)
            node = chart_tree.nodes[node].children[choice]
        if replay.street == "preflop":
            if chart_tree.nodes[node].kind != "decision":
                raise ReplayError("no chart decision at the current preflop node")
            probabilities = policy(node)[:, hero_combo]
            chart_node = chart_tree.nodes[node]
            choice = self._sample(ds, probabilities)
            self._info["unlocked_action_differs"] = bool(self._pick(ds, self.charts.strategy(depth, node)[:, hero_combo]) != choice)
            action = self._concrete_preflop(ds, chart_node, choice, scale)
            concrete = [self._concrete_preflop(ds, chart_node, i, scale) for i in range(len(chart_node.actions))]
            action_ev = None
            if self.explain_preflop_ev:
                class_d, class_w = load_class_equity()
                counts = CLASS_COMBO_COUNT.astype(float)
                evaluator = RangeSolver(chart_tree, (counts, counts), class_d, class_w)
                values = evaluator.action_values(chart_node, int(COMBO_CLASS[hero_combo]),
                                                 policy=lambda n: policy(n.index)[:, _CLASS_REPRESENTATIVES])
                action_ev = [round(float(value) / scale, 1) for value in values]
            return action, {"source": "preflop_chart" if not preflop_locks else "preflop_exploit", "depth_bb": depth, "labels": chart_node.labels,
                            "concrete_labels": [item.type if item.amount is None else f"{item.type}_{item.amount}" for item in concrete],
                            "probabilities": [round(float(p), 4) for p in probabilities], "chosen": chart_node.labels[choice],
                            **({"action_ev": action_ev} if action_ev is not None else {}),
                            "exploit": {**exploit_info, "locked_nodes": len(preflop_locks)},
                            "instrumentation": self._instrumentation("preflop", preflop_candidates, len(preflop_locks)),
                            **self._range_report((), hero_combo, ranges[opponent] if beliefs is None else beliefs.opponent),
                            **({"range_ownership": beliefs.diagnostics()} if beliefs is not None else {})}

        if beliefs is not None:
            beliefs.replay_postflop(replay, ds.board_cards, profile)
            working = beliefs.project(hero_combo, self.range_selection)
            self._info["cache_hit"] = False
            solve = self._solve(replay.current, beliefs.board, working.reaches, hero_combo, hero, profile,
                                working_ids=working.ids)
            action, info = self._postflop_advice(ds, solve, solve.tree.root, hero, hero_combo, beliefs.board,
                                                 beliefs.opponent, exploit_info, resolved=True)
            info["range_ownership"] = beliefs.diagnostics(working)
            return action, info

        # Postflop streets already completed, then the current street.
        board: tuple[str, ...] = ()
        for street in STREETS[1:STREETS.index(replay.street) + 1]:
            board = tuple(ds.board_cards[:{"flop": 3, "turn": 4, "river": 5}[street]])
            blocked = card_mask(board)
            for p in (0, 1):
                ranges[p] = np.where(blocked, 0.0, ranges[p])
            steps = [s for s in replay.steps if s.street == street]
            root_state = replay.streets[street]
            solve = self._street_solve((street, board, len(replay.steps) - len(steps)), root_state, board, ranges, hero_combo, hero, profile)
            node = solve.tree.root
            on_tree = True
            for step in steps:
                tree_node = solve.tree.nodes[node]
                if tree_node.kind != "decision":
                    raise ReplayError("postflop history left the street tree")
                choice = map_action(solve.tree, node, step.kind, step.target)
                kind, target = tree_node.actions[choice]
                on_tree &= kind == step.kind or (step.kind in ("check", "call") and kind in ("check", "call"))
                on_tree &= target is None or step.target is None or target == step.target
                weights = ranges[step.player]
                blend = (_size_bracket(tree_node.actions, step.kind, step.target)
                         if self.interpolate_sizes and step.player == opponent else None)
                if blend is None:
                    ranges[step.player] = self._apply_strategy(weights, solve, node, choice)
                else:
                    lower, upper, fraction = blend
                    ranges[step.player] = (
                        (1 - fraction) * self._apply_strategy(weights, solve, node, lower)
                        + fraction * self._apply_strategy(weights, solve, node, upper)
                    )
                node = tree_node.children[choice]
            if street != replay.street:
                continue
            if not on_tree or solve.tree.nodes[node].kind != "decision":
                solve = self._solve(replay.current, board, ranges, hero_combo, hero, profile)
                self._info["cache_hit"] = False
                node = solve.tree.root
            return self._postflop_advice(ds, solve, node, hero, hero_combo, board, ranges[opponent],
                                         exploit_info, resolved=not on_tree)
        raise ReplayError("unreachable street")

    def _postflop_advice(self, ds, solve, node, hero, hero_combo, board, opponent_range, exploit_info, *, resolved):
        street = ds.street
        tree_node = solve.tree.nodes[node]
        position = int(np.searchsorted(solve.combos[hero], hero_combo))
        probabilities = solve.average[node][:, position]
        choice = self._sample(ds, probabilities)
        if solve.unlocked_average is not None:
            self._info["unlocked_action_differs"] = bool(self._pick(ds, solve.unlocked_average[node][:, position]) != choice)
        action = self._concrete_postflop(ds, tree_node.actions[choice])
        action_ev = None
        if solve.solver is not None:
            values = solve.solver.action_values(tree_node, position, policy=lambda node: solve.average[node.index])
            action_ev = [round(float(v), 1) for v in values]
        if self.capture_river_shadow and street == "river":
            self.river_shadow_context = (ds, solve, tree_node, position, opponent_range,
                                         probabilities, choice, values if action_ev is not None else None)
        return action, {"source": "postflop_solve", "street": street, "labels": tree_node.labels,
                        "probabilities": [round(float(p), 4) for p in probabilities], "chosen": tree_node.labels[choice],
                        "range_sizes": [int(len(c)) for c in solve.combos], "solve_seconds": round(solve.seconds, 3),
                        "exploitability": solve.exploitability, "resolved_from_current_state": resolved,
                        **({"action_ev": action_ev} if action_ev is not None else {}),
                        "exploit": {**exploit_info, "locked_nodes": solve.locked_nodes},
                        "instrumentation": self._instrumentation(street, solve.candidate_locks, solve.locked_nodes, solve.sized_info),
                        **self._range_report(board, hero_combo, opponent_range)}

    def _street_solve(self, key, root_state, board, ranges, hero_combo, hero, profile=None) -> StreetSolve:
        cached = self.memory.street_solves.get(key)
        self._info["cache_hit"] = cached is not None
        if cached is None:
            cached = self._solve(root_state, board, ranges, hero_combo, hero, profile)
            self.memory.street_solves[key] = cached
        return cached

    def _solve(self, root_state: StreetState, board, ranges, hero_combo, hero, profile=None, *, working_ids=None) -> StreetSolve:
        started = time.perf_counter()
        self.solve_count += 1
        live, full_d, full_compat = _full_equity(board, self.flop_runouts)
        combos = working_ids
        if combos is None:
            combos = []
            for p in (0, 1):
                weights = ranges[p][live]
                keep = weights > self.prune * weights.max() if weights.max() > 0 else np.zeros_like(weights, bool)
                if p == hero:
                    keep |= live == hero_combo
                combos.append(live[keep])
        if not len(combos[0]) or not len(combos[1]):
            raise ReplayError("empty range")
        rows, cols = np.searchsorted(live, combos[0]), np.searchsorted(live, combos[1])
        d = full_d[np.ix_(rows, cols)]
        compat = full_compat[np.ix_(rows, cols)]
        tree = StreetTree(root_state, self.postflop_menu)
        opponent = 1 - hero
        reads: dict[int, list] | None = {} if self.gated_locks else None
        locks = tree_locks(tree, opponent, root_state.street, profile, self._strength_correlation(), self.lock_weighting, self.pool_streets, reads) if profile is not None else {}
        candidates = len(locks)
        unlocked_average = None
        if self.gated_locks and locks:
            # Deviation gate: compare each read with the unlocked equilibrium play
            # at the node; keep (and scale) only the locks that clearly deviate.
            ranges_here = (ranges[0][combos[0]], ranges[1][combos[1]])
            unlocked = RangeSolver(tree, ranges_here, d, compat, combo_ids=(combos[0], combos[1]))
            unlocked_average = unlocked.solve(self.iterations[root_state.street]).average
            locks = gate_locks(locks, reads, node_aggregates(tree, opponent, ranges_here[opponent], unlocked_average))
            if not locks:
                return StreetSolve(tree, (combos[0], combos[1]), unlocked_average, None, time.perf_counter() - started, 0,
                                   unlocked if self.explain_ev else None, candidates, unlocked_average)
        sized_info = None
        if self.sized_reads and profile is not None:
            # Bet-size-conditioned reads: facing-a-bet nodes use the bucket matching their bet size,
            # shrunk toward the solver's UNLOCKED aggregate (an extra unlocked solve, as the gate needs).
            cells = getattr(profile, "sized_statistics", None) or {}
            aggregates = None
            if sized_needs_aggregates(tree, opponent, cells):
                ranges_here = (ranges[0][combos[0]], ranges[1][combos[1]])
                unlocked = RangeSolver(tree, ranges_here, d, compat, combo_ids=(combos[0], combos[1]))
                unlocked_average = unlocked.solve(self.iterations[root_state.street]).average
                aggregates = node_aggregates(tree, opponent, ranges_here[opponent], unlocked_average)
            locks, sized_info = sized_locks(tree, opponent, locks, cells, aggregates, self._strength_correlation(), self.lock_weighting)
            if aggregates is not None and not locks:
                return StreetSolve(tree, (combos[0], combos[1]), unlocked_average, None, time.perf_counter() - started, 0,
                                   unlocked if self.explain_ev else None, candidates, unlocked_average, sized_info)
        solver = RangeSolver(tree, (ranges[0][combos[0]], ranges[1][combos[1]]), d, compat, combo_ids=(combos[0], combos[1]), locks=locks)
        result = solver.solve(self.iterations[root_state.street])
        return StreetSolve(tree, (combos[0], combos[1]), result.average, None, time.perf_counter() - started, len(locks),
                           solver if self.explain_ev else None, candidates, unlocked_average, sized_info)

    def _locked_preflop_policy(self, tree, opponent, locks, class_d, class_w, iterations, stop=None):
        counts = CLASS_COMBO_COUNT.astype(float)
        solver = RangeSolver(tree, (counts, counts), class_d, class_w, locks=locks)
        return (solver.solve(iterations) if stop is None else solver.solve(iterations, stop=stop)).average

    def _solve_cache_key(self, key: tuple) -> tuple:
        if self.profile_window is not None:
            return (*key, ("profile_window", self.profile_window))
        return key

    # Background rebuilds only (night 12, C2): a callable that is True while
    # the rebuild should give way (a Coach request is in progress). None, the
    # default, never stops a solve.
    preflop_stop = None

    def _preflop_stop_check(self, key, leader):
        """The between-iterations stop check of a locked preflop solve, or None.

        The solve stops once ``preflop_stop()`` is true, unless a request
        already waits on its exact-cache future (``leader``). Stopping first
        withdraws that future, under the cache lock, so no request can join
        the solve afterwards; a stopped solve leaves no cache entry."""
        give_way = self.preflop_stop
        if give_way is None or leader is None:
            return None

        def stop():
            if not give_way():
                return False
            with _PREFLOP_CACHE_LOCK:
                if getattr(leader, "waited", False):
                    return False
                if _PREFLOP_PENDING.get(key) is leader:
                    del _PREFLOP_PENDING[key]
                return True

        return stop

    def _preflop_policy(self, depth: int, opponent: int, locks: dict):
        """Node -> (actions, 1326) strategy: the chart, or a locked re-solve."""
        if not locks:
            return lambda node: self.charts.strategy(depth, node)
        tree = self.charts.trees[depth]
        key = self._solve_cache_key((
            tree, opponent, self.exact_preflop_cache, self.lock_weighting if self.exact_preflop_cache else None,
            locks_key(locks, exact=self.exact_preflop_cache), PREFLOP_LOCKED_ITERATIONS,
        ))
        leader = waiter = None
        with _PREFLOP_CACHE_LOCK:
            policy = _PREFLOP_CACHE.get(key)
            if policy is not None:
                _PREFLOP_CACHE.move_to_end(key)
            elif self.exact_preflop_cache:
                # The Coach warmup and requests can share an exact solve.
                # Simulator keys can group different lock weights together.
                waiter = _PREFLOP_PENDING.get(key)
                if waiter is None:
                    leader = _PREFLOP_PENDING[key] = Future()
                else:
                    waiter.waited = True  # its solve must now run to the end
        self._info["cache_hit"] = policy is not None or waiter is not None
        if waiter is not None:
            policy = waiter.result()
        elif policy is None:
            try:
                class_d, class_w = load_class_equity()
                arguments = (tree, opponent, locks, class_d, class_w, PREFLOP_LOCKED_ITERATIONS)
                stop = self._preflop_stop_check(key, leader)
                policy = (self._locked_preflop_policy(*arguments) if stop is None
                          else self._locked_preflop_policy(*arguments, stop))
            except BaseException as error:
                if leader is not None:
                    with _PREFLOP_CACHE_LOCK:
                        if _PREFLOP_PENDING.get(key) is leader:  # a stopped solve withdrew it already
                            del _PREFLOP_PENDING[key]
                    leader.set_exception(error)
                raise
            with _PREFLOP_CACHE_LOCK:
                _PREFLOP_CACHE[key] = policy
                _PREFLOP_CACHE.move_to_end(key)
                if len(_PREFLOP_CACHE) > _PREFLOP_CACHE_SIZE:
                    _PREFLOP_CACHE.popitem(last=False)
                if leader is not None:
                    del _PREFLOP_PENDING[key]
            if leader is not None:
                leader.set_result(policy)
        return lambda node: policy[node][:, COMBO_CLASS]

    def _range_report(self, board, hero_combo: int, villain: np.ndarray) -> dict[str, Any]:
        """Hero equity against the villain's current public range, plus its top classes."""
        hero_cards = COMBOS[hero_combo]
        weights = np.where(card_mask(tuple(hero_cards) + tuple(board)), 0.0, villain)
        total = weights.sum()
        if total <= 0:
            return {}
        if board:
            live, d, compat = _full_equity(tuple(board), self.flop_runouts)
            row = int(np.searchsorted(live, hero_combo))
            w = weights[live] * compat[row]
            equity = float((w * (1 + d[row]) / 2).sum() / w.sum()) if w.sum() > 0 else 0.5
        else:
            class_d, _ = load_class_equity()
            equity = float((weights * (1 + class_d[COMBO_CLASS[hero_combo], COMBO_CLASS]) / 2).sum() / total)
        effective = float(total ** 2 / (weights ** 2).sum())
        report: dict[str, Any] = {"hero_equity_vs_range": round(equity, 4), "villain_effective_combos": round(effective, 1)}
        if effective < 300:  # individual hands are only informative for narrow ranges
            by_class = np.bincount(COMBO_CLASS, weights=weights, minlength=len(HAND_CLASSES)) / total
            top = np.argsort(by_class)[::-1][:12]
            report["villain_top_classes"] = [{"hand": HAND_CLASSES[i], "share": round(float(by_class[i]), 4)} for i in top if by_class[i] > 0]
        if board:
            live = np.where(weights > 0)[0]
            ranks = rank_vector(list(board), live)
            makeup: dict[str, float] = {}
            for rank, weight in zip(ranks, weights[live]):
                label = eval7.handtype(int(rank))
                makeup[label] = makeup.get(label, 0.0) + float(weight) / total
            report["villain_range_makeup"] = [{"type": label, "share": round(share, 4)} for label, share in sorted(makeup.items(), key=lambda item: -item[1])]
        return report

    def _profile_summary(self, profile) -> dict[str, Any]:
        if profile is None:
            return {"active": False}
        return {"active": True, "hands_observed": getattr(profile, "hands_observed", 0), "classification": getattr(profile, "classification", "unknown"),
                **self.showdown_model.summary()}

    @staticmethod
    def _apply_strategy(weights: np.ndarray, solve: StreetSolve, node: int, choice: int) -> np.ndarray:
        player = solve.tree.nodes[node].player
        updated = np.zeros_like(weights)
        combos = solve.combos[player]
        updated[combos] = weights[combos] * solve.average[node][choice]
        return updated

    def _instrumentation(self, street: str, candidates: int, applied: int, sized: dict[str, Any] | None = None) -> dict[str, Any]:
        """Per-decision diagnostics (never read by the strategy)."""
        info = {"street": street, "gated": self.gated_locks, "candidate_locks": candidates, "locks_applied": applied,
                "cache_hit": self._info.get("cache_hit"), "unlocked_action_differs": self._info.get("unlocked_action_differs")}
        if self.sized_reads:
            info["sized"] = sized
        return info

    def _sample(self, ds, probabilities: np.ndarray) -> int:
        return self._pick(ds, probabilities)

    def _pick(self, ds, probabilities: np.ndarray) -> int:
        text = f"solver|{self.seed_base}|{ds.match_id}|{ds.hand_id}|{ds.hand_number}|{ds.street}|{len(ds.hand_actions)}"
        rng = random.Random(int.from_bytes(sha256(text.encode()).digest()[:8], "big"))
        p = np.clip(np.asarray(probabilities, dtype=float), 0.0, None)
        p = p / p.sum() if p.sum() > 0 else np.full(len(p), 1.0 / len(p))
        return int(np.searchsorted(np.cumsum(p), rng.random() * p.sum() * (1 - 1e-12), side="right"))

    # ----------------------------------------------------------- concretize
    @staticmethod
    def _legalize(ds, kind: str, target: int | None) -> Action:
        legal = ds.legal_actions
        if kind == "fold" and "check" in legal:
            return Action("check")
        if kind == "call" and "all_in" in legal and ds.hero_stack <= ds.amount_to_call:
            return Action("all_in")
        if kind in ("fold", "check", "call"):
            if kind in legal:
                return Action(kind)
            return Action("check") if "check" in legal else Action("call") if "call" in legal else Action("fold")
        if kind == "all_in" and "all_in" in legal:
            return Action("all_in")
        aggressive = "bet" if "bet" in legal else "raise" if "raise" in legal else None
        if aggressive is None or ds.minimum_legal_target is None or target is None:
            if "all_in" in legal and kind == "all_in":
                return Action("all_in")
            return Action("call") if "call" in legal else Action("check") if "check" in legal else Action("fold")
        bounded = min(max(int(target), ds.minimum_legal_target), ds.maximum_legal_target)
        if bounded >= ds.maximum_legal_target and "all_in" in legal:
            return Action("all_in")
        return Action(aggressive, bounded)

    def _concrete_preflop(self, ds, node, choice: int, scale: float) -> Action:
        kind, target = node.actions[choice]
        if kind in ("bet", "raise") and target is not None:
            state = node.state
            ratio = target / state.highest
            target = int(round(ratio * ds.current_highest_bet))
        return self._legalize(ds, kind, target)

    def _concrete_postflop(self, ds, action: tuple[str, int | None]) -> Action:
        kind, target = action
        return self._legalize(ds, kind, target)


class AdaptiveSolverBot(SolverBot):
    """SolverBot that exploits confident public reads of its opponent.

    Postflop reads are partially pooled across streets (5I): development A/B
    sessions showed gains against equity and expert with no significant loss
    against any opponent, while sample-size ("evidence") lock weights hurt
    against tight and random and stay off."""
    exploit = True
    pool_streets = True


class GatedAdaptiveSolverBot(AdaptiveSolverBot):
    """``solver_adaptive`` with deviation-gated locking (proposal A)."""
    gated_locks = True


class SizedAdaptiveSolverBot(AdaptiveSolverBot):
    """``solver_adaptive`` with bet-size-conditioned reads (proposal B), off in every other bot."""
    sized_reads = True


class InterpolatingAdaptiveSolverBot(AdaptiveSolverBot):
    """Interpolate the opponent's range likelihood between compatible bet sizes."""
    interpolate_sizes = True
