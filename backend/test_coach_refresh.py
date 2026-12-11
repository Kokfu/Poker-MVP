"""Locked preflop policies rebuilt after a logged hand (POKER_COACH_REFRESH_AFTER_LOG)."""

import json

from fastapi.testclient import TestClient
import pytest

from coach import refresh
from coach.reference_spots import REFERENCE, fingerprint
from coach.store import HandStore
from solver import bot

OPPONENT = "Reference tight"


@pytest.fixture
def coach_env(tmp_path, monkeypatch):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "coach.sqlite"))
    for name, value in {"POKER_COACH_WARMUP": "0", "POKER_COACH_RIVER_SHADOW": "0",
                        "POKER_COACH_PERSISTENT_RANGES": "0", "POKER_COACH_SOLVE_CACHE": "1",
                        "POKER_COACH_SOLVE_DISK_CACHE": "1", "POKER_COACH_EQUITY_WORKERS": "0",
                        "OPENBLAS_NUM_THREADS": "1"}.items():
        monkeypatch.setenv(name, value)
    hands = json.loads(REFERENCE.read_text(encoding="utf-8"))["histories"][OPPONENT]
    store = HandStore()
    for hand in hands[:24]:
        store.add(OPPONENT, hand)
    calls = []
    original = bot.SolverBot._locked_preflop_policy

    def counted(self, *args):
        calls.append(args[1])
        return original(self, *args)

    monkeypatch.setattr(bot.SolverBot, "_locked_preflop_policy", counted)
    return hands, calls


def _clear_memory():
    from coach.advisor import _SOLVES
    from coach.service import _PROFILES

    _SOLVES.clear()
    _PROFILES.clear()
    bot._EQUITY_CACHE.clear()
    bot._PREFLOP_CACHE.clear()


def _first_decision(hand):
    return {**hand, "actions": [], "opponent": OPPONENT} if hand["hero_position"] == "button" else {
        **hand, "actions": hand["actions"][:1], "opponent": OPPONENT}


def _next_hand(hands):
    return next(hand for hand in hands[25:] if hand["hero_position"] == "big_blind"
                and hand["actions"][0]["action"] == "raise")


def test_refresh_after_log_prepares_the_next_hand_exactly(coach_env, tmp_path, monkeypatch):
    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "1")
    from main import app

    _clear_memory()
    following = _first_decision(_next_hand(hands))
    with TestClient(app) as client:
        assert client.post("/api/coach/hands", json={**hands[24], "opponent": OPPONENT}).status_code == 200
        refresh.wait()
        rebuilt = len(calls)
        assert rebuilt >= 1  # both seats' locked policies for the new profile
        warm = client.post("/api/coach/advise", json=following).json()
        assert len(calls) == rebuilt  # the next hand's first request found them ready
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "0")
    _clear_memory()
    (tmp_path / "coach.exact-solves.sqlite").unlink(missing_ok=True)
    with TestClient(app) as client:
        cold = client.post("/api/coach/advise", json=following).json()
    assert len(calls) > rebuilt
    assert fingerprint(warm) == fingerprint(cold)


def test_refresh_is_on_by_default(coach_env, monkeypatch):
    hands, calls = coach_env
    monkeypatch.delenv("POKER_COACH_REFRESH_AFTER_LOG", raising=False)
    from main import app

    _clear_memory()
    with TestClient(app) as client:
        assert client.post("/api/coach/hands", json={**hands[24], "opponent": OPPONENT}).status_code == 200
        refresh.wait()
    assert len(calls) >= 1


def test_refresh_can_be_turned_off(coach_env, monkeypatch):
    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "0")
    from main import app

    _clear_memory()
    with TestClient(app) as client:
        assert client.post("/api/coach/hands", json={**hands[24], "opponent": OPPONENT}).status_code == 200
        refresh.wait()
    assert calls == []


