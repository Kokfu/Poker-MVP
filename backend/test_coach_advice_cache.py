from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
import sqlite3
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient
import numpy as np
import pytest

from coach import solve_disk
from coach.advisor import _SOLVES, CoachAdvisor
from coach.service import _PROFILES, advise, display_profile_for, log_hand, spot_to_dict
from coach.store import HandStore
from main import app
from solver.bot import _PREFLOP_CACHE, SolverBot
from solver.cfr import RangeSolver
from solver.exact_cache import ExactCache
from solver.preflop import load_charts, load_class_equity
from test_coach import spot


def comparable(response):
    result = deepcopy(response)
    result["explanation"].pop("solve_seconds", None)
    return result


def test_postflop_iteration_override_has_a_separate_solve_cache_key(monkeypatch, tmp_path):
    store = HandStore(tmp_path / "iterations.sqlite")
    flop = spot(("villain", "raise", 250), ("hero", "call"), board=("7h", "8d", "2c"), position="big_blind")
    budgets = []
    original = RangeSolver.solve

    def solve(self, iterations, *args, **kwargs):
        budgets.append(iterations)
        return original(self, iterations, *args, **kwargs)

    monkeypatch.setattr("coach.advisor._SOLVES", ExactCache(4))
    monkeypatch.setattr(RangeSolver, "solve", solve)
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    monkeypatch.setenv("POKER_COACH_POSTFLOP_ITERATIONS", "16")
    reduced = advise(flop, store=store)
    assert comparable(advise(flop, store=store)) == comparable(reduced)

    monkeypatch.delenv("POKER_COACH_POSTFLOP_ITERATIONS")
    default = advise(flop, store=store)
    assert comparable(advise(flop, store=store)) == comparable(default)
    assert budgets == [16, SolverBot.iterations["flop"]]


def test_cached_advice_matches_uncached_across_requests_and_profile_mutations(monkeypatch, tmp_path):
    store = HandStore(tmp_path / "isolated.sqlite")
    opponent = "Synthetic"
    flop = spot(("villain", "raise", 250), ("hero", "call"), board=("7h", "8d", "2c"), position="big_blind")
    turn = spot(("villain", "raise", 250), ("hero", "call"), ("hero", "check"), ("villain", "check"),
                board=("7h", "8d", "2c", "Jd"), position="big_blind")
    log_hand(spot(("hero", "raise", 250), ("villain", "fold")), opponent, store)

    calls = []
    orig_solve = SolverBot._solve

    def solve(self, state, *args, **kwargs):
        calls.append(state.street)
        return orig_solve(self, state, *args, **kwargs)

    monkeypatch.setattr(SolverBot, "_solve", solve)
    _SOLVES.clear()
    _PROFILES.clear()
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "0")
    baseline = [advise(item, opponent=opponent, store=store) for item in (flop, turn)]
    assert calls == ["flop", "flop", "turn"]

    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    calls.clear()
    for item, expected in zip((flop, turn), baseline, strict=True):
        assert comparable(advise(item, opponent=opponent, store=store)) == comparable(expected)
        assert comparable(advise(item, opponent=opponent, store=store)) == comparable(expected)
    assert calls == ["flop", "turn"]
    assert len(_PROFILES) == 1

    log_hand(spot(("hero", "fold")), opponent, store)
    assert advise(flop, opponent=opponent, store=store)["opponent_profile"]["hands_observed"] == 2
    assert len(_PROFILES) == 2
    assert store.delete_opponent(opponent) == 2
    after_delete = advise(turn, opponent=opponent, store=store)
    assert after_delete["opponent_profile"] is None and not after_delete["exploiting"]
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "0")
    assert comparable(advise(turn, opponent=opponent, store=store)) == comparable(after_delete)


