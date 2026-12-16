"""Exactness and selection tests for the optional compiled range solver."""
import importlib
import os
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
import numpy as np
import pytest

from solver import cfr
from solver.combos import CLASS_COMBO_COUNT
from solver.preflop import load_charts, load_class_equity
from solver.tree import POSTFLOP_MENU, StreetState, StreetTree


@pytest.fixture
def select(monkeypatch):
    monkeypatch.setattr(cfr, "_kernel_loaded", False)
    monkeypatch.setattr(cfr, "_kernel_factory", None)
    monkeypatch.setattr(cfr, "_kernel_fallback_reason", None)
    monkeypatch.setenv("POKER_COACH_SOLVER_KERNEL", "numba")


@pytest.fixture
def kernel():
    pytest.importorskip("numba")
    return importlib.import_module("solver.kernel_numba")


def river(stack=10000, player=0):
    return StreetTree(StreetState("river", player, (0, 0), (stack, stack), (350, 350), 100), POSTFLOP_MENU)


def storage(tmp_path, monkeypatch):
    from main import app

    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "storage.sqlite"))
    with TestClient(app) as client:
        response = client.get("/api/coach/storage")
    assert response.status_code == 200
    return response.json()


def test_default_does_not_import_numba():
    command = """
import sys
from fastapi.testclient import TestClient
import numpy as np
from main import app
from solver.cfr import RangeSolver
from solver.tree import POSTFLOP_MENU, StreetState, StreetTree

tree = StreetTree(StreetState("river", 0, (0, 0), (100, 100), (25, 25), 100), POSTFLOP_MENU)
ranges = (np.ones(2), np.ones(3))
solver = RangeSolver(tree, ranges, np.zeros((2, 3)), np.ones((2, 3), bool))
solver.solve(2)
with TestClient(app) as client:
    assert client.get("/api/coach/storage").json()["solver_kernel"] == "numpy"
assert "solver.kernel_numba" not in sys.modules
assert not any(name == "numba" or name.startswith("numba.") for name in sys.modules)
"""
    def run(env):
        result = subprocess.run([sys.executable, "-c", command], cwd=Path(__file__).parent,
                                env=env, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr

    env = os.environ.copy()
    env.pop("POKER_COACH_SOLVER_KERNEL", None)
    run(env)
    run({**env, "POKER_COACH_SOLVER_KERNEL": "numpy"})


def test_missing_numba_falls_back_once(select, tmp_path, monkeypatch, caplog):
    def missing(*args):
        raise ModuleNotFoundError("No module named 'numba'")

    monkeypatch.setattr(cfr, "import_module", missing)
    result = storage(tmp_path, monkeypatch)
    assert result["solver_kernel"] == "numpy"
    reason = result["solver_kernel_fallback_reason"]
    assert "ModuleNotFoundError" in reason and "numba" in reason
    assert cfr.solver_kernel_status()["solver_kernel_fallback_reason"] == reason
    assert caplog.text.count("Coach solver kernel fell back to NumPy") == 1
    weights = np.ones(2)
    solver = cfr.RangeSolver(river(), (weights, weights), np.zeros((2, 2)), np.ones((2, 2), dtype=bool))
    assert solver._kernel_passes is None
    assert solver.solve(2).iterations == 2


def test_self_check_mismatch_falls_back_once(select, kernel, tmp_path, monkeypatch, caplog):
    update = kernel._backward_update

    def mismatch(*args):
        update(*args)
        regrets = args[9]
        if regrets.size:
            regrets[0, 0] = np.nextafter(regrets[0, 0], np.inf)

    monkeypatch.setattr(kernel, "_backward_update", mismatch)
    result = storage(tmp_path, monkeypatch)
    assert result["solver_kernel"] == "numpy"
    reason = result["solver_kernel_fallback_reason"]
    assert "self-check preflop" in reason and "regret differs" in reason
    assert cfr.solver_kernel_status()["solver_kernel_fallback_reason"] == reason
    assert caplog.text.count("Coach solver kernel fell back to NumPy") == 1


def test_startup_self_check_enables_kernel(select, kernel, tmp_path, monkeypatch):
    from main import app

    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "startup.sqlite"))
    monkeypatch.delenv("POKER_COACH_WARMUP", raising=False)
    monkeypatch.setenv("POKER_COACH_EQUITY_WORKERS", "0")
    monkeypatch.setenv("POKER_COACH_PRESOLVE_WORKERS", "0")
    with TestClient(app) as client:
        # Check startup before calling the status endpoint, which can also load it lazily.
        assert cfr._kernel_loaded
        assert cfr._kernel_factory is kernel.create_passes, cfr._kernel_fallback_reason
        response = client.get("/api/coach/storage")
        assert response.json()["solver_kernel"] == "numba"
        assert "solver_kernel_fallback_reason" not in response.json()