def test_request_takes_over_the_rebuilds_profile_build(coach_env, tmp_path, monkeypatch):
    """A request during the rebuild's profile build waits for it: the profile is built once."""
    import threading

    from coach import service
    from main import CoachAdviseRequest, coach_advise

    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "1")
    _clear_memory()
    service.log_hand(service.spot_from_dict(hands[24]), OPPONENT)
    started, release = threading.Event(), threading.Event()
    builds = []
    original = service._build_profile

    def slow_build(rows, observer=None, **options):
        if observer is not None:
            builds.append(threading.current_thread().name)
            started.set()
            release.wait(30)
        return original(rows, observer, **options)

    monkeypatch.setattr(service, "_build_profile", slow_build)
    following = _first_decision(_next_hand(hands))
    rebuild = threading.Thread(target=refresh._refresh, args=(OPPONENT,), name="rebuild")
    with refresh._LOCK:
        refresh._PENDING[OPPONENT] = service.spot_from_dict(hands[24])
    rebuild.start()
    assert started.wait(30)
    answers = []
    request = threading.Thread(target=lambda: answers.append(coach_advise(CoachAdviseRequest(**following))))
    request.start()
    release.set()
    request.join(60)
    rebuild.join(60)
    assert builds == ["rebuild"]  # the request reused the rebuild's profile build
    assert len(calls) == 1  # one locked preflop solve between them
    monkeypatch.setattr(service, "_build_profile", original)
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "0")
    from coach import solve_disk

    solve_disk.flush()  # cache writes queued after the answers land before the cache is deleted
    _clear_memory()
    (tmp_path / "coach.exact-solves.sqlite").unlink(missing_ok=True)
    cold = coach_advise(CoachAdviseRequest(**following))
    assert fingerprint(answers[0]) == fingerprint(cold)


def test_rebuild_gives_way_to_a_request_in_progress(coach_env, monkeypatch):
    from coach import service

    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "1")
    _clear_memory()
    with refresh._LOCK:
        refresh._PENDING[OPPONENT] = service.spot_from_dict(hands[24])
    with refresh.foreground():
        refresh._refresh(OPPONENT)  # stops before its preflop solve, without an error
    assert calls == []
    assert not service._PROFILES_PENDING


# ---- C2 (night 12): a rebuild stops inside its locked preflop solve ----


def test_solve_stop_check_ends_a_solve_between_iterations():
    from solver.cfr import RangeSolver, SolveStopped
    from solver.combos import CLASS_COMBO_COUNT
    from solver.preflop import load_charts, load_class_equity

    tree = next(iter(load_charts().trees.values()))
    class_d, class_w = load_class_equity()
    counts = CLASS_COMBO_COUNT.astype(float)
    solver = RangeSolver(tree, (counts, counts), class_d, class_w)
    checks = []
    with pytest.raises(SolveStopped):
        solver.solve(10, stop=lambda: checks.append(1) or len(checks) > 3)
    assert solver.iterations == 3


def _blocked_rebuild(monkeypatch, hands):
    """Start a rebuild that pauses inside its locked preflop solve (before iteration 6)."""
    import threading

    from coach import service
    from solver import cfr

    inside, release = threading.Event(), threading.Event()
    reached = []
    original = cfr.RangeSolver.iterate

    def iterate(self):
        if self.sizes[0] == 169 and threading.current_thread().name == "rebuild":
            reached.append(self.iterations)
            if self.iterations == 5:
                inside.set()
                release.wait(30)
        return original(self)

    monkeypatch.setattr(cfr.RangeSolver, "iterate", iterate)
    service.log_hand(service.spot_from_dict(hands[24]), OPPONENT)
    with refresh._LOCK:
        refresh._PENDING[OPPONENT] = service.spot_from_dict(hands[24])
    rebuild = threading.Thread(target=refresh._refresh, args=(OPPONENT,), name="rebuild")
    rebuild.start()
    assert inside.wait(60)
    return rebuild, release, reached