def test_capped_coach_default_differs_from_confidence_opt_out_and_uses_separate_caches(monkeypatch, tmp_path):
    from test_coach_learning import FACING_BET, simulated_spots

    store = HandStore(tmp_path / "weighting.sqlite")
    opponent = "Synthetic Aggressive"
    for hand in simulated_spots("aggressive", 120):
        store.add(opponent, spot_to_dict(hand))

    solve = SolverBot._solve
    weighting_calls = []

    def counted(self, *args, **kwargs):
        weighting_calls.append(self.lock_weighting)
        return solve(self, *args, **kwargs)

    memory = ExactCache(4)
    monkeypatch.setattr("coach.advisor._SOLVES", memory)
    monkeypatch.setattr(SolverBot, "_solve", counted)
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    monkeypatch.setenv("POKER_COACH_SOLVE_DISK_CACHE", "1")
    monkeypatch.delenv("POKER_COACH_LOCK_WEIGHTING", raising=False)

    def advice():
        result = advise(FACING_BET, opponent, store=store, seed=1403)
        assert result["adjusted"]
        return result["advice"], result["explanation"]["probabilities"]

    capped = advice()
    assert set(weighting_calls) == {"capped"}
    capped_solves = len(weighting_calls)
    monkeypatch.setenv("POKER_COACH_LOCK_WEIGHTING", "confidence")
    uncapped = advice()
    assert uncapped[0] != capped[0]
    assert uncapped[1] != capped[1]
    assert set(weighting_calls[capped_solves:]) == {"confidence"}
    cold_solves = weighting_calls.copy()

    assert advice() == uncapped
    monkeypatch.delenv("POKER_COACH_LOCK_WEIGHTING")
    assert advice() == capped
    assert weighting_calls == cold_solves

    memory.clear()
    assert advice() == capped
    monkeypatch.setenv("POKER_COACH_LOCK_WEIGHTING", "confidence")
    assert advice() == uncapped
    assert weighting_calls == cold_solves


def test_coach_profile_window_changes_style_reads_and_separates_solves(monkeypatch, tmp_path):
    from test_coach_learning import FACING_BET, simulated_spots

    store = HandStore(tmp_path / "window.sqlite")
    opponent = "Changed style"
    for style in ("aggressive", "tight"):
        for hand in simulated_spots(style, 120):
            store.add(opponent, spot_to_dict(hand))

    solve = SolverBot._solve
    calls = []

    def counted(self, *args, **kwargs):
        calls.append(self.profile_window)
        return solve(self, *args, **kwargs)

    memory = ExactCache(12)
    monkeypatch.setattr("coach.advisor._SOLVES", memory)
    monkeypatch.setattr(SolverBot, "_solve", counted)
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    monkeypatch.setenv("POKER_COACH_SOLVE_DISK_CACHE", "1")
    monkeypatch.delenv("POKER_COACH_PROFILE_WINDOW", raising=False)

    def advice(window):
        if window is None:
            monkeypatch.delenv("POKER_COACH_PROFILE_WINDOW", raising=False)
        else:
            monkeypatch.setenv("POKER_COACH_PROFILE_WINDOW", str(window))
        result = advise(FACING_BET, opponent, store=store, seed=1)
        return result["advice"], result["explanation"]["probabilities"], result["opponent_profile"]["hands_observed"]

    display = display_profile_for(store, opponent)
    full = advice(None)
    recent = advice(120)
    assert recent[0] != full[0]
    assert recent[1] != full[1]
    assert (full[2], recent[2]) == (240, 120)
    assert display_profile_for(store, opponent) == {**display, "advice_window": 120}
    assert display["recent_play"]["hands_observed"] == 50
    assert advice(240) == full  # Identical profile evidence still uses its own cache entry.
    assert set(calls) == {None, 120, 240}
    cold_calls = calls.copy()

    for _ in range(2):
        assert advice(None) == full
        assert advice(120) == recent
        assert advice(240) == full
        assert calls == cold_calls
        memory.clear()  # The next requests must find the same distinct entries on disk.


def test_disk_advice_survives_memory_eviction_and_disposable_cache_damage(monkeypatch, tmp_path):
    store = HandStore(tmp_path / "reference.sqlite")
    cache = tmp_path / "reference.exact-solves.sqlite"
    flop = spot(("villain", "raise", 250), ("hero", "call"), board=("7h", "8d", "2c"), position="big_blind")
    calls = []
    solve = SolverBot._solve

    def counted(self, state, *args, **kwargs):
        calls.append(state.street)
        return solve(self, state, *args, **kwargs)

    monkeypatch.setattr(SolverBot, "_solve", counted)
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    monkeypatch.setenv("POKER_COACH_SOLVE_DISK_CACHE", "1")
    _SOLVES.clear()
    try:
        expected = comparable(advise(flop, store=store))
        assert calls == ["flop"]
        solve_disk.flush()  # cache writes run after the answer
        assert cache.is_file()
        _SOLVES.clear()
        assert comparable(advise(flop, store=store)) == expected
        assert calls == ["flop"]

        cache.write_bytes(b"unreadable SQLite cache")
        _SOLVES.clear()
        assert comparable(advise(flop, store=store)) == expected
        assert calls == ["flop", "flop"]
    finally:
        _SOLVES.clear()


