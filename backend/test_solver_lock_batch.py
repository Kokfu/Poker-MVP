"""Fitting the locked nodes of one depth together gives the single-node arithmetic bit for bit."""

import numpy as np
import pytest

from solver.cfr import RangeSolver, fit_frequencies, fit_frequencies_many
from solver.tree import POSTFLOP_MENU, StreetState, StreetTree


def test_batched_fit_matches_single_node_fits():
    rng = np.random.default_rng(20261208)
    for _ in range(300):
        nodes = int(rng.integers(1, 6))
        combos = int(rng.integers(1, 900))
        actions = rng.integers(2, 6, size=nodes)
        width = int(actions.max())
        sigma = np.zeros((nodes, width, combos))
        reach = rng.random((nodes, combos)) * rng.choice([1e-4, 1.0, 40.0])
        target = np.zeros((nodes, width))
        expected = []
        for row, count in enumerate(actions):
            values = rng.random((count, combos))
            values[rng.integers(count)] *= rng.random() < 0.3
            values /= values.sum(axis=0, keepdims=True)
            sigma[row, :count] = values
            target[row, :count] = rng.random(count) * (rng.random(count) > 0.2)
            expected.append(fit_frequencies(values, reach[row], target[row, :count]))
        fitted = fit_frequencies_many(sigma, reach, target, actions)
        for row, count in enumerate(actions):
            assert np.array_equal(fitted[row, :count], expected[row])
            assert not fitted[row, count:].any()


def _locked_solver(batch, *, empty_reach=False):
    rng = np.random.default_rng(7)
    state = StreetState("turn", 1, (0, 0), (8_000, 8_000), (700, 700), 100)
    tree = StreetTree(state, POSTFLOP_MENU)
    sizes = (90, 80)
    ranges = [rng.random(sizes[0]), rng.random(sizes[1])]
    if empty_reach:
        ranges[0][:] = 0.0
    d = rng.uniform(-1, 1, sizes)
    compat = rng.random(sizes) > 0.05
    locks = {}
    for node in tree.nodes:
        if node.kind == "decision":
            count = len(node.actions)
            groups = ((tuple(range(count - 1)), 0.6), ((count - 1,), 0.4))
            locks[node.index] = (0.7, groups, 0.8 if node.index % 3 else 1.0)
    solver = RangeSolver(tree, tuple(ranges), d, compat, locks=locks)
    solver._batch_locks = batch
    return solver


@pytest.mark.parametrize("empty_reach", [False, True])
def test_batched_locks_give_identical_policies(empty_reach):
    batched = _locked_solver(True, empty_reach=empty_reach).solve(12).average
    single = _locked_solver(False, empty_reach=empty_reach).solve(12).average
    assert batched.keys() == single.keys()
    for node, policy in single.items():
        assert batched[node].tobytes() == policy.tobytes()
