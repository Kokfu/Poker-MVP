"""Fused forward and backward passes for the optional exact DCFR kernel.

The terminal products and final policy use RangeSolver's NumPy code. The
compiled passes preserve NumPy 1.26's float64 reduction order. In particular,
contiguous sums use blocks of eight accumulators and split above 128 terms.
Enabling fastmath would change that arithmetic.
"""
from __future__ import annotations

import numpy as np
from numba import njit

from .cfr import RangeSolver
from .tree import POSTFLOP_MENU, StreetState, StreetTree


@njit(cache=True)
def _block(a, s, n):
    """NumPy 1.26's float64 pairwise sum of a[s:s+n] for n <= 128 (contiguous)."""
    if n < 8:
        res = 0.0
        for i in range(n):
            res += a[s + i]
        return res
    r0 = a[s]
    r1 = a[s + 1]
    r2 = a[s + 2]
    r3 = a[s + 3]
    r4 = a[s + 4]
    r5 = a[s + 5]
    r6 = a[s + 6]
    r7 = a[s + 7]
    i = 8
    stop = n - (n % 8)
    while i < stop:
        r0 += a[s + i]
        r1 += a[s + i + 1]
        r2 += a[s + i + 2]
        r3 += a[s + i + 3]
        r4 += a[s + i + 4]
        r5 += a[s + i + 5]
        r6 += a[s + i + 6]
        r7 += a[s + i + 7]
        i += 8
    res = ((r0 + r1) + (r2 + r3)) + ((r4 + r5) + (r6 + r7))
    while i < n:
        res += a[s + i]
        i += 1
    return res


@njit(cache=True)
def _pairwise(a, s, n):
    """NumPy 1.26's float64 pairwise sum of a[s:s+n] (contiguous).

    Above 128 terms NumPy splits at n2 = n // 2 rounded down to a multiple of
    8 and adds the halves' sums (left + right). The same tree is evaluated
    here with an explicit stack: numba's ``cache=True`` crashed (access
    violation) when it loaded a cached self-recursive function."""
    if n <= 128:
        return _block(a, s, n)
    start = np.empty(64, np.int64)
    size = np.empty(64, np.int64)
    stage = np.empty(64, np.int64)
    values = np.empty(64)
    top = 0
    depth = 0
    start[0] = s
    size[0] = n
    stage[0] = 0
    while depth >= 0:
        m = size[depth]
        if m <= 128:
            values[top] = _block(a, start[depth], m)
            top += 1
            depth -= 1
            continue
        half = m // 2
        half -= half % 8
        if stage[depth] == 0:
            stage[depth] = 1
            depth += 1
            start[depth] = start[depth - 1]
            size[depth] = half
            stage[depth] = 0
        elif stage[depth] == 1:
            stage[depth] = 2
            depth += 1
            start[depth] = start[depth - 1] + half
            size[depth] = m - half
            stage[depth] = 0
        else:
            right = values[top - 1]
            left = values[top - 2]
            top -= 2
            values[top] = left + right
            top += 1
            depth -= 1
    return values[0]


@njit(cache=True)
def _np_sum(a):
    """``a.sum()`` of a contiguous 1-D float64 array, bit for bit."""
    return 0.0 + _pairwise(a, 0, a.shape[0])


@njit(cache=True)
def _current(regret, uniform, out):
    """``RangeSolver.current``: positive regrets normalised per combo."""
    actions, n = regret.shape
    for i in range(n):
        total = 0.0
        for a in range(actions):
            r = regret[a, i]
            total += r if r > 0.0 else 0.0  # np.maximum(-0.0, 0.0) is +0.0
        if total > 0:
            for a in range(actions):
                r = regret[a, i]
                out[a, i] = (r if r > 0.0 else 0.0) / total
        else:
            for a in range(actions):
                out[a, i] = uniform[a, i]