def test_locked_preflop_disk_policy_matches_after_memory_eviction(monkeypatch, tmp_path):
    advisor = CoachAdvisor(seed=0, exploit=True, cache_solves=True, disk_path=tmp_path / "solves.sqlite")
    tree = advisor.charts.trees[100]
    root = tree.root
    groups = (((0,), 0.2), (tuple(range(1, len(tree.nodes[root].actions))), 0.8))
    solve = SolverBot._locked_preflop_policy
    calls = []

    def counted(self, *args):
        calls.append((self.lock_weighting, args[2]))
        return solve(self, *args)

    monkeypatch.setattr("solver.bot.PREFLOP_LOCKED_ITERATIONS", 3)
    monkeypatch.setattr(SolverBot, "_locked_preflop_policy", counted)
    initial = {root: (0.3, groups)}
    changed = {root: (0.3001, groups)}
    _PREFLOP_CACHE.clear()
    try:
        expected = advisor._preflop_policy(100, 0, initial)(root)
        solve_disk.flush()  # cache writes run after the answer
        assert advisor.disk_path.is_file()
        solve_disk.flush()
        _PREFLOP_CACHE.clear()
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        assert calls == [("confidence", initial)]
        advisor._preflop_policy(100, 0, changed)(root)

        advisor.lock_weighting = "capped"
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        solve_disk.flush()
        _PREFLOP_CACHE.clear()
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        advisor.lock_weighting = "confidence"
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        assert calls == [("confidence", initial), ("confidence", changed), ("capped", initial)]

        advisor.profile_window = 120
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        assert len(calls) == 4
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        solve_disk.flush()
        _PREFLOP_CACHE.clear()
        np.testing.assert_array_equal(advisor._preflop_policy(100, 0, initial)(root), expected)
        assert len(calls) == 4
    finally:
        solve_disk.flush()
        _PREFLOP_CACHE.clear()


def test_disk_keys_isolate_numeric_runtime_and_cpu_dispatch(monkeypatch):
    monkeypatch.setattr(solve_disk, "_runtime_revision", lambda: ("python", "numpy", "eval7-a"))
    monkeypatch.delenv("OPENBLAS_CORETYPE", raising=False)
    first = solve_disk._key_digest(("same",))
    assert solve_disk._key_digest(("same",)) == first

    monkeypatch.setattr(solve_disk, "_runtime_revision", lambda: ("python", "numpy", "eval7-b"))
    upgraded = solve_disk._key_digest(("same",))
    assert upgraded != first

    monkeypatch.setenv("OPENBLAS_CORETYPE", "Sandybridge")
    assert solve_disk._key_digest(("same",)) not in {first, upgraded}


def test_profile_is_only_loaded_for_hero_advice(monkeypatch, tmp_path):
    def unexpected_profile(*args, **kwargs):
        pytest.fail("this hand state needs no opponent profile")

    monkeypatch.setattr("coach.service.profile_for", unexpected_profile)
    store = HandStore(tmp_path / "reference.sqlite")
    for case, status in (
        (spot(position="big_blind"), "villain_to_act"),
        (spot(("hero", "raise", 250), ("villain", "call")), "need_board"),
        (spot(("hero", "fold")), "hand_complete"),
    ):
        assert advise(case, opponent="Synthetic", store=store)["status"] == status