def _preflop_rows(path):
    import sqlite3
    from contextlib import closing

    if not path.is_file():
        return 0
    with closing(sqlite3.connect(path)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "preflop_policies" not in tables:
            return 0
        return connection.execute("SELECT COUNT(*) FROM preflop_policies").fetchone()[0]


def _cold_answer(tmp_path, monkeypatch, following):
    from coach import solve_disk
    from main import CoachAdviseRequest, coach_advise

    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "0")
    solve_disk.flush()  # cache writes queued after the answers land before the cache is deleted
    _clear_memory()
    (tmp_path / "coach.exact-solves.sqlite").unlink(missing_ok=True)
    return coach_advise(CoachAdviseRequest(**following))


def test_rebuild_stops_inside_its_preflop_solve_for_a_request_in_progress(coach_env, tmp_path, monkeypatch, caplog):
    from coach import solve_disk
    from coach.advisor import _SOLVES

    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "1")
    _clear_memory()
    rebuild, release, reached = _blocked_rebuild(monkeypatch, hands)
    try:
        with refresh.foreground():  # a request in progress that does not wait on this solve
            release.set()
            rebuild.join(60)
        assert not rebuild.is_alive()
    finally:
        release.set()
    solve_disk.flush()
    assert len(calls) == 1 and max(reached) == 5  # stopped at the next check, no result kept
    assert not bot._PREFLOP_CACHE and not bot._PREFLOP_PENDING
    assert not _SOLVES._values and not _SOLVES._pending
    assert _preflop_rows(tmp_path / "coach.exact-solves.sqlite") == 0
    assert "refresh failed" not in caplog.text


def test_rebuild_finishes_its_preflop_solve_when_a_request_waits_for_it(coach_env, tmp_path, monkeypatch):
    import threading
    import time

    from main import CoachAdviseRequest, coach_advise

    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "1")
    _clear_memory()
    rebuild, release, reached = _blocked_rebuild(monkeypatch, hands)
    with refresh._LOCK:
        logged = refresh._PENDING.get(OPPONENT)
    # The rebuild's seat is the next hand's seat: a first decision there waits on its solve.
    following = next(_first_decision(hand) for hand in hands[25:] if hand["hero_position"] != hands[24]["hero_position"]
                     and (hand["hero_position"] == "button" or hand["actions"][0]["action"] == "raise"))
    assert logged is None
    answers = []
    try:
        request = threading.Thread(target=lambda: answers.append(coach_advise(CoachAdviseRequest(**following))))
        request.start()
        deadline = time.monotonic() + 60
        while not any(getattr(future, "waited", False) for future in list(bot._PREFLOP_PENDING.values())):
            assert time.monotonic() < deadline and request.is_alive()
            time.sleep(0.01)
        release.set()
        request.join(120)
        rebuild.join(60)
    finally:
        release.set()
    assert answers and len(calls) == 1 and max(reached) == 249  # the waited-for solve ran to the end, once
    assert fingerprint(answers[0]) == fingerprint(_cold_answer(tmp_path, monkeypatch, following))


def test_request_after_a_stopped_rebuild_is_exact(coach_env, tmp_path, monkeypatch):
    from main import CoachAdviseRequest, coach_advise

    hands, calls = coach_env
    monkeypatch.setenv("POKER_COACH_REFRESH_AFTER_LOG", "1")
    _clear_memory()
    following = next(_first_decision(hand) for hand in hands[25:] if hand["hero_position"] != hands[24]["hero_position"]
                     and (hand["hero_position"] == "button" or hand["actions"][0]["action"] == "raise"))
    rebuild, release, reached = _blocked_rebuild(monkeypatch, hands)
    try:
        with refresh.foreground():
            release.set()
            rebuild.join(60)
    finally:
        release.set()
    assert len(calls) == 1 and max(reached) == 5
    after = coach_advise(CoachAdviseRequest(**following))
    assert len(calls) == 2  # the request solved its policy itself, in full
    assert fingerprint(after) == fingerprint(_cold_answer(tmp_path, monkeypatch, following))
