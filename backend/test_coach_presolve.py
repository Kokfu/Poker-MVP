"""Server presolve of the opponent's likely replies (POKER_COACH_PRESOLVE_WORKERS)."""

import time

from fastapi.testclient import TestClient
import pytest

from coach import presolve
from coach.presolve import chip_amounts, configured_workers, reply_requests
from coach.reference_spots import fingerprint

FLOP = ["Ah", "7c", "2d"]
HERO_BET = {
    "hero_cards": ["Kd", "Qs"], "board": FLOP, "hero_position": "button", "small_blind": 50, "big_blind": 100,
    "hero_stack": 10_000, "villain_stack": 10_000, "villain_cards": None, "opponent": None, "exploit": True,
    "actions": [
        {"actor": "hero", "action": "raise", "amount": 250},
        {"actor": "villain", "action": "call", "amount": None},
        {"actor": "villain", "action": "check", "amount": None},
        {"actor": "hero", "action": "bet", "amount": 300},
    ],
}


@pytest.fixture
def coach_env(tmp_path, monkeypatch):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "coach.sqlite"))
    for name, value in {"POKER_COACH_WARMUP": "0", "POKER_COACH_RIVER_SHADOW": "0",
                        "POKER_COACH_PERSISTENT_RANGES": "0", "POKER_COACH_SOLVE_CACHE": "1",
                        "POKER_COACH_SOLVE_DISK_CACHE": "1", "OPENBLAS_NUM_THREADS": "1"}.items():
        monkeypatch.setenv(name, value)
    return tmp_path


def _clear_memory():
    from coach.advisor import _SOLVES
    from coach.service import _PROFILES
    from solver import bot

    _SOLVES.clear()
    _PROFILES.clear()
    bot._EQUITY_CACHE.clear()
    bot._PREFLOP_CACHE.clear()


def _idle(client, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get("/api/coach/presolve").json()
        if status["ready"] and not status["queued"] and not status["running"]:
            return status
        time.sleep(0.05)
    raise AssertionError("presolve did not finish")


def test_chip_amounts_follow_the_page():
    # Facing nothing: pot fractions of the pot, then the effective all-in.
    state = {"pot": 600, "to_call": 0, "minimum_target": 100, "maximum_target": 9_700,
             "villain_stack": 9_700, "hero_stack": 9_700}
    assert chip_amounts(state) == [200, 300, 450, 600, 9_700]
    # Facing a 300 bet into 600: highest + fraction * (pot + 2 * to_call), rounded like Math.round.
    state = {"pot": 900, "to_call": 300, "minimum_target": 600, "maximum_target": 9_700,
             "villain_stack": 9_700, "hero_stack": 9_400}
    assert chip_amounts(state) == [800, 1_050, 1_425, 1_800, 9_700]


def test_workers_setting(monkeypatch):
    monkeypatch.delenv("POKER_COACH_PRESOLVE_WORKERS", raising=False)
    assert configured_workers() == 0
    monkeypatch.setenv("POKER_COACH_PRESOLVE_WORKERS", "5")
    monkeypatch.setattr(presolve, "free_memory_bytes", lambda: 16 * 1024 ** 3)
    assert configured_workers() == 2
    monkeypatch.setattr(presolve, "free_memory_bytes", lambda: 2 * 1024 ** 3)
    assert configured_workers() == 1
    monkeypatch.setenv("POKER_COACH_PRESOLVE_WORKERS", "x")
    assert configured_workers() == 0


def test_replies_keep_the_street(coach_env):
    from coach.service import _replay, spot_from_dict

    status, payload, _ = _replay(spot_from_dict(HERO_BET))
    assert status == "villain_to_act"
    replies = reply_requests(HERO_BET, payload["state"])
    last = [request["actions"][-1] for request in replies]
    raises = [step["amount"] for step in last if step["action"] == "raise"]
    assert raises == [chip_amounts(payload["state"])[index] for index in presolve.CHIP_ORDER]
    assert {"actor": "villain", "action": "all_in", "amount": None} in last
    assert all(step["action"] != "call" for step in last)  # a call ends the street


def test_hit_matches_cold_and_miss_changes_nothing(coach_env, monkeypatch):
    monkeypatch.setenv("POKER_COACH_PRESOLVE_WORKERS", "1")
    from main import app

    with TestClient(app) as client:
        assert client.post("/api/coach/advise", json=HERO_BET).json()["status"] == "villain_to_act"
        status = _idle(client)
        assert status["completed"] >= 1 and status["stored"] >= 1
        state = client.post("/api/coach/advise", json=HERO_BET).json()["state"]
        chip = {**HERO_BET, "actions": [*HERO_BET["actions"], {"actor": "villain", "action": "raise",
                                                               "amount": chip_amounts(state)[0]}]}
        typed = {**HERO_BET, "actions": [*HERO_BET["actions"], {"actor": "villain", "action": "raise",
                                                                "amount": chip_amounts(state)[0] + 37}]}
        _idle(client)
        hits = client.get("/api/coach/presolve").json()["hits"]
        presolved = fingerprint(client.post("/api/coach/advise", json=chip).json())
        assert client.get("/api/coach/presolve").json()["hits"] > hits
        hits = client.get("/api/coach/presolve").json()["hits"]
        missed = fingerprint(client.post("/api/coach/advise", json=typed).json())
        assert client.get("/api/coach/presolve").json()["hits"] == hits
    monkeypatch.setenv("POKER_COACH_PRESOLVE_WORKERS", "0")
    _clear_memory()
    (coach_env / "coach.exact-solves.sqlite").unlink(missing_ok=True)
    with TestClient(app) as client:
        assert fingerprint(client.post("/api/coach/advise", json=chip).json()) == presolved
        assert fingerprint(client.post("/api/coach/advise", json=typed).json()) == missed


def test_delete_all_clears_presolved_answers(coach_env, monkeypatch):
    monkeypatch.setenv("POKER_COACH_PRESOLVE_WORKERS", "1")
    from main import app

    cache = coach_env / "coach.exact-solves.sqlite"
    with TestClient(app) as client:
        client.post("/api/coach/advise", json=HERO_BET)
        assert _idle(client)["stored"] >= 1
        from coach.solve_disk import flush

        flush()
        assert cache.exists()
        assert client.delete("/api/coach/hands", params={"confirm": "delete-all"}).status_code == 200
        assert client.get("/api/coach/presolve").json()["stored"] == 0
        assert not cache.exists()