@njit(cache=True)
def _fit_frequencies(sigma, reach, target_in, floor, rounds, total):
    """``solver.cfr.fit_frequencies`` (C-ordered sigma, total > 0)."""
    actions, n = sigma.shape
    target = np.empty(actions)
    for a in range(actions):
        t = target_in[a]
        target[a] = t if t > 1e-6 else 1e-6
    target_total = _np_sum(target)
    for a in range(actions):
        target[a] = target[a] / target_total
    denominator = 1.0 + floor * actions
    base = np.empty((actions, n))
    for a in range(actions):
        for i in range(n):
            base[a, i] = (sigma[a, i] + floor) / denominator
    scale = np.ones(actions)
    fitted = np.empty((actions, n))
    weighted = np.empty(n)
    column = np.empty(n)
    for iteration in range(rounds):
        for i in range(n):
            column[i] = 0.0
        for a in range(actions):
            for i in range(n):
                value = base[a, i] * scale[a]
                fitted[a, i] = value
                column[i] += value
        for a in range(actions):
            for i in range(n):
                fitted[a, i] = fitted[a, i] / column[i]
        if iteration == rounds - 1:
            break
        for a in range(actions):
            for i in range(n):
                weighted[i] = fitted[a, i] * reach[i]
            aggregate = _pairwise(weighted, 0, n)
            aggregate = (0.0 + aggregate) / total
            scale[a] = scale[a] * target[a] / (aggregate if aggregate > 1e-9 else 1e-9)
    return fitted


@njit(cache=True)
def _lock_node(sigma, reach, weight, strength, group_start, group_index, group_mass, out):
    """``RangeSolver._fit_locked`` for one node: group target, fit, blend."""
    actions, n = sigma.shape
    total = _np_sum(reach)
    aggregate = np.empty(actions)
    if total > 0:
        product = np.empty(n)
        for a in range(actions):
            for i in range(n):
                product[i] = sigma[a, i] * reach[i]
            aggregate[a] = (0.0 + _pairwise(product, 0, n)) / total
    else:
        for a in range(actions):
            aggregate[a] = 1.0 / actions
    target = np.zeros(actions)
    for g in range(group_mass.shape[0]):
        lo = group_start[g]
        hi = group_start[g + 1]
        share = np.empty(hi - lo)
        for k in range(lo, hi):
            share[k - lo] = aggregate[group_index[k]] + 1e-3
        share_total = _np_sum(share)
        for k in range(lo, hi):
            target[group_index[k]] = group_mass[g] * share[k - lo] / share_total
    fit = total > 0  # fit_frequencies returns sigma itself when the reach is empty
    fitted = _fit_frequencies(sigma, reach, target, 0.02, 12, total) if fit else np.empty((1, 1))
    keep = 1 - weight
    for a in range(actions):
        for i in range(n):
            value = fitted[a, i] if fit else sigma[a, i]
            if strength < 1.0:
                value = strength * value + (1.0 - strength) * target[a]
            out[a, i] = keep * sigma[a, i] + weight * value


# --------------------------------------------------------------- fused kernels
@njit(cache=True)
def _player_pass(player, node_index, node_player, node_actions, node_row, child_start, children,
                 regret_rows, uniform_rows, locked, lock_weight, lock_strength, lock_group_start,
                 group_start, group_index, group_mass, strategy_rows, reach):
    """Current strategies of ``player``'s nodes, locks applied in tree order, and its reach per node."""
    n = reach.shape[1]
    for d in range(node_index.shape[0]):
        node = node_index[d]
        actions = node_actions[d]
        lo = child_start[d]
        if node_player[d] != player:
            for c in range(lo, lo + actions):
                child = children[c]
                for i in range(n):
                    reach[child, i] = reach[node, i]
            continue
        row = node_row[d]
        sigma = strategy_rows[row:row + actions]
        _current(regret_rows[row:row + actions], uniform_rows[row:row + actions], sigma)
        if locked[d]:
            g0 = lock_group_start[d]
            g1 = lock_group_start[d + 1]
            fitted = np.empty((actions, n))
            _lock_node(sigma, reach[node], lock_weight[d], lock_strength[d], group_start[g0:g1 + 1] - group_start[g0],
                       group_index[group_start[g0]:group_start[g1]], group_mass[g0:g1], fitted)
            for a in range(actions):
                for i in range(n):
                    sigma[a, i] = fitted[a, i]
        for a in range(actions):
            child = children[lo + a]
            for i in range(n):
                reach[child, i] = reach[node, i] * sigma[a, i]


