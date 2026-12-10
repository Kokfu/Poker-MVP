"""Vectorized discounted CFR over whole ranges on a one-street tree.

Player ``p`` holds a range over ``combos[p]`` with weights ``ranges[p]``.
``D[i, j]`` (rows = player 0 combos) is P(win) - P(lose) for 0's combo i
against 1's combo j at a leaf; ``compat`` masks impossible pairs.  A leaf with
matched contributions ``c`` pays player 0 ``c * D`` (the pot is split by
equity); a fold pays the folder's contribution to the other player.

Each iteration does, per traverser: a forward pass for reach probabilities,
two matrix products for every terminal at once, and a backward pass for
counterfactual values and regrets.  Discounting follows DCFR
(alpha=1.5, beta=0, gamma=2), which converges much faster than vanilla CFR.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .combos import COMBO_CARDS
from .exploit import group_target, target_from_aggregate
from .tree import Node, StreetTree

ALPHA, BETA, GAMMA = 1.5, 0.0, 2.0


def fit_frequencies(sigma: np.ndarray, reach: np.ndarray, target: np.ndarray, floor: float = 0.02, rounds: int = 12) -> np.ndarray:
    """Rescale ``sigma`` (actions x combos) per action so the reach-weighted
    aggregate frequencies approach ``target`` while every combo keeps its
    relative preferences (iterative proportional fitting).  A small floor
    lets an action the solver never takes still receive observed mass."""
    total = reach.sum()
    if total <= 0:
        return sigma
    target = np.clip(np.asarray(target, dtype=np.float64), 1e-6, None)
    target = target / target.sum()
    base = (sigma + floor) / (1.0 + floor * len(sigma))
    scale = np.ones(len(sigma))
    fitted = base
    # One scratch buffer instead of a temporary per round; each element is
    # computed exactly as before, so the result is bit-for-bit unchanged.  The
    # buffer keeps ``base``'s memory layout because NumPy sums a Fortran-ordered
    # array in a different order than a C-ordered one.
    weighted = np.empty_like(base, dtype=np.result_type(np.float64, reach.dtype))
    for iteration in range(rounds):
        fitted = base * scale[:, None]
        fitted /= fitted.sum(axis=0, keepdims=True)
        if iteration == rounds - 1:
            break  # The next scale is only used by a later round.
        np.multiply(fitted, reach, out=weighted)
        aggregate = weighted.sum(axis=1) / total
        scale = scale * target / np.maximum(aggregate, 1e-9)
    return fitted


def fit_frequencies_many(sigma: np.ndarray, reach: np.ndarray, target: np.ndarray, actions: np.ndarray,
                         floor: float = 0.02, rounds: int = 12) -> np.ndarray:
    """``fit_frequencies`` for k nodes at once, with the same arithmetic per node.

    ``sigma`` is (k, A, n) with node i's ``actions[i]`` rows first and zero
    rows after them; ``reach`` is (k, n) with a positive sum in every row,
    and ``target`` is (k, A). Padded rows stay exactly zero, and adding a
    zero row leaves every action-axis sum unchanged, so each node's slice of
    the result equals ``fit_frequencies`` of that node bit for bit.
    """
    k, width, _ = sigma.shape
    padded = np.arange(width)[None, :] >= actions[:, None]
    total = reach.sum(axis=1)
    target = np.clip(np.asarray(target, dtype=np.float64), 1e-6, None)
    target[padded] = 0.0
    target = target / target.sum(axis=1, keepdims=True)
    denominator = np.array([1.0 + floor * count for count in actions.tolist()])[:, None, None]
    base = (sigma + floor) / denominator
    base[padded] = 0.0
    scale = np.ones((k, width))
    fitted = base
    weighted = np.empty_like(base)
    for iteration in range(rounds):
        fitted = base * scale[:, :, None]
        fitted /= fitted.sum(axis=1, keepdims=True)
        if iteration == rounds - 1:
            break
        np.multiply(fitted, reach[:, None, :], out=weighted)
        aggregate = weighted.sum(axis=2) / total[:, None]
        scale = scale * target / np.maximum(aggregate, 1e-9)
    return fitted


@dataclass
class _DepthGroup:
    """Decision nodes of one depth with the same player and action count.

    Their regrets, strategy sums and uniform strategies live in one stacked
    (nodes, actions, combos) array each; the per-node entries of
    ``RangeSolver.regret`` and ``strategy_sum`` are views of these rows.
    """
    player: int
    level: int
    nodes: list
    index: np.ndarray  # (k,) node indices
    children: np.ndarray  # (k, actions) child node indices
    regret: np.ndarray
    strategy_sum: np.ndarray
    uniform: np.ndarray
    locked: bool


@dataclass
class SolveResult:
    tree: StreetTree
    average: dict[int, np.ndarray]  # decision node -> (actions, combos of its player)
    iterations: int
    exploitability: float | None = None  # chips per deal, averaged over players


class RangeSolver:
    def __init__(self, tree: StreetTree, ranges: tuple[np.ndarray, np.ndarray], d: np.ndarray, compat: np.ndarray,
                 combo_ids: tuple[np.ndarray, np.ndarray] | None = None,
                 locks: dict[int, tuple[float, np.ndarray]] | None = None):
        """``combo_ids`` (global combo indices for each range) enables O(n)
        fold values via card blockers; without it folds use ``compat``.

        ``locks`` maps a decision node to ``(weight, groups)`` (see
        ``solver.exploit``), where groups fix the total frequency of sets of actions:
        that node's player then plays ``(1 - w) * sigma + w * fitted``, where
        ``fitted`` rescales sigma per action until the range-weighted action
        frequencies match the targets (hand ordering is preserved).  This is
        node locking: the other player learns a response to the locked play.
        """
        self.tree = tree
        self.locks = dict(locks or {})
        self.ranges = (np.asarray(ranges[0], dtype=np.float64), np.asarray(ranges[1], dtype=np.float64))
        # Contiguous float32 matrices keep every product a single BLAS call
        # (mixing dtypes or strides would copy an n x n matrix per product).
        win = np.asarray(d * compat, dtype=np.float32)
        weight = np.asarray(compat, dtype=np.float32)
        self.win = (np.ascontiguousarray(win), np.ascontiguousarray(-win.T))
        self.compat = (np.ascontiguousarray(weight), np.ascontiguousarray(weight.T))
        self.sizes = (len(self.ranges[0]), len(self.ranges[1]))
        self.decisions = [node for node in tree.nodes if node.kind == "decision"]
        self.terminals = [node for node in tree.nodes if node.kind != "decision"]
        self.leaves = [n for n in self.terminals if n.kind == "leaf"]
        self.folds = [n for n in self.terminals if n.kind == "fold"]
        self.leaf_scale = np.array([min(n.contribution) for n in self.leaves], dtype=np.float64)
        self.fold_scale = tuple(
            np.array([n.contribution[n.player] if n.player != t else -n.contribution[t] for n in self.folds], dtype=np.float64)
            for t in (0, 1)
        )  # the winner collects exactly what the folder put in
        self.blockers = None
        if combo_ids is not None:
            # Reach of opponent combos compatible with combo (a, b) equals
            # total - reach holding a - reach holding b + reach of (a, b) itself.
            ids = [np.asarray(combo_ids[0]), np.asarray(combo_ids[1])]
            incidence = []
            for p in (0, 1):
                matrix = np.zeros((len(ids[p]), 52), dtype=np.float64)
                matrix[np.arange(len(ids[p]))[:, None], COMBO_CARDS[ids[p]]] = 1.0
                incidence.append(matrix)
            self.blockers = []
            for t in (0, 1):
                o = 1 - t
                position = np.searchsorted(ids[o], ids[t]).clip(0, len(ids[o]) - 1)
                same = ids[o][position] == ids[t]
                self.blockers.append((incidence[o].T.copy(), COMBO_CARDS[ids[t]].astype(np.intp), position, same))
        self.regret = {n.index: np.zeros((len(n.actions), self.sizes[n.player])) for n in self.decisions}
        self.strategy_sum = {n.index: np.zeros((len(n.actions), self.sizes[n.player])) for n in self.decisions}
        self.iterations = 0
        # Precomputed once per tree so the hot loop below never rebuilds a
        # Python list or calls np.stack per node per iteration: children are
        # gathered with one fancy-index instead, and the "no regret yet"
        # uniform strategy is a cached array instead of a fresh np.full_like.
        self._num_nodes = len(tree.nodes)
        self._children = {n.index: np.array(n.children, dtype=np.intp) for n in self.decisions}
        self._uniform = {n.index: np.full((len(n.actions), self.sizes[n.player]), 1.0 / len(n.actions)) for n in self.decisions}
        self._leaf_index = np.array([n.index for n in self.leaves], dtype=np.intp)
        self._fold_index = np.array([n.index for n in self.folds], dtype=np.intp)
        # Decision nodes grouped by depth, each group in tree order.
        depth = {tree.root: 0}
        for node in self.decisions:  # parents precede children
            for child in node.children:
                depth[child] = depth[node.index] + 1
        levels: dict[int, list[Node]] = {}
        for node in self.decisions:
            levels.setdefault(depth[node.index], []).append(node)
        self._levels = [levels[key] for key in sorted(levels)]
        # Depth groups (see _DepthGroup) let one NumPy call per group replace
        # one per node in the DCFR loop. Only the plain solver uses them:
        # subclasses may override the per-node methods.
        self._groups = self._build_groups() if self._batch_depth and type(self) is RangeSolver else None
        self._target_plans: dict[tuple[int, ...], tuple | None] = {}
        # A player's current strategies (locks included) depend only on that
        # player's own regrets, so they are reused until those regrets change.
        self._regret_version = [0, 0]
        self._player_cache: list[tuple[int, dict[int, np.ndarray]] | None] = [None, None]
        self._reach_cache: list[tuple[int, np.ndarray] | None] = [None, None]

    def _build_groups(self) -> list[_DepthGroup] | None:
        """Stack each depth's nodes by (player, action count), without padding.

        Every element is then computed by the same operations, in the same
        order, as the per-node code: an action-axis sum over fewer than 8
        terms adds the rows one by one whatever the array's other axes are.
        Zero padding is never used, because adding +0.0 turns -0.0 into +0.0.
        """
        if any(len(node.actions) >= 8 for node in self.decisions):
            return None  # NumPy sums 8 or more terms pairwise along a contiguous axis
        groups = []
        for depth, level in enumerate(self._levels):
            shapes: dict[tuple[int, int], list[Node]] = {}
            for node in level:
                shapes.setdefault((node.player, len(node.actions)), []).append(node)
            for (player, count), nodes in shapes.items():
                shape = (len(nodes), count, self.sizes[player])
                group = _DepthGroup(
                    player, depth, nodes, np.array([node.index for node in nodes], dtype=np.intp),
                    np.array([node.children for node in nodes], dtype=np.intp),
                    np.zeros(shape), np.zeros(shape), np.full(shape, 1.0 / count),
                    any(node.index in self.locks for node in nodes))
                for row, node in enumerate(nodes):
                    self.regret[node.index] = group.regret[row]
                    self.strategy_sum[node.index] = group.strategy_sum[row]
                    self._uniform[node.index] = group.uniform[row]
                groups.append(group)
        return groups

    def _batched(self) -> bool:
        return self._groups is not None and self._batch_depth and self._policy_cache

    def _current_groups(self, player: int) -> dict[int, np.ndarray]:
        """``current`` for every group of ``player``, as stacked arrays."""
        result = {}
        for position, group in enumerate(self._groups):
            if group.player != player:
                continue
            positive = np.maximum(group.regret, 0.0)
            total = positive.sum(axis=1)
            has_total = total > 0
            result[position] = np.where(has_total[:, None, :], positive / np.where(has_total, total, 1.0)[:, None, :],
                                        group.uniform)
        return result

    # ------------------------------------------------------------------ core
    def current(self, node: Node) -> np.ndarray:
        positive = np.maximum(self.regret[node.index], 0.0)
        total = positive.sum(axis=0)
        has_total = total > 0
        return np.where(has_total, positive / np.where(has_total, total, 1.0), self._uniform[node.index])

    def average(self, node: Node) -> np.ndarray:
        strategy_sum = self.strategy_sum[node.index]
        total = strategy_sum.sum(axis=0)
        has_total = total > 0
        return np.where(has_total, strategy_sum / np.where(has_total, total, 1.0), self._uniform[node.index])

    def _reaches(self, traverser: int, policy) -> tuple[np.ndarray, np.ndarray]:
        """Reach probabilities for every node, as one array per player (row =
        node index) instead of a dict, so terminal reaches can be gathered
        below with a single fancy-index instead of a per-node Python loop."""
        opponent = 1 - traverser
        own = np.zeros((self._num_nodes, self.sizes[traverser]))
        opp = np.zeros((self._num_nodes, self.sizes[opponent]))
        own[self.tree.root] = self.ranges[traverser]
        opp[self.tree.root] = self.ranges[opponent]
        for node in self.tree.nodes:  # parents precede children
            if node.kind != "decision":
                continue
            sigma = policy(node)
            own_row, opp_row = own[node.index], opp[node.index]
            for action, child in enumerate(node.children):
                if node.player == traverser:
                    own[child] = own_row * sigma[action]
                    opp[child] = opp_row
                else:
                    own[child] = own_row
                    opp[child] = opp_row * sigma[action]
        return own, opp

    def _current_reaches(self, traverser: int, strategies):
        reaches = []
        for player, version in enumerate(self._regret_version):
            cached = self._reach_cache[player]
            if cached is None or cached[0] != version:
                reach = np.empty((self._num_nodes, self.sizes[player]))
                reach[self.tree.root] = self.ranges[player]
                for node in self.decisions:
                    own = reach[node.index]
                    if node.player == player:
                        for action, child in enumerate(node.children):
                            reach[child] = own * strategies[node.index][action]
                    else:
                        for child in node.children:
                            reach[child] = own
                cached = self._reach_cache[player] = (version, reach)
            reaches.append(cached[1])
        return reaches[traverser], reaches[1 - traverser]

    def _group_reaches(self, traverser: int):
        """``_current_reaches`` with one product per depth group."""
        reaches = []
        for player, version in enumerate(self._regret_version):
            cached = self._reach_cache[player]
            if cached is None or cached[0] != version:
                sigma = self._player_cache[player][2]
                reach = np.empty((self._num_nodes, self.sizes[player]))
                reach[self.tree.root] = self.ranges[player]
                for position, group in enumerate(self._groups):  # parents' depths first
                    own = reach[group.index][:, None, :]
                    if group.player == player:
                        reach[group.children] = own * sigma[position]
                    else:
                        reach[group.children] = own
                cached = self._reach_cache[player] = (version, reach)
            reaches.append(cached[1])
        return reaches[traverser], reaches[1 - traverser]

    def _terminal_values(self, traverser: int, opp: np.ndarray) -> np.ndarray:
        values = np.zeros((self._num_nodes, self.sizes[traverser]))
        if len(self._leaf_index):
            reach = opp[self._leaf_index].T.astype(np.float32)
            product = (self.win[traverser] @ reach) * self.leaf_scale
            values[self._leaf_index] = product.T
        if len(self._fold_index) and self.blockers is not None:
            reach = opp[self._fold_index].T
            card_reach, cards, position, same = self.blockers[traverser]
            by_card = card_reach @ reach  # (52, folds)
            compatible_reach = reach.sum(axis=0) - by_card[cards[:, 0]] - by_card[cards[:, 1]] + reach[position] * same[:, None]
            product = compatible_reach * self.fold_scale[traverser]
            values[self._fold_index] = product.T
        elif len(self._fold_index):
            reach = opp[self._fold_index].T.astype(np.float32)
            product = (self.compat[traverser] @ reach) * self.fold_scale[traverser]
            values[self._fold_index] = product.T
        return values

    def _backward(self, traverser: int, values: np.ndarray, policy, best_response: bool = False) -> np.ndarray:
        for node in reversed(self.decisions):
            children = values[self._children[node.index]]
            if node.player == traverser:
                if best_response:
                    values[node.index] = children.max(axis=0)
                else:
                    sigma = policy(node)
                    values[node.index] = (sigma * children).sum(axis=0)
            else:
                values[node.index] = children.sum(axis=0)
        return values

    def iterate(self) -> None:
        self.iterations += 1
        t = self.iterations
        positive_discount = t ** ALPHA / (t ** ALPHA + 1)
        negative_discount = t ** BETA / (t ** BETA + 1)
        average_weight = (t / (t + 1)) ** GAMMA
        batched = self._batched()
        for traverser in (0, 1):
            strategies = self.policy(self.current)
            if batched:
                self._iterate_groups(traverser, positive_discount, negative_discount, average_weight)
                self._regret_version[traverser] += 1
                continue
            if type(self) is RangeSolver and self._policy_cache:
                # Only the last traverser's regrets changed. The other
                # player's reach is determined by their own policy alone.
                own, opp = self._current_reaches(traverser, strategies)
            else:
                own, opp = self._reaches(traverser, lambda node: strategies[node.index])
            values = self._terminal_values(traverser, opp)
            for node in reversed(self.decisions):
                children = values[self._children[node.index]]
                if node.player != traverser:
                    values[node.index] = children.sum(axis=0)
                    continue
                sigma = strategies[node.index]
                value = (sigma * children).sum(axis=0)
                values[node.index] = value
                regret = self.regret[node.index]
                regret *= np.where(regret > 0, positive_discount, negative_discount)
                regret += children - value
                self.strategy_sum[node.index] *= average_weight
                self.strategy_sum[node.index] += own[node.index] * sigma
            self._regret_version[traverser] += 1

    def _iterate_groups(self, traverser: int, positive_discount: float, negative_discount: float,
                        average_weight: float) -> None:
        """The backward pass and regret update of ``iterate``, one depth group at a time.

        Each element gets exactly the per-node operations: deeper groups
        first, so every child value is final before its parent reads it.
        """
        own, opp = self._group_reaches(traverser)
        sigma = self._player_cache[traverser][2]
        values = self._terminal_values(traverser, opp)
        for position in range(len(self._groups) - 1, -1, -1):
            group = self._groups[position]
            children = values[group.children]
            if group.player != traverser:
                values[group.index] = children.sum(axis=1)
                continue
            strategy = sigma[position]
            value = (strategy * children).sum(axis=1)
            values[group.index] = value
            regret = group.regret
            regret *= np.where(regret > 0, positive_discount, negative_discount)
            regret += children - value[:, None, :]
            group.strategy_sum *= average_weight
            group.strategy_sum += own[group.index][:, None, :] * strategy

    # Subclasses that change regrets outside iterate() must turn the cache off.
    _policy_cache = True
    # Run the DCFR loop per depth group instead of per node (same arithmetic).
    _batch_depth = True
    # Fit the locked nodes of one depth together (same arithmetic per node).
    _batch_locks = True
    # With depth groups: propagate the lock pass's reaches per group, and
    # compute one depth's lock targets together (same arithmetic per node).
    _batch_lock_pass = True
    _batch_targets = True

    def policy(self, base) -> dict[int, np.ndarray]:
        """Strategies for every decision node, with locks applied in tree order.

        For the current strategies a player's strategies (locks included) are a
        function of that player's own regrets alone: a lock fits a node using
        only that player's earlier strategies and range.  They are therefore
        kept until that player's regrets next change, which happens once per
        iteration instead of once per traverser pass.  The values are exactly
        the ones recomputing would give.
        """
        cacheable = self._policy_cache and base == self.current
        valid = [cacheable and self._player_cache[p] is not None and self._player_cache[p][0] == self._regret_version[p] for p in (0, 1)]
        stale = [p for p in (0, 1) if not valid[p]]
        grouped = cacheable and self._batched()
        current = {}
        if grouped:
            for player in stale:
                current.update(self._current_groups(player))
            fresh = {}
            for position, sigma in current.items():
                for row, node in enumerate(self._groups[position].nodes):
                    fresh[node.index] = sigma[row]
        strategies = {}
        for node in self.decisions:
            if valid[node.player]:
                strategies[node.index] = self._player_cache[node.player][1][node.index]
            else:
                strategies[node.index] = fresh[node.index] if grouped else base(node)
        stacked_fits = None
        if self.locks and stale and grouped and self._batch_lock_pass:
            stacked_fits = self._fit_locks_grouped(strategies, stale, current)
        elif self.locks and stale:
            # Each player's own reach depends only on that player's strategies.
            # A node's reach depends only on its ancestors, so the locked nodes
            # of one depth are fitted together, each with its own arithmetic.
            reach = {p: {self.tree.root: self.ranges[p]} for p in stale}
            for level in self._levels:
                for player in stale:
                    locked = [node for node in level if node.player == player and node.index in self.locks]
                    if len(locked) > 1 and self._batch_locks:
                        self._fit_locked_level(locked, strategies, reach[player])
                    else:
                        for node in locked:
                            self._fit_locked(node, strategies, reach[player][node.index])
                for node in level:
                    sigma = strategies[node.index]
                    for q in stale:
                        here = reach[q][node.index]
                        for action, child in enumerate(node.children):
                            reach[q][child] = here * sigma[action] if q == node.player else here
        if cacheable:
            for p in stale:
                stacked = None
                if stacked_fits is not None:
                    stacked = {position: stacked_fits[position]
                               for position, group in enumerate(self._groups) if group.player == p}
                elif grouped:
                    # Groups with a locked node take the fitted rows, stacked once.
                    stacked = {position: np.stack([strategies[node.index] for node in group.nodes]) if group.locked
                               else current[position]
                               for position, group in enumerate(self._groups) if group.player == p}
                self._player_cache[p] = (self._regret_version[p],
                                         {n.index: strategies[n.index] for n in self.decisions if n.player == p}, stacked)
        return strategies

    def _fit_locks_grouped(self, strategies: dict[int, np.ndarray], stale: list[int],
                           current: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
        """The lock pass of ``policy`` with reaches propagated one depth group at a time.

        Reaches live in one (nodes, combos) array per stale player; each child
        row is the parent row times its action's strategy row (or a copy),
        exactly as in the per-node pass. Returns the stacked strategies of the
        stale players' groups, locked rows included, for the strategy cache.
        """
        reach = {}
        for player in stale:
            rows = np.empty((self._num_nodes, self.sizes[player]))
            rows[self.tree.root] = self.ranges[player]
            reach[player] = rows
        stacked = {}
        positions = 0
        for depth, level in enumerate(self._levels):
            for player in stale:
                locked = [node for node in level if node.player == player and node.index in self.locks]
                if len(locked) > 1 and self._batch_locks:
                    self._fit_locked_level(locked, strategies, reach[player])
                else:
                    for node in locked:
                        self._fit_locked(node, strategies, reach[player][node.index])
            while positions < len(self._groups) and self._groups[positions].level == depth:
                group = self._groups[positions]
                sigma = None
                if group.player in stale:
                    sigma = (np.stack([strategies[node.index] for node in group.nodes]) if group.locked
                             else current[positions])
                    stacked[positions] = sigma
                for q in stale:
                    here = reach[q][group.index][:, None, :]
                    reach[q][group.children] = here * sigma if q == group.player else here
                positions += 1
        return stacked

    def _target_plan(self, nodes: list[Node], width: int):
        """Gather and scatter indices for the lock targets of ``nodes`` (see ``_fit_locked_level``).

        ``None`` when a node's groups overlap, repeat an action or have 8 or
        more actions (then the per-node ``target_from_aggregate`` is used).
        """
        key = tuple(node.index for node in nodes)
        if key in self._target_plans:
            return self._target_plans[key]
        plan = None
        members, masses = [], []
        usable = True
        for row, node in enumerate(nodes):
            seen: set[int] = set()
            for indices, mass in self.locks[node.index][1]:
                index = [int(i) for i in indices]
                if not index or len(index) >= 8 or len(set(index)) != len(index) or seen & set(index):
                    usable = False
                seen |= set(index)
                members.append([row * width + i for i in index])
                masses.append(mass)
        if usable and members:
            longest = max(len(member) for member in members)
            gather = np.zeros((len(members), longest), dtype=np.intp)
            valid = np.zeros((len(members), longest), dtype=bool)
            for position, member in enumerate(members):
                gather[position, :len(member)] = member
                valid[position, :len(member)] = True
            plan = (gather, valid, np.array(masses, dtype=np.float64)[:, None], gather[valid])
        self._target_plans[key] = plan
        return plan

    def _fit_locked(self, node: Node, strategies: dict[int, np.ndarray], own: np.ndarray) -> None:
        lock = self.locks[node.index]
        weight, groups = lock[0], lock[1]
        strength = lock[2] if len(lock) > 2 else 1.0
        sigma = strategies[node.index]
        target = group_target(sigma, own, groups)
        fitted = fit_frequencies(sigma, own, target)
        if strength < 1.0:
            # Opponents whose actions do not follow hand strength take
            # the observed mix with every hand (flat), not just the best.
            fitted = strength * fitted + (1.0 - strength) * target[:, None]
        strategies[node.index] = (1 - weight) * sigma + weight * fitted

    def _fit_locked_level(self, nodes: list[Node], strategies: dict[int, np.ndarray], reach: dict[int, np.ndarray]) -> None:
        """``_fit_locked`` for one player's locked nodes at one depth.

        The group targets and the fits run on stacked arrays. Every node keeps
        the exact operations of the single-node path (see ``fit_frequencies_many``).
        """
        actions = np.array([len(node.actions) for node in nodes])
        width = int(actions.max())
        sigma = np.zeros((len(nodes), width, len(reach[nodes[0].index])))
        own = np.stack([reach[node.index] for node in nodes])
        for row, node in enumerate(nodes):
            sigma[row, :actions[row]] = strategies[node.index]
        total = own.sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            aggregate = (sigma * own[:, None, :]).sum(axis=2) / total[:, None]
        plan = self._target_plan(nodes, width) if self._batch_targets else None
        if plan is not None:
            # target_from_aggregate for every group of every node at once: a
            # group's share sum adds its members left to right, as NumPy sums
            # fewer than 8 terms, and zero padding after them adds exactly
            # nothing (shares are positive).
            gather, valid, mass, scatter = plan
            for row in np.flatnonzero(~(total > 0)).tolist():
                aggregate[row, :actions[row]] = 1.0 / actions[row]
            share = aggregate.ravel()[gather] + 1e-3
            share[~valid] = 0.0
            sums = share[:, 0]
            for column in range(1, share.shape[1]):
                sums = sums + share[:, column]
            flat = np.zeros(aggregate.size)
            flat[scatter] = (mass * share / sums[:, None])[valid]
            targets = flat.reshape(aggregate.shape)
            raw = [targets[row, :actions[row]] for row in range(len(nodes))]
        else:
            targets = np.zeros((len(nodes), width))
            raw = []
            for row, node in enumerate(nodes):
                count = actions[row]
                node_aggregate = aggregate[row, :count] if total[row] > 0 else np.full(count, 1.0 / count)
                raw.append(target_from_aggregate(node_aggregate, self.locks[node.index][1]))
                targets[row, :count] = raw[row]
        fit = np.flatnonzero(total > 0)
        fitted = {}
        if len(fit):
            result = fit_frequencies_many(sigma[fit], own[fit], targets[fit], actions[fit])
            fitted = {int(row): result[position, :actions[row]] for position, row in enumerate(fit)}
        for row, node in enumerate(nodes):
            lock = self.locks[node.index]
            weight = lock[0]
            strength = lock[2] if len(lock) > 2 else 1.0
            original = strategies[node.index]
            node_fit = fitted.get(row, original)  # fit_frequencies returns sigma when the reach is empty
            if strength < 1.0:
                node_fit = strength * node_fit + (1.0 - strength) * raw[row][:, None]
            strategies[node.index] = (1 - weight) * original + weight * node_fit

    def final_policy(self) -> dict[int, np.ndarray]:
        """Average strategies, with locked nodes showing the locked play."""
        return self.policy(self.average)

    def solve(self, iterations: int, measure: bool = False) -> SolveResult:
        for _ in range(iterations):
            self.iterate()
        self._reach_cache[:] = [None, None]
        return SolveResult(self.tree, self.final_policy(), self.iterations,
                           self.exploitability() if measure else None)

    # ------------------------------------------------------------ diagnostics
    def expected_values(self, policy=None) -> tuple[float, float]:
        """Per-deal EV of each player under ``policy`` (default: average)."""
        policy = policy or self.average
        results = []
        for traverser in (0, 1):
            _, opp = self._reaches(traverser, policy)
            values = self._backward(traverser, self._terminal_values(traverser, opp), policy)
            results.append(float(self.ranges[traverser] @ values[self.tree.root]) / self.deal_mass())
        return results[0], results[1]

    def best_response_values(self, policy=None) -> tuple[float, float]:
        policy = policy or self.average
        results = []
        for traverser in (0, 1):
            _, opp = self._reaches(traverser, policy)
            values = self._backward(traverser, self._terminal_values(traverser, opp), policy, best_response=True)
            results.append(float(self.ranges[traverser] @ values[self.tree.root]) / self.deal_mass())
        return results[0], results[1]

    def action_values(self, node: Node, position: int, policy=None) -> np.ndarray:
        """Chips one combo expects from each action at ``node`` under the final
        (locked) play, measured against giving up the hand right now.

        ``position`` indexes the acting player's range.  Read-only: it neither
        iterates nor touches regrets, so it cannot change any strategy.
        """
        if policy is None:
            strategies = self.final_policy()
            policy = lambda n: strategies[n.index]  # noqa: E731
        traverser = node.player
        _, opp = self._reaches(traverser, policy)
        values = self._backward(traverser, self._terminal_values(traverser, opp), policy)
        reach = opp[node.index].astype(np.float32)
        faced = float((self.compat[traverser] @ reach)[position])
        if faced <= 0:
            return np.zeros(len(node.children))
        return values[self._children[node.index], position] / faced + node.state.contribution(traverser)

    def deal_mass(self) -> float:
        return float(self.ranges[0] @ self.compat[0] @ self.ranges[1])

    def exploitability(self, policy=None) -> float:
        """Mean best-response gain in chips per deal; zero at equilibrium."""
        br0, br1 = self.best_response_values(policy)
        return (br0 + br1) / 2.0
