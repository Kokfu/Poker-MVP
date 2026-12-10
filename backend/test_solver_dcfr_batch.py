"""Running the DCFR loop per depth group gives the per-node arithmetic bit for bit.

Every iteration's regrets and strategy sums, and the final policy, are
compared byte for byte (so a -0.0 that became +0.0 would fail) between the
depth-grouped loop and the per-node loop, over random trees, range sizes,
locks, signed zeros and empty reach.
"""

import numpy as np
import pytest

from solver.cfr import RangeSolver
from solver.tree import POSTFLOP_MENU, StreetState, StreetTree


def _signed_zeros(rng, values, share):
    """Replace a share of entries with +0.0 or -0.0."""
    mask = rng.random(values.shape) < share
    values[mask] = np.where(rng.random(int(mask.sum())) < 0.5, 0.0, -0.0)
    return values


def _random_state(rng):
    street = str(rng.choice(["flop", "turn", "river"]))
    stacks = [int(rng.integers(50, 30_000)), int(rng.integers(50, 30_000))]
    base = int(rng.integers(50, 3_000))
    if rng.random() < 0.35:
        # Facing a bet: a re-solve from the current state.
        bet = int(min(rng.integers(50, 2_000), stacks[1]))
        return StreetState(street, 0, (0, bet), (stacks[0], stacks[1] - bet), (base, base), max(bet, 100),
                           acted=(False, True), depth=1)
    return StreetState(street, int(rng.integers(2)), (0, 0), tuple(stacks), (base, base), 100)


def _case(rng, tree, sizes):
    ranges = [rng.random(size) * rng.choice([1e-6, 1.0, 50.0]) for size in sizes]
    for weights in ranges:
        _signed_zeros(rng, weights, rng.choice([0.0, 0.1, 0.6]))
    if rng.random() < 0.15:
        ranges[int(rng.integers(2))][:] = 0.0  # empty reach for one player
    d = _signed_zeros(rng, rng.uniform(-1, 1, sizes), rng.choice([0.0, 0.05, 0.5]))
    compat = rng.random(sizes) > rng.choice([0.0, 0.05, 0.5])
    combo_ids = None
    if rng.random() < 0.6:
        combo_ids = tuple(np.sort(rng.choice(1326, size, replace=False)) for size in sizes)
    locks = {}
    if rng.random() < 0.6:
        player = int(rng.integers(2))
        for node in tree.nodes:
            if node.kind == "decision" and node.player == player and rng.random() < 0.8 and len(node.actions) > 1:
                count = len(node.actions)
                # 1-3 disjoint groups in random order; some actions may belong to none.
                order = rng.permutation(count)
                cuts = sorted(rng.choice(np.arange(1, count), size=int(rng.integers(0, min(2, count - 1) + 1)),
                                         replace=False).tolist()) if count > 1 else []
                parts = [part for part in np.split(order, cuts) if len(part)]
                if len(parts) > 1 and rng.random() < 0.3:
                    parts = parts[:-1]
                groups = tuple((tuple(int(i) for i in part), float(rng.random())) for part in parts)
                locks[node.index] = (float(rng.random()), groups, float(rng.choice([1.0, rng.random()])))
    return tuple(ranges), d, compat, combo_ids, locks


def _pair(monkeypatch, tree, ranges, d, compat, combo_ids, locks):
    grouped = RangeSolver(tree, ranges, d, compat, combo_ids=combo_ids, locks=locks)
    with monkeypatch.context() as patched:
        patched.setattr(RangeSolver, "_batch_depth", False)
        single = RangeSolver(tree, ranges, d, compat, combo_ids=combo_ids, locks=locks)
    single._batch_targets = False  # the reference uses target_from_aggregate per node
    assert grouped._groups is not None and single._groups is None
    return grouped, single


def _assert_same(grouped, single, decisions):
    for node in decisions:
        assert grouped.regret[node.index].tobytes() == single.regret[node.index].tobytes()
        assert grouped.strategy_sum[node.index].tobytes() == single.strategy_sum[node.index].tobytes()


def _run(grouped, single, iterations):
    decisions = [node for node in single.tree.nodes if node.kind == "decision"]
    for _ in range(iterations):
        grouped.iterate()
        single.iterate()
        _assert_same(grouped, single, decisions)
    a, b = grouped.solve(0), single.solve(0)
    assert list(a.average) == list(b.average)
    for node, policy in b.average.items():
        assert a.average[node].tobytes() == policy.tobytes()


def test_grouped_dcfr_matches_per_node_on_random_trees(monkeypatch):
    rng = np.random.default_rng(20261210)
    for case in range(160):
        tree = StreetTree(_random_state(rng), POSTFLOP_MENU)
        sizes = tuple(int(rng.choice([1, 2, 3, rng.integers(4, 40), rng.integers(40, 400)])) for _ in range(2))
        grouped, single = _pair(monkeypatch, tree, *_case(rng, tree, sizes))
        _run(grouped, single, int(rng.integers(1, 25)))


@pytest.mark.parametrize("seed", range(4))
def test_grouped_dcfr_matches_per_node_on_locked_preflop_chart(monkeypatch, seed):
    from solver.combos import CLASS_COMBO_COUNT
    from solver.preflop import load_charts, load_class_equity

    charts = load_charts()
    depth = sorted(charts.trees)[seed % len(charts.trees)]
    tree = charts.trees[depth]
    class_d, class_w = load_class_equity()
    counts = CLASS_COMBO_COUNT.astype(float)
    rng = np.random.default_rng(seed)
    _, _, _, _, locks = _case(rng, tree, (len(counts), len(counts)))
    grouped, single = _pair(monkeypatch, tree, (counts, counts), class_d, class_w, None, locks)
    _run(grouped, single, 60)


def test_overlapping_lock_groups_use_the_per_node_targets(monkeypatch):
    rng = np.random.default_rng(3)
    state = StreetState("turn", 1, (0, 0), (8_000, 8_000), (700, 700), 100)
    tree = StreetTree(state, POSTFLOP_MENU)
    sizes = (60, 70)
    ranges = (rng.random(sizes[0]), rng.random(sizes[1]))
    d, compat = rng.uniform(-1, 1, sizes), rng.random(sizes) > 0.05
    locks = {node.index: (0.6, (((0, 1), 0.5), ((1,), 0.5)), 0.9)
             for node in tree.nodes if node.kind == "decision" and node.player == 0 and len(node.actions) > 1}
    grouped, single = _pair(monkeypatch, tree, ranges, d, compat, None, locks)
    _run(grouped, single, 15)
    assert grouped._target_plans and all(plan is None for plan in grouped._target_plans.values())


def test_subclasses_keep_the_per_node_loop():
    class Custom(RangeSolver):
        pass

    state = StreetState("river", 1, (0, 0), (5_000, 5_000), (500, 500), 100)
    tree = StreetTree(state, POSTFLOP_MENU)
    solver = Custom(tree, (np.ones(3), np.ones(4)), np.zeros((3, 4)), np.ones((3, 4), bool))
    assert solver._groups is None