def test_startup_warms_both_positions_for_an_existing_coach_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "warm.sqlite"))
    monkeypatch.setenv("POKER_COACH_WARMUP", "1")
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    monkeypatch.setattr("solver.bot.PREFLOP_LOCKED_ITERATIONS", 3)
    store = HandStore()
    folds = spot_to_dict(spot(("hero", "raise", 250), ("villain", "fold")))
    opens = spot_to_dict(spot(("villain", "raise", 250), ("hero", "fold"), position="big_blind"))
    for _ in range(24):
        store.add("Synthetic", folds)
        store.add("Synthetic", opens)

    load_charts.cache_clear()
    load_class_equity.cache_clear()
    _PREFLOP_CACHE.clear()
    try:
        with TestClient(app) as client:
            app.state.coach_warmup.join(timeout=30)
            assert not app.state.coach_warmup.is_alive()
            assert load_charts.cache_info().currsize == load_class_equity.cache_info().currsize == 1
            for position, actions in (
                ("button", []),
                ("big_blind", [{"actor": "villain", "action": "raise", "amount": 250}]),
            ):
                response = client.post("/api/coach/advise", json={
                    "hero_cards": ["5h", "5d"], "opponent": "Synthetic",
                    "hero_position": position, "actions": actions,
                })
                response.raise_for_status()
                result = response.json()
                assert result["explanation"]["source"] == "preflop_exploit"
                assert result["explanation"]["instrumentation"]["cache_hit"] is True
    finally:
        _PREFLOP_CACHE.clear()


def test_locked_preflop_cache_uses_the_actual_chart_tree(monkeypatch):
    first_tree, second_tree = object(), object()
    first = SolverBot(charts=SimpleNamespace(trees={100: first_tree}))
    second = SolverBot(charts=SimpleNamespace(trees={100: second_tree}))
    solved = []

    class StubSolver:
        def __init__(self, tree, *args, **kwargs):
            self.tree = tree

        def solve(self, iterations):
            solved.append(self.tree)
            choice = 0.2 if self.tree is first_tree else 0.8
            return SimpleNamespace(average={1: np.full((1, 169), choice)})

    monkeypatch.setattr("solver.bot.RangeSolver", StubSolver)
    locks = {1: (0.3, (((0,), .8), ((1,), .2)))}
    try:
        assert first._preflop_policy(100, 1, locks)(1)[0, 0] == 0.2
        assert second._preflop_policy(100, 1, locks)(1)[0, 0] == 0.8
        assert first._preflop_policy(100, 1, locks)(1)[0, 0] == 0.2
        assert solved == [first_tree, second_tree]
    finally:
        _PREFLOP_CACHE.clear()


def test_coach_warm_cache_cannot_round_distinct_opponent_locks_together(monkeypatch):
    advisor = CoachAdvisor(seed=0, exploit=True, cache_solves=True)
    simulator = SolverBot(charts=advisor.charts)
    solved = []

    class StubSolver:
        def __init__(self, *args, locks, **kwargs):
            self.weight = locks[1][0]

        def solve(self, iterations):
            solved.append(self.weight)
            return SimpleNamespace(average={1: np.full((1, 169), self.weight)})

    monkeypatch.setattr("solver.bot.RangeSolver", StubSolver)
    groups = (((0,), .8), ((1,), .2))
    try:
        assert simulator._preflop_policy(100, 1, {1: (.304, groups)})(1)[0, 0] == .304
        assert advisor._preflop_policy(100, 1, {1: (.3, groups)})(1)[0, 0] == .3
        assert advisor._preflop_policy(100, 1, {1: (.304, groups)})(1)[0, 0] == .304
        assert advisor._preflop_policy(100, 1, {1: (.3, groups)})(1)[0, 0] == .3
        assert solved == [.304, .3, .304]
    finally:
        _PREFLOP_CACHE.clear()


