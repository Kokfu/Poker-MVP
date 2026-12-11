"""Night 12 item 5: is a compiled (numba) kernel for the DCFR loop exact and worth it?

Research only. Nothing under ``backend/`` imports this file, and numba is not
a project dependency: run it with a throwaway virtual environment that has
numba (and the project's NumPy version), for example

    %TEMP%/poker-speed-1211/venv-numba/Scripts/python.exe -I autopilot/overnight/kernel_feasibility.py exact
    ... kernel_feasibility.py speed --out speed.json
    ... kernel_feasibility.py compile            (JIT compile time on first use)

The project's own site-packages (eval7 and friends, which ``solver`` imports)
are appended to ``sys.path`` after the throwaway environment's, read-only.

Two compiled variants of ``solver.cfr.RangeSolver`` are checked byte for byte
against it on every iteration (regrets, strategy sums, then the final policy):

* ``NodeKernelSolver``: one compiled call per node for the current strategy,
  the lock fit (group target + ``fit_frequencies``) and the regret/strategy
  update; the Python per-node loop stays.
* ``FusedSolver``: per traverser, one compiled call computes the player's
  current strategies with locks and its reach, and one does the whole
  backward pass with the regret and strategy updates. The float32 BLAS
  products in ``_terminal_values`` stay NumPy (left alone by the brief).

Exactness needs NumPy's own summation order: a sum along a contiguous axis
is ``0.0 + pairwise_sum`` (blocks of 8 accumulators up to 128 terms, split in
halves above that), and a sum across rows adds the rows one by one from
0.0. ``_pairwise`` copies that; no ``fastmath`` (it would reorder and contract).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import site
import statistics
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
PROJECT_SITE = Path(os.environ.get("POKER_PROJECT_SITE", "C:/Users/kokfu/OneDrive/Documents/Poker/poker-analyzer-mvp/backend/.venv/Lib/site-packages"))
CACHE = os.environ.get("KERNEL_CACHE", "0") == "1"
os.environ.setdefault("NUMBA_CACHE_DIR", str(Path(os.environ.get("TEMP", ".")) / "poker-speed-1211-numba-cache"))

sys.path.insert(0, str(BACKEND))
if PROJECT_SITE.is_dir():
    sys.path.append(str(PROJECT_SITE))

_IMPORT_START = time.perf_counter()
import numba  # noqa: E402
from numba import njit  # noqa: E402
import numpy as np  # noqa: E402

NUMBA_IMPORT_S = time.perf_counter() - _IMPORT_START

from solver.cfr import ALPHA, BETA, GAMMA, RangeSolver  # noqa: E402
from solver.tree import POSTFLOP_MENU, StreetState, StreetTree  # noqa: E402


# --------------------------------------------------------------- kernels
@njit(cache=CACHE)
def _block(a, s, n):
    """NumPy 1.26's float64 pairwise sum of a[s:s+n] for n <= 128 (contiguous)."""
    if n < 8:
        res = 0.0
        for i in range(n):
            res += a[s + i]
        return res
    r0 = a[s]; r1 = a[s + 1]; r2 = a[s + 2]; r3 = a[s + 3]
    r4 = a[s + 4]; r5 = a[s + 5]; r6 = a[s + 6]; r7 = a[s + 7]
    i = 8
    stop = n - (n % 8)
    while i < stop:
        r0 += a[s + i]; r1 += a[s + i + 1]; r2 += a[s + i + 2]; r3 += a[s + i + 3]
        r4 += a[s + i + 4]; r5 += a[s + i + 5]; r6 += a[s + i + 6]; r7 += a[s + i + 7]
        i += 8
    res = ((r0 + r1) + (r2 + r3)) + ((r4 + r5) + (r6 + r7))
    while i < n:
        res += a[s + i]
        i += 1
    return res


@njit(cache=CACHE)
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


@njit(cache=CACHE)
def _np_sum(a):
    """``a.sum()`` of a contiguous 1-D float64 array, bit for bit."""
    return 0.0 + _pairwise(a, 0, a.shape[0])


@njit(cache=CACHE)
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


@njit(cache=CACHE)
def _average(strategy_sum, uniform, out):
    actions, n = strategy_sum.shape
    for i in range(n):
        total = 0.0
        for a in range(actions):
            total += strategy_sum[a, i]
        if total > 0:
            for a in range(actions):
                out[a, i] = strategy_sum[a, i] / total
        else:
            for a in range(actions):
                out[a, i] = uniform[a, i]


