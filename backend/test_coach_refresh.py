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


def test_refresh_is_off_by_default(coach_env, monkeypatch):
    hands, calls = coach_env
    monkeypatch.delenv("POKER_COACH_REFRESH_AFTER_LOG", raising=False)
    from main import app

    _clear_memory()
    with TestClient(app) as client:
        assert client.post("/api/coach/hands", json={**hands[24], "opponent": OPPONENT}).status_code == 200
        refresh.wait()
    assert calls == []