@pytest.mark.parametrize("fail_first", [False, True])
def test_coach_requests_share_pending_exact_preflop_policy(monkeypatch, fail_first):
    monkeypatch.setattr("solver.bot._PREFLOP_CACHE", OrderedDict())
    monkeypatch.setattr("solver.bot._PREFLOP_PENDING", {})
    solve_started, caller_waiting, release_solve = Event(), Event(), Event()
    solved = []

    class ObservedFuture(Future):
        def result(self, timeout=None):
            caller_waiting.set()
            return super().result(timeout=timeout)

    class StubSolver:
        def __init__(self, *args, locks, **kwargs):
            self.weight = locks[1][0]

        def solve(self, iterations):
            solved.append(self.weight)
            if self.weight == .3 and solved.count(.3) == 1:
                solve_started.set()
                assert release_solve.wait(10)
                if fail_first:
                    raise ValueError("induced solve failure")
            return SimpleNamespace(average={1: np.full((1, 169), self.weight)})

    monkeypatch.setattr("solver.bot.Future", ObservedFuture)
    monkeypatch.setattr("solver.bot.RangeSolver", StubSolver)
    groups = (((0,), .8), ((1,), .2))

    def solve(weight):
        advisor = CoachAdvisor(seed=0, exploit=True, cache_solves=True)
        return advisor._preflop_policy(100, 1, {1: (weight, groups)})(1)

    with ThreadPoolExecutor(max_workers=3) as workers:
        first = workers.submit(solve, .3)
        try:
            assert solve_started.wait(10)
            second = workers.submit(solve, .3)
            assert caller_waiting.wait(10)
            distinct = workers.submit(solve, .304)
            assert distinct.result(timeout=10)[0, 0] == .304
            assert solved == [.3, .304]
        finally:
            release_solve.set()
        if fail_first:
            for call in (first, second):
                with pytest.raises(ValueError, match="induced solve failure"):
                    call.result(timeout=10)
            assert solve(.3)[0, 0] == .3
            assert solved == [.3, .304, .3]
        else:
            np.testing.assert_array_equal(first.result(timeout=10), second.result(timeout=10))
            assert solved == [.3, .304]