@njit(cache=True)
def _backward_update(traverser, node_index, node_player, node_actions, node_row, child_start, children,
                     values, strategy_rows, regret_rows, sum_rows, own, positive_discount, negative_discount,
                     average_weight):
    n = values.shape[1]
    for d in range(node_index.shape[0] - 1, -1, -1):
        node = node_index[d]
        actions = node_actions[d]
        lo = child_start[d]
        if node_player[d] != traverser:
            for i in range(n):
                v = 0.0
                for a in range(actions):
                    v += values[children[lo + a], i]
                values[node, i] = v
            continue
        row = node_row[d]
        for i in range(n):
            v = 0.0
            for a in range(actions):
                product = strategy_rows[row + a, i] * values[children[lo + a], i]
                v += product
            values[node, i] = v
        for a in range(actions):
            child = children[lo + a]
            for i in range(n):
                r = regret_rows[row + a, i]
                r = r * (positive_discount if r > 0 else negative_discount)
                regret_rows[row + a, i] = r + (values[child, i] - values[node, i])
                s = sum_rows[row + a, i] * average_weight
                sum_rows[row + a, i] = s + own[node, i] * strategy_rows[row + a, i]


class _FusedPasses:
    """Array storage and calls for one solver's two DCFR passes."""

    def __init__(self, solver: RangeSolver):
        self.locks = solver.locks.copy()
        nodes = solver.decisions
        self.node_index = np.array([node.index for node in nodes], dtype=np.int64)
        self.node_player = np.array([node.player for node in nodes], dtype=np.int64)
        self.node_actions = np.array([len(node.actions) for node in nodes], dtype=np.int64)
        self.child_start = np.cumsum([0] + self.node_actions.tolist(), dtype=np.int64)[:-1]
        self.children = np.array([child for node in nodes for child in node.children], dtype=np.int64)

        counts = [0, 0]
        rows = []
        for node in nodes:
            rows.append(counts[node.player])
            counts[node.player] += len(node.actions)
        self.node_row = np.array(rows, dtype=np.int64)
        self.regret = [np.zeros((counts[p], solver.sizes[p])) for p in (0, 1)]
        self.strategy_sum = [np.zeros_like(row) for row in self.regret]
        self.uniform = [np.empty_like(row) for row in self.regret]
        self.strategy = [np.empty_like(row) for row in self.regret]
        for node, row in zip(nodes, rows):
            player = node.player
            span = slice(row, row + len(node.actions))
            self.uniform[player][span] = solver._uniform[node.index]
            # Keep the public per-node arrays as views into the fused storage.
            solver.regret[node.index] = self.regret[player][span]
            solver.strategy_sum[node.index] = self.strategy_sum[player][span]

        self.locked = np.zeros(len(nodes), dtype=np.bool_)
        weights, strengths = [], []
        lock_group_start, group_start, group_index, group_mass = [0], [0], [], []
        for i, node in enumerate(nodes):
            lock = solver.locks.get(node.index)
            if lock is None:
                weights.append(0.0)
                strengths.append(1.0)
            else:
                self.locked[i] = True
                weights.append(float(lock[0]))
                strengths.append(float(lock[2]) if len(lock) > 2 else 1.0)
                for group, mass in lock[1]:
                    group_index.extend(group)
                    group_start.append(len(group_index))
                    group_mass.append(mass)
            lock_group_start.append(len(group_mass))
        self.lock_weight = np.array(weights, dtype=np.float64)
        self.lock_strength = np.array(strengths, dtype=np.float64)
        self.lock_group_start = np.array(lock_group_start, dtype=np.int64)
        self.group_start = np.array(group_start, dtype=np.int64)
        self.group_index = np.array(group_index, dtype=np.int64)
        self.group_mass = np.array(group_mass, dtype=np.float64)
        self.reach = [np.empty((solver._num_nodes, solver.sizes[p])) for p in (0, 1)]
        self.version = [-1, -1]

    def _player(self, solver, player):
        version = solver._regret_version[player]
        if self.version[player] != version:
            reach = self.reach[player]
            reach[solver.tree.root] = solver.ranges[player]
            _player_pass(player, self.node_index, self.node_player, self.node_actions, self.node_row,
                         self.child_start, self.children, self.regret[player], self.uniform[player],
                         self.locked, self.lock_weight, self.lock_strength, self.lock_group_start,
                         self.group_start, self.group_index, self.group_mass, self.strategy[player], reach)
            self.version[player] = version

    def iterate(self, solver, positive_discount, negative_discount, average_weight):
        for traverser in (0, 1):
            self._player(solver, 0)
            self._player(solver, 1)
            values = solver._terminal_values(traverser, self.reach[1 - traverser])
            _backward_update(traverser, self.node_index, self.node_player, self.node_actions, self.node_row,
                             self.child_start, self.children, values, self.strategy[traverser],
                             self.regret[traverser], self.strategy_sum[traverser], self.reach[traverser],
                             positive_discount, negative_discount, average_weight)
            solver._regret_version[traverser] += 1