@njit(cache=CACHE)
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


@njit(cache=CACHE)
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


@njit(cache=CACHE)
def _update_node(regret, strategy_sum, sigma, children, own, positive_discount, negative_discount,
                 average_weight, value):
    """One traverser node of ``RangeSolver.iterate``: value, regret and strategy-sum update."""
    actions, n = regret.shape
    for i in range(n):
        v = 0.0
        for a in range(actions):
            product = sigma[a, i] * children[a, i]
            v += product
        value[i] = v
    for a in range(actions):
        for i in range(n):
            r = regret[a, i]
            r = r * (positive_discount if r > 0 else negative_discount)
            regret[a, i] = r + (children[a, i] - value[i])
            s = strategy_sum[a, i] * average_weight
            strategy_sum[a, i] = s + own[i] * sigma[a, i]


# --------------------------------------------------------------- fused kernels
@njit(cache=CACHE)
def _player_pass(player, node_index, node_player, node_actions, node_row, child_start, children,
                 regret_rows, uniform_rows, locked, lock_weight, lock_strength, lock_group_start,
                 group_start, group_index, group_mass, root, root_reach, strategy_rows, reach):
    """Current strategies of ``player``'s nodes, locks applied in tree order, and its reach per node."""
    n = root_reach.shape[0]
    for i in range(n):
        reach[root, i] = root_reach[i]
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


@njit(cache=CACHE)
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


# --------------------------------------------------------------- solvers
def _lock_arrays(lock):
    weight, groups = lock[0], lock[1]
    strength = lock[2] if len(lock) > 2 else 1.0
    starts, indices, masses = [0], [], []
    for group, mass in groups:
        indices.extend(group)
        starts.append(len(indices))
        masses.append(mass)
    return (float(weight), float(strength), np.array(starts, dtype=np.int64), np.array(indices, dtype=np.int64),
            np.array(masses, dtype=np.float64))


class NodeKernelSolver(RangeSolver):
    """Same loop as ``RangeSolver``, with compiled per-node arithmetic."""

    _batch_locks = False  # the per-node fit; the batched fit equals it bit for bit

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._lock_data = {node: _lock_arrays(lock) for node, lock in self.locks.items()}

    def current(self, node):
        out = np.empty_like(self.regret[node.index])
        _current(self.regret[node.index], self._uniform[node.index], out)
        return out

    def average(self, node):
        out = np.empty_like(self.strategy_sum[node.index])
        _average(self.strategy_sum[node.index], self._uniform[node.index], out)
        return out

    def _fit_locked(self, node, strategies, own):
        sigma = np.ascontiguousarray(strategies[node.index])
        out = np.empty_like(sigma)
        _lock_node(sigma, np.ascontiguousarray(own), *self._lock_data[node.index], out)
        strategies[node.index] = out

    def iterate(self):
        self.iterations += 1
        t = self.iterations
        positive_discount = t ** ALPHA / (t ** ALPHA + 1)
        negative_discount = t ** BETA / (t ** BETA + 1)
        average_weight = (t / (t + 1)) ** GAMMA
        for traverser in (0, 1):
            strategies = self.policy(self.current)
            if self._policy_cache:
                own, opp = self._current_reaches(traverser, strategies)
            else:
                own, opp = self._reaches(traverser, lambda node: strategies[node.index])
            values = self._terminal_values(traverser, opp)
            for node in reversed(self.decisions):
                children = values[self._children[node.index]]
                if node.player != traverser:
                    values[node.index] = children.sum(axis=0)
                    continue
                value = np.empty(children.shape[1])
                _update_node(self.regret[node.index], self.strategy_sum[node.index],
                             np.ascontiguousarray(strategies[node.index]), children, own[node.index],
                             positive_discount, negative_discount, average_weight, value)
                values[node.index] = value
            self._regret_version[traverser] += 1