def test_coach_store_closes_sqlite_connections_after_each_operation(monkeypatch, tmp_path):
    opened = []
    closed = []
    connect = sqlite3.connect

    class TrackedConnection(sqlite3.Connection):
        def close(self):
            closed.append(self)
            super().close()

    def tracked_connect(path, **kwargs):
        connection = connect(path, factory=TrackedConnection, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr("coach.store.sqlite3.connect", tracked_connect)
    monkeypatch.setenv("COACH_BACKUP_DIR", str(tmp_path / "backups"))
    store = HandStore(tmp_path / "handles.sqlite")
    assert closed == opened
    payload = spot_to_dict(spot(("hero", "fold")))
    store.add("practice", payload)
    # First save also opens a writer lock, online backup source/destination
    # and read-only verifier. Nested handles close in reverse order.
    assert len(opened) == 6 and sorted(map(id, closed)) == sorted(map(id, opened))
    assert store.hands("practice") == [payload]
    assert closed[-1] is opened[-1]
    assert store.delete_all() == 1
    assert len(opened) == 9 and sorted(map(id, closed)) == sorted(map(id, opened))


def test_default_solve_cache_lives_outside_the_synced_project_folder(monkeypatch, tmp_path):
    from coach.store import DEFAULT_PATH, solve_cache_path

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert solve_cache_path(DEFAULT_PATH) == tmp_path / "local" / "PokerCoach" / "coach.exact-solves.sqlite"
    scratch = tmp_path / "scratch.sqlite"
    assert solve_cache_path(scratch) == tmp_path / "scratch.exact-solves.sqlite"
    monkeypatch.delenv("LOCALAPPDATA")
    assert solve_cache_path(DEFAULT_PATH) == DEFAULT_PATH.with_suffix(".exact-solves.sqlite")


def test_delete_all_also_removes_the_solve_cache(tmp_path):
    from coach.store import solve_cache_path

    store = HandStore(tmp_path / "coach.sqlite")
    store.summary()
    cache = solve_cache_path(store.path)
    cache.write_bytes(b"cached strategies")
    store.delete_all()
    assert not cache.exists()


@pytest.mark.parametrize("street", ["preflop", "flop"])
@pytest.mark.parametrize("stage", ["solve", "pack"])
def test_delete_all_invalidates_a_pending_disk_cache_write(monkeypatch, tmp_path, street, stage):
    from coach.store import solve_cache_path

    store = HandStore(tmp_path / "pending.sqlite")
    store.add("Synthetic", {})
    cache = solve_cache_path(store.path)
    ready = Event()
    release = Event()

    def pause(at):
        if stage == at:
            ready.set()
            assert release.wait(timeout=5)

    if street == "preflop":
        value = {0: np.full((2, 3), .5)}
        tree = SimpleNamespace(nodes=[SimpleNamespace(kind="decision", index=0, actions=("fold", "call"))])
        original_savez = np.savez

        def pack(*args, **kwargs):
            pause("pack")
            return original_savez(*args, **kwargs)

        monkeypatch.setattr(solve_disk.np, "savez", pack)
    else:
        value = SimpleNamespace(solver=object(), unlocked_average=None, sized_info=None,
                                locked_nodes=1, candidate_locks=1, seconds=0.)

        def pack(solve):
            pause("pack")
            return b"synthetic disk cache payload"

        monkeypatch.setattr(solve_disk, "_pack", pack)

    def compute():
        pause("solve")
        return value

    def load():
        if street == "preflop":
            return solve_disk.load_preflop_policy(cache, ("test",), tree, 3, compute)
        return solve_disk.load_or_compute(cache, ("test",), None, None, None, compute)

    with ThreadPoolExecutor(max_workers=2) as worker:
        pending = worker.submit(load)
        try:
            assert ready.wait(timeout=5)
            # The deletion must finish before either the solve or payload is released.
            assert worker.submit(store.delete_all).result(timeout=3) == 1
        finally:
            release.set()
        assert pending.result(timeout=5) is value
    solve_disk.flush()
    assert not cache.exists()

    assert load() is value
    solve_disk.flush()
    assert cache.is_file()


def test_disk_cache_write_runs_after_the_answer(monkeypatch, tmp_path):
    store = HandStore(tmp_path / "behind.sqlite")
    store.summary()
    cache = tmp_path / "behind.exact-solves.sqlite"
    value = SimpleNamespace(solver=object(), unlocked_average=None, sized_info=None,
                            locked_nodes=1, candidate_locks=1, seconds=0.)
    release = Event()

    def pack(solve):
        assert release.wait(timeout=5)
        return b"synthetic disk cache payload"

    monkeypatch.setattr(solve_disk, "_pack", pack)
    try:
        # The answer comes back while its cache entry is still being packed.
        assert solve_disk.load_or_compute(cache, ("behind",), None, None, None, lambda: value) is value
        assert not cache.exists()
    finally:
        release.set()
    solve_disk.flush()
    connection = sqlite3.connect(cache)
    try:
        assert connection.execute("SELECT count(*) FROM exact_solves").fetchone() == (1,)
    finally:
        connection.close()


def test_showing_unadjusted_advice_keeps_the_adjusted_solves_in_memory(monkeypatch, tmp_path):
    """The Coach asks for both at every decision; the adjusted advice must not be solved again for that."""
    store = HandStore(tmp_path / "side-by-side.sqlite")
    opponent = "Synthetic"
    # A saved bet gives the reads that make adjusted and unadjusted solves different cache entries.
    store.add(opponent, spot_to_dict(spot(("villain", "raise", 250), ("hero", "call"), ("hero", "check"),
                                          ("villain", "bet", 200), ("hero", "fold"),
                                          board=("7h", "8d", "2c"), position="big_blind")))
    called = [("villain", "raise", 250), ("hero", "call")]
    checked = [("hero", "check"), ("villain", "check")]
    board = ("7h", "8d", "2c", "Jd", "3s")
    decisions = [spot(*called, *checked * street, board=board[:3 + street], position="big_blind") for street in range(3)]
    facing_bet = spot(*called, *checked * 2, ("hero", "check"), ("villain", "bet", 250), board=board, position="big_blind")
    solved = []
    original = RangeSolver.solve

    def solve(self, *args, **kwargs):
        solved.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(RangeSolver, "solve", solve)
    monkeypatch.setenv("POKER_COACH_SOLVE_CACHE", "1")
    monkeypatch.setenv("POKER_COACH_SOLVE_DISK_CACHE", "0")  # count memory misses only
    monkeypatch.setenv("POKER_COACH_POSTFLOP_ITERATIONS", "8")
    _SOLVES.clear()
    counts = []
    for item in (*decisions, facing_bet):
        for exploit in (True, False):
            solved.clear()
            advise(item, opponent=opponent, exploit=exploit, store=store)
            counts.append(len(solved))
    _SOLVES.clear()
    assert counts == [1, 1, 1, 1, 1, 1, 0, 0]