def compare_bytes(reference, candidate, iterations):
    assert candidate._kernel_passes is not None, cfr.solver_kernel_status()
    for _ in range(iterations):
        reference.iterate()
        candidate.iterate()
        for node in reference.regret:
            diagnostic = (reference.iterations, node)
            assert reference.regret[node].tobytes() == candidate.regret[node].tobytes(), diagnostic
            assert reference.strategy_sum[node].tobytes() == candidate.strategy_sum[node].tobytes(), diagnostic
    left, right = reference.solve(0).average, candidate.solve(0).average
    assert left.keys() == right.keys()
    for node in left:
        assert left[node].tobytes() == right[node].tobytes(), node


def random_locks(rng, tree):
    locks = {}
    for node in tree.nodes:
        count = len(node.actions)
        if count < 2 or rng.random() < 0.55:
            continue
        order = rng.permutation(count).tolist()
        cut = int(rng.integers(1, count))
        target = rng.random()
        groups = ((tuple(order[:cut]), target), (tuple(order[cut:]), 1 - target))
        lock = (float(rng.random()), groups)
        locks[node.index] = (*lock, float(rng.choice([1.0, rng.random()]))) if node.index % 2 else lock
    return locks


def test_fused_matches_numpy_on_304_trees(select, kernel):
    rng = np.random.default_rng(20261212)
    for case in range(288):
        try:
            street = str(rng.choice(("flop", "turn", "river")))
            stack = int(rng.integers(250, 20000))
            player = int(rng.integers(2))
            state = StreetState(street, player, (0, 0), (stack, stack + 100), (75, 75), 100)
            tree = StreetTree(state, POSTFLOP_MENU)
            sizes = tuple(int(size) for size in rng.choice((1, 7, 8, 31, 63, 127, 128, 129, 256, 401), 2))
            ranges = tuple(rng.random(size) for size in sizes)
            if case % 7 == 0:
                ranges[player][:] = -0.0
            ranges[1 - player][0] = -0.0
            values = rng.uniform(-1, 1, sizes)
            compat = rng.random(sizes) > 0.25
            ids = tuple(np.sort(rng.choice(1326, size, replace=False)) for size in sizes) if case % 2 else None
            locks = random_locks(rng, tree)

            reference = cfr.RangeSolver(tree, ranges, values, compat, ids, locks, _allow_kernel=False)
            candidate = cfr.RangeSolver(tree, ranges, values, compat, ids, locks)
            compare_bytes(reference, candidate, 2 + case % 5)
        except AssertionError as exc:
            raise AssertionError(f"random tree {case}: {exc}") from exc

    charts = load_charts()
    values, compat = load_class_equity()
    counts = CLASS_COMBO_COUNT.astype(float)
    trees = list(charts.trees.values())
    for case in range(16):
        tree = trees[case % len(trees)]
        locks = random_locks(rng, tree)
        reference = cfr.RangeSolver(tree, (counts, counts), values, compat, locks=locks, _allow_kernel=False)
        candidate = cfr.RangeSolver(tree, (counts, counts), values, compat, locks=locks)
        compare_bytes(reference, candidate, 6)


def test_fused_cancel_and_resume(select, kernel):
    tree = river()
    ranges = (np.ones(50), np.ones(49))
    rng = np.random.default_rng(11)
    equity = rng.uniform(-1, 1, (50, 49))
    compat = np.ones((50, 49), bool)
    reference = cfr.RangeSolver(tree, ranges, equity, compat, _allow_kernel=False)
    candidate = cfr.RangeSolver(tree, ranges, equity, compat)
    checks = iter([False, False, True])

    with pytest.raises(cfr.SolveStopped):
        candidate.solve(10, stop=lambda: next(checks))
    assert candidate.iterations == 2
    reference.solve(2)
    compare_bytes(reference, candidate, 3)


def test_changed_node_locks_use_numpy_with_current_state(select, kernel):
    tree = river()
    ranges = (np.ones(8), np.ones(9))
    equity = np.random.default_rng(14).uniform(-1, 1, (8, 9))
    compat = np.ones_like(equity, dtype=bool)
    locks = {tree.root: (0.7, (((0,), 0.15), ((1,), 0.85)))}
    reference = cfr.RangeSolver(tree, ranges, equity, compat, locks=locks, _allow_kernel=False)
    candidate = cfr.RangeSolver(tree, ranges, equity, compat, locks=locks)
    compare_bytes(reference, candidate, 2)

    reference.locks.clear()
    # The NumPy oracle recomputes rather than reusing its old locked policy.
    reference._policy_cache = False
    candidate.locks.clear()
    reference.solve(3)
    candidate.solve(3)

    assert candidate._kernel_passes is None
    for node in reference.regret:
        assert reference.regret[node].tobytes() == candidate.regret[node].tobytes()
        assert reference.strategy_sum[node].tobytes() == candidate.strategy_sum[node].tobytes()
    for node, policy in reference.final_policy().items():
        assert policy.tobytes() == candidate.final_policy()[node].tobytes()


def test_outside_kernel_range_stays_on_numpy(select, kernel):
    ranges = (np.ones(1327), np.ones(1))
    equity = np.zeros((1327, 1))
    compat = np.ones_like(equity, dtype=bool)
    solver = cfr.RangeSolver(river(), ranges, equity, compat)
    assert cfr.solver_kernel_status()["solver_kernel"] == "numba"
    assert solver._kernel_passes is None
    assert solver.solve(1).iterations == 1