class FusedSolver(RangeSolver):
    """Two compiled calls per traverser around the unchanged BLAS products."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        decisions = self.decisions
        self._node_index = np.array([n.index for n in decisions], dtype=np.int64)
        self._node_player = np.array([n.player for n in decisions], dtype=np.int64)
        self._node_actions = np.array([len(n.actions) for n in decisions], dtype=np.int64)
        self._child_start = np.cumsum([0] + [len(n.actions) for n in decisions])[:-1].astype(np.int64)
        self._child_list = np.array([c for n in decisions for c in n.children], dtype=np.int64)
        rows, count = [], [0, 0]
        for n in decisions:
            rows.append(count[n.player])
            count[n.player] += len(n.actions)
        self._node_row = np.array(rows, dtype=np.int64)
        self._regret_rows = [np.zeros((count[p], self.sizes[p])) for p in (0, 1)]
        self._sum_rows = [np.zeros((count[p], self.sizes[p])) for p in (0, 1)]
        self._uniform_rows = [np.zeros((count[p], self.sizes[p])) for p in (0, 1)]
        self._strategy_rows = [np.zeros((count[p], self.sizes[p])) for p in (0, 1)]
        for n, row in zip(decisions, rows):
            span = slice(row, row + len(n.actions))
            self._uniform_rows[n.player][span] = self._uniform[n.index]
            # The per-node dictionaries become views of the stacked rows.
            self.regret[n.index] = self._regret_rows[n.player][span]
            self.strategy_sum[n.index] = self._sum_rows[n.player][span]
        locked = np.zeros(len(decisions), dtype=np.bool_)
        weights, strengths, lock_group_start, group_start, group_index, group_mass = [], [], [0], [0], [], []
        for d, n in enumerate(decisions):
            lock = self.locks.get(n.index)
            if lock is None:
                weights.append(0.0)
                strengths.append(1.0)
            else:
                locked[d] = True
                weight, strength, starts, indices, masses = _lock_arrays(lock)
                weights.append(weight)
                strengths.append(strength)
                for g in range(len(masses)):
                    group_index.extend(indices[starts[g]:starts[g + 1]].tolist())
                    group_start.append(len(group_index))
                    group_mass.append(masses[g])
            lock_group_start.append(len(group_mass))
        self._locked = locked
        self._lock_weight = np.array(weights)
        self._lock_strength = np.array(strengths)
        self._lock_group_start = np.array(lock_group_start, dtype=np.int64)
        self._group_start = np.array(group_start, dtype=np.int64)
        self._group_index = np.array(group_index, dtype=np.int64)
        self._group_mass = np.array(group_mass, dtype=np.float64)
        self._reach_rows = [np.zeros((self._num_nodes, self.sizes[p])) for p in (0, 1)]
        self._pass_version = [-1, -1]

    def _player(self, player):
        if self._pass_version[player] != self._regret_version[player]:
            _player_pass(player, self._node_index, self._node_player, self._node_actions, self._node_row,
                         self._child_start, self._child_list, self._regret_rows[player], self._uniform_rows[player],
                         self._locked, self._lock_weight, self._lock_strength, self._lock_group_start,
                         self._group_start, self._group_index, self._group_mass, self.tree.root,
                         self.ranges[player], self._strategy_rows[player], self._reach_rows[player])
            self._pass_version[player] = self._regret_version[player]

    def iterate(self):
        self.iterations += 1
        t = self.iterations
        positive_discount = t ** ALPHA / (t ** ALPHA + 1)
        negative_discount = t ** BETA / (t ** BETA + 1)
        average_weight = (t / (t + 1)) ** GAMMA
        for traverser in (0, 1):
            self._player(0)
            self._player(1)
            opponent = 1 - traverser
            values = self._terminal_values(traverser, self._reach_rows[opponent])
            _backward_update(traverser, self._node_index, self._node_player, self._node_actions, self._node_row,
                             self._child_start, self._child_list, values, self._strategy_rows[traverser],
                             self._regret_rows[traverser], self._sum_rows[traverser], self._reach_rows[traverser],
                             positive_discount, negative_discount, average_weight)
            self._regret_version[traverser] += 1

    def current(self, node):  # used by the final policy path only through RangeSolver.policy
        out = np.empty_like(self.regret[node.index])
        _current(self.regret[node.index], self._uniform[node.index], out)
        return out


# --------------------------------------------------------------- random cases (night 11's generator)
def _signed_zeros(rng, values, share):
    mask = rng.random(values.shape) < share
    values[mask] = np.where(rng.random(int(mask.sum())) < 0.5, 0.0, -0.0)
    return values


def _random_state(rng):
    street = str(rng.choice(["flop", "turn", "river"]))
    stacks = [int(rng.integers(50, 30_000)), int(rng.integers(50, 30_000))]
    base = int(rng.integers(50, 3_000))
    if rng.random() < 0.35:
        bet = int(min(rng.integers(50, 2_000), stacks[1]))
        return StreetState(street, 0, (0, bet), (stacks[0], stacks[1] - bet), (base, base), max(bet, 100),
                           acted=(False, True), depth=1)
    return StreetState(street, int(rng.integers(2)), (0, 0), tuple(stacks), (base, base), 100)


def _random_locks(rng, tree, player=None, chance=0.6):
    locks = {}
    if rng.random() < chance:
        player = int(rng.integers(2)) if player is None else player
        for node in tree.nodes:
            if node.kind == "decision" and node.player == player and rng.random() < 0.8 and len(node.actions) > 1:
                count = len(node.actions)
                order = rng.permutation(count).tolist()
                parts = int(rng.integers(1, min(3, count) + 1))
                cuts = sorted(rng.choice(np.arange(1, count), parts - 1, replace=False).tolist()) if parts > 1 else []
                pieces = [order[a:b] for a, b in zip([0] + cuts, cuts + [count])]
                if rng.random() < 0.3 and len(pieces[-1]) > 1:
                    pieces[-1] = pieces[-1][:-1]  # some actions in no group
                masses = rng.dirichlet(np.ones(len(pieces)))
                groups = tuple((tuple(int(i) for i in piece), float(mass)) for piece, mass in zip(pieces, masses))
                locks[node.index] = (float(rng.random()), groups, float(rng.choice([1.0, rng.random()])))
    return locks


def _case(rng, tree, sizes):
    ranges = [rng.random(size) * rng.choice([1e-6, 1.0, 50.0]) for size in sizes]
    for weights in ranges:
        _signed_zeros(rng, weights, rng.choice([0.0, 0.1, 0.6]))
    if rng.random() < 0.15:
        ranges[int(rng.integers(2))][:] = 0.0
    d = _signed_zeros(rng, rng.uniform(-1, 1, sizes), rng.choice([0.0, 0.05, 0.5]))
    compat = rng.random(sizes) > rng.choice([0.0, 0.05, 0.5])
    combo_ids = None
    if rng.random() < 0.6:
        combo_ids = tuple(np.sort(rng.choice(1326, size, replace=False)) for size in sizes)
    return tuple(ranges), d, compat, combo_ids, _random_locks(rng, tree)


def _differences(reference, candidate, iterations):
    """First difference (iteration, what, node) between two solvers run side by side, or None."""
    decisions = [node for node in reference.tree.nodes if node.kind == "decision"]
    for _ in range(iterations):
        reference.iterate()
        candidate.iterate()
        for node in decisions:
            if reference.regret[node.index].tobytes() != candidate.regret[node.index].tobytes():
                return {"iteration": reference.iterations, "what": "regret", "node": node.index}
            if reference.strategy_sum[node.index].tobytes() != candidate.strategy_sum[node.index].tobytes():
                return {"iteration": reference.iterations, "what": "strategy_sum", "node": node.index}
    a, b = reference.solve(0).average, candidate.solve(0).average
    for node, policy in a.items():
        if policy.tobytes() != b[node].tobytes():
            return {"iteration": reference.iterations, "what": "final_policy", "node": node}
    return None


def exact(args):
    from solver.combos import CLASS_COMBO_COUNT
    from solver.preflop import load_charts, load_class_equity

    rng = np.random.default_rng(args.seed)
    report = {"numba": numba.__version__, "numpy": np.__version__, "seed": args.seed, "cases": 0,
              "solvers": {"node": {"exact": 0, "differs": []}, "fused": {"exact": 0, "differs": []}}}
    started = time.perf_counter()
    for case in range(args.trees):
        tree = StreetTree(_random_state(rng), POSTFLOP_MENU)
        sizes = tuple(int(rng.integers(400, 1327)) if args.large else
                      int(rng.choice([1, 2, 3, rng.integers(4, 40), rng.integers(40, 400)])) for _ in range(2))
        data = _case(rng, tree, sizes)
        iterations = int(rng.integers(1, 25))
        for name, cls in (("node", NodeKernelSolver), ("fused", FusedSolver)):
            ranges, d, compat, combo_ids, locks = data
            reference = RangeSolver(tree, ranges, d, compat, combo_ids=combo_ids, locks=locks)
            candidate = cls(tree, ranges, d, compat, combo_ids=combo_ids, locks=locks)
            difference = _differences(reference, candidate, iterations)
            entry = report["solvers"][name]
            if difference is None:
                entry["exact"] += 1
            else:
                entry["differs"].append({"case": case, "sizes": sizes, "locks": len(locks), **difference})
        report["cases"] += 1
    charts = load_charts()
    class_d, class_w = load_class_equity()
    counts = CLASS_COMBO_COUNT.astype(float)
    for seed in range(args.preflop):
        depth = sorted(charts.trees)[seed % len(charts.trees)]
        tree = charts.trees[depth]
        locks = _random_locks(np.random.default_rng(seed), tree, player=seed % 2, chance=1.0)
        for name, cls in (("node", NodeKernelSolver), ("fused", FusedSolver)):
            reference = RangeSolver(tree, (counts, counts), class_d, class_w, locks=locks)
            candidate = cls(tree, (counts, counts), class_d, class_w, locks=locks)
            difference = _differences(reference, candidate, args.preflop_iterations)
            entry = report["solvers"][name]
            if difference is None:
                entry["exact"] += 1
            else:
                entry["differs"].append({"preflop_depth": depth, "locks": len(locks), **difference})
        report["cases"] += 1
    report["seconds"] = round(time.perf_counter() - started, 1)
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


# --------------------------------------------------------------- speed
def _street_case(rng, street, combos):
    pot = int(rng.integers(300, 2_400))
    stacks = (10_000 - pot // 2, 10_000 - pot // 2)  # 100 big blinds of 100 chips
    tree = StreetTree(StreetState(street, int(rng.integers(2)), (0, 0), stacks, (pot // 2, pot // 2), 100), POSTFLOP_MENU)
    ids = [np.sort(rng.choice(1326, combos, replace=False)) for _ in range(2)]
    ranges = tuple(rng.random(combos) for _ in range(2))
    d = rng.uniform(-1, 1, (combos, combos))
    compat = rng.random((combos, combos)) > 0.1
    locks = _random_locks(rng, tree, player=int(rng.integers(2)), chance=1.0)
    return tree, ranges, d, compat, tuple(ids), locks


def _time(cls, case, iterations, repeats):
    tree, ranges, d, compat, ids, locks = case
    times = []
    for _ in range(repeats):
        solver = cls(tree, ranges, d, compat, combo_ids=ids, locks=locks)
        started = time.perf_counter()
        solver.solve(iterations)
        times.append(time.perf_counter() - started)
    return statistics.median(times)


def speed(args):
    from solver.combos import CLASS_COMBO_COUNT
    from solver.preflop import load_charts, load_class_equity

    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    rng = np.random.default_rng(args.seed)
    # Compile everything once before timing.
    warm = _street_case(rng, "river", 20)
    for cls in (NodeKernelSolver, FusedSolver):
        _time(cls, warm, 2, 1)
    report = {"numba": numba.__version__, "numpy": np.__version__, "repeats": args.repeats, "streets": {}}
    plan = {"flop": (900, 60), "turn": (600, 70), "river": (300, 80)}  # combos, the bot's iterations
    for street, (combos, iterations) in plan.items():
        rows = []
        for tree_number in range(args.trees):
            case = _street_case(rng, street, combos)
            row = {name: _time(cls, case, iterations, args.repeats)
                   for name, cls in (("numpy", RangeSolver), ("node", NodeKernelSolver), ("fused", FusedSolver))}
            rows.append(row)
        report["streets"][street] = _speed_summary(rows, combos, iterations)
        print(street, json.dumps(report["streets"][street]), flush=True)
    charts = load_charts()
    class_d, class_w = load_class_equity()
    counts = CLASS_COMBO_COUNT.astype(float)
    rows = []
    for tree_number in range(args.trees):
        tree = charts.trees[100]
        locks = _random_locks(rng, tree, player=tree_number % 2, chance=1.0)
        case = (tree, (counts, counts), class_d, class_w, None, locks)
        rows.append({name: _time(cls, case, 250, args.repeats)
                     for name, cls in (("numpy", RangeSolver), ("node", NodeKernelSolver), ("fused", FusedSolver))})
    report["preflop_resolve"] = _speed_summary(rows, 169, 250)
    print("preflop", json.dumps(report["preflop_resolve"]), flush=True)
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")


def _speed_summary(rows, combos, iterations):
    summary = {"combos": combos, "iterations": iterations, "trees": len(rows)}
    for name in ("numpy", "node", "fused"):
        summary[f"{name}_median_s"] = round(statistics.median(row[name] for row in rows), 4)
    for name in ("node", "fused"):
        summary[f"{name}_speedup_percent"] = round(100 * (1 - statistics.median(row[name] / row["numpy"] for row in rows)), 1)
    return summary


# --------------------------------------------------------------- compile time
def compile_child(args):
    """In a fresh process: time the first solve (JIT compile on first use) and a second one."""
    started = time.perf_counter()
    rng = np.random.default_rng(1)
    case = _street_case(rng, "river", 50)
    cls = {"node": NodeKernelSolver, "fused": FusedSolver}[args.solver]
    first = _time(cls, case, 2, 1)
    second = _time(cls, case, 2, 1)
    print(json.dumps({"solver": args.solver, "cache": CACHE, "numba_import_s": round(NUMBA_IMPORT_S, 3),
                      "first_solve_s": round(first, 3), "second_solve_s": round(second, 4),
                      "process_s": round(time.perf_counter() - started + NUMBA_IMPORT_S, 3)}))


def compile_report(args):
    import shutil

    results = []
    cache_dir = Path(os.environ["NUMBA_CACHE_DIR"])
    for solver in ("node", "fused"):
        shutil.rmtree(cache_dir, ignore_errors=True)
        for cache, label in (("0", "no cache"), ("1", "cache=True, first start (writes the cache)"),
                             ("1", "cache=True, later start (reads the cache)")):
            env = {**os.environ, "KERNEL_CACHE": cache}
            started = time.perf_counter()
            done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "compile-child", "--solver", solver],
                                  capture_output=True, text=True, env=env)
            wall = time.perf_counter() - started
            row = json.loads(done.stdout.strip().splitlines()[-1]) if done.returncode == 0 else {"error": done.stderr[-600:]}
            row.update({"label": label, "wall_s": round(wall, 3)})
            results.append(row)
            print(json.dumps(row), flush=True)
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")


def reference(args):
    """The 192-spot first-use reference run with every ``RangeSolver`` the Coach builds replaced by a kernel variant.

    The fingerprints must still match byte for byte; the timings are the same
    first-use measure as ``python -m coach.reference_spots``. Kernels are
    compiled before the run starts, so the timings exclude JIT compiling."""
    from coach import reference_spots, solve_disk
    from solver import bot

    if args.solver != "none":  # "none": the same run in this environment with NumPy's RangeSolver
        cls = {"node": NodeKernelSolver, "fused": FusedSolver}[args.solver]
        _time(cls, _street_case(np.random.default_rng(1), "river", 20), 2, 1)  # compile first
        bot.RangeSolver = cls
        solve_disk.RangeSolver = cls
    sys.argv = ["coach.reference_spots", *args.rest]
    os.chdir(BACKEND)
    return reference_spots.main()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("exact")
    check.add_argument("--trees", type=int, default=240)
    check.add_argument("--preflop", type=int, default=8)
    check.add_argument("--preflop-iterations", type=int, default=40)
    check.add_argument("--seed", type=int, default=20261211)
    check.add_argument("--large", action="store_true", help="ranges of 400-1326 combos")
    check.add_argument("--out")
    timing = sub.add_parser("speed")
    timing.add_argument("--trees", type=int, default=5)
    timing.add_argument("--repeats", type=int, default=5)
    timing.add_argument("--seed", type=int, default=1211)
    timing.add_argument("--out")
    child = sub.add_parser("compile-child")
    child.add_argument("--solver", choices=["node", "fused"], required=True)
    report = sub.add_parser("compile")
    report.add_argument("--out")
    spots = sub.add_parser("reference")
    spots.add_argument("--solver", choices=["none", "node", "fused"], default="fused")
    spots.add_argument("rest", nargs=argparse.REMAINDER, help="arguments for coach.reference_spots (never --record)")
    args = parser.parse_args()
    if args.command == "reference" and "--record" in args.rest:
        parser.error("--record is forbidden")
    {"exact": exact, "speed": speed, "compile-child": compile_child, "compile": compile_report,
     "reference": reference}[args.command](args)


if __name__ == "__main__":
    main()