def create_passes(solver: RangeSolver) -> _FusedPasses | None:
    # The Hold'em solver has at most 1,326 combos. NumPy chunks long sums
    # above 8,192 and can use pairwise sums for singleton columns with many rows.
    if any(not 1 <= size <= 1326 for size in solver.sizes):
        return None
    if any(len(node.actions) >= 8 for node in solver.decisions) or any(
        not weights.flags.c_contiguous for weights in solver.ranges
    ):
        return None
    for node in solver.decisions:
        lock = solver.locks.get(node.index)
        if lock is not None and any(
            not -len(node.actions) <= action < len(node.actions) for group, _ in lock[1] for action in group
        ):
            return None  # preserve NumPy's checked indexing for malformed locks
    return _FusedPasses(solver)


def self_check() -> None:
    """Compile the passes and verify regrets, strategy sums and final policy."""
    from .combos import CLASS_COMBO_COUNT
    from .preflop import load_charts, load_class_equity

    rng = np.random.default_rng(1212)
    river = StreetTree(StreetState("river", 0, (0, 0), (10000, 10000), (150, 150), 100), POSTFLOP_MENU)
    charts = load_charts()
    preflop = charts.trees[min(charts.trees, key=lambda depth: abs(depth - 100))]
    counts = CLASS_COMBO_COUNT.astype(float)
    class_d, class_w = load_class_equity()
    cases = [("preflop", preflop, (counts, counts), class_d, class_w)]
    for name, sizes in (("small", (1, 31)), ("random", (129, 263)), ("large", (1326, 997))):
        ranges = tuple(rng.random(size) for size in sizes)
        ranges[0][0] = -0.0
        if name == "small":
            ranges[0][:] = -0.0
        cases.append((name, river, ranges, rng.uniform(-1, 1, sizes), rng.random(sizes) > 0.12))

    for name, tree, ranges, values, compat in cases:
        locks = {
            node.index: (0.65, (((0,), 0.35), (tuple(range(1, len(node.actions))), 0.65)), 0.5)
            for node in tree.nodes if node.kind == "decision" and len(node.actions) > 1
        }
        reference = RangeSolver(tree, ranges, values, compat, locks=locks, _allow_kernel=False)
        candidate = RangeSolver(tree, ranges, values, compat, locks=locks, _allow_kernel=False)
        candidate._kernel_passes = create_passes(candidate)
        if candidate._kernel_passes is None:
            raise RuntimeError(f"self-check {name} did not select the fused passes")
        for iteration in range(1, 5):
            reference.iterate()
            candidate.iterate()
            _check_bytes(name, iteration, "regret", reference.regret, candidate.regret)
            _check_bytes(name, iteration, "strategy sum", reference.strategy_sum, candidate.strategy_sum)
        _check_bytes(name, 4, "final policy", reference.final_policy(), candidate.final_policy())


def _check_bytes(case, iteration, quantity, expected, actual):
    for node, value in expected.items():
        if value.tobytes() != actual[node].tobytes():
            raise RuntimeError(f"self-check {case}, iteration {iteration}, node {node}: {quantity} differs")
