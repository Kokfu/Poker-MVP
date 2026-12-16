from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient
import pytest

from main import app
import multiway_practice as practice
from multiway_engine.history import HandHistory
from simulation.actions import Action

BASE = "/api/practice/multiway/table"


class SimulatedClock:
    def __init__(self):
        self.now = 100.0
        self.scheduled = []

    def timer(self, delay, callback, args):
        class Event:
            cancelled = False

            def start(event):
                self.scheduled.append((self.now + delay, event, callback, args))

            def cancel(event):
                event.cancelled = True

        return Event()

    def advance(self, seconds):
        until = self.now + seconds
        while self.scheduled and min(item[0] for item in self.scheduled) <= until:
            self.scheduled.sort(key=lambda item: item[0])
            self.now, event, callback, args = self.scheduled.pop(0)
            if not event.cancelled:
                callback(*args)
        self.now = until


@pytest.fixture
def setup(monkeypatch, tmp_path):
    clock = SimulatedClock()
    coach = tmp_path / "coach.sqlite"
    database = tmp_path / "practice.sqlite"
    monkeypatch.setenv("COACH_DB_PATH", str(coach))
    monkeypatch.setenv("MULTIWAY_HISTORY_DB_PATH", str(database))
    monkeypatch.setattr(practice, "_TABLES", {})
    monkeypatch.setattr(practice, "_CREATES", {})
    monkeypatch.setattr(practice, "monotonic", lambda: clock.now)
    monkeypatch.setattr(practice, "Timer", clock.timer)

    def bot(_, obs, rng):
        return Action("check" if "check" in obs.legal.actions else "call")

    monkeypatch.setattr(practice, "choose", bot)
    return TestClient(app), clock, database, coach


def start(client, **settings):
    response = client.post(BASE, json=settings)
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    return {"Authorization": "Bearer " + body["key"]}, body["table"]


def action(client, headers, table, kind):
    result = client.post(f"{BASE}/action", headers=headers, json={"revision": table["revision"], "action": kind})
    assert result.status_code == 200, result.text
    return result.json()


@pytest.mark.parametrize("seats", [3, 4, 5, 6])
def test_complete_hands_showdown_history_and_button_rotation(setup, seats):
    client, _, database, coach = setup
    headers, table = start(client, seats=seats)
    assert len(table["bots"]) == seats - 1
    assert len(table["state"]["seats"]) == seats
    hero = table["your_cards"]
    while table["result"] is None:
        assert table["your_cards"] == hero
        assert table["revealed"] == []
        assert table["state"]["actor"] == 0
        assert set(table["state"]["board"]).isdisjoint(hero)
        kind = "check" if "check" in table["legal"]["actions"] else "call"
        table = action(client, headers, table, kind)
    assert table["state"]["end"] == "showdown"
    assert {seat for seat, _ in table["revealed"]} == set(range(seats))
    assert table["revealed"][0][1] == hero
    assert sum(table["result"]["net"]) == 0
    assert table["pot"] == 0
    with closing(sqlite3.connect(database)) as connection:
        histories = connection.execute("SELECT history FROM multiway_hand_history").fetchall()
    assert len(histories) == 1
    restored = HandHistory.from_json(histories[0][0])
    assert restored.frame(len(restored.events) - 1).state.board == tuple(table["state"]["board"])
    assert not coach.exists()

    revised = client.post(f"{BASE}/next", headers=headers, json={"revision": table["revision"]})
    assert revised.status_code == 200
    next_table = revised.json()
    assert next_table["hand"] == 2
    assert next_table["state"]["button"] == 1
    assert next_table["revealed"] == []
    stale = client.post(f"{BASE}/action", headers=headers, json={"revision": table["revision"], "action": "fold"})
    assert stale.status_code == 409
    assert client.delete(BASE, headers=headers).status_code == 204
    assert client.get(BASE, headers=headers).status_code == 404


def test_two_tables_keep_independent_deadlines_and_reject_expired_revision(setup):
    client, clock, database, _ = setup
    first_key, first = start(client, seats=6, turn_seconds=3)
    clock.advance(1)
    second_key, second = start(client, seats=6, turn_seconds=8)
    clock.advance(2)
    first_result = client.get(BASE, headers=first_key).json()
    second_live = client.get(BASE, headers=second_key).json()
    assert first_result["result"] is not None
    assert first_result["last_action_timed_out"]
    assert all(seat != 0 for seat, _ in first_result["revealed"])
    assert second_live["revision"] == second["revision"]
    assert second_live["remaining_ms"] == 6000
    old = client.post(f"{BASE}/action", headers=first_key, json={"revision": first["revision"], "action": "call"})
    assert old.status_code == 409
    clock.advance(6)
    assert client.get(BASE, headers=second_key).json()["last_action_timed_out"]
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM multiway_hand_history").fetchone() == (2,)


def test_timeout_checks_a_free_turn_through_the_action_path(setup):
    client, clock, _, _ = setup
    headers, table = start(client, seats=3, turn_seconds=1)
    flop = action(client, headers, table, "call")
    assert flop["state"]["street"] == "flop" and "check" in flop["legal"]["actions"]
    clock.advance(1)
    updated = client.get(BASE, headers=headers).json()
    assert updated["state"]["street"] == "turn"
    assert updated["revision"] == flop["revision"] + 1
    assert updated["last_action_timed_out"]
    table = practice._TABLES[headers["Authorization"].split()[1]]
    human_actions = [event.action.type for event in table.hand.transitions if event.kind == "action" and event.seat == 0]
    assert human_actions == ["call", "check"]


def test_bad_request_and_keys_do_not_change_the_active_hand(setup):
    client, _, _, _ = setup
    assert client.get(BASE).status_code == 401
    assert client.get(BASE, headers={"Authorization": "Bearer invalid"}).status_code == 404
    assert client.post(BASE, json={"seats": 6, "bots": ["tight", "equity"]}).status_code == 422
    assert client.post(BASE, json={"seats": True}).status_code == 422
    assert client.post(BASE, content=b"x" * 2049).status_code == 413
    headers, initial = start(client, seats=3)
    invalid = client.post(f"{BASE}/action", headers=headers, json={"revision": initial["revision"], "action": "raise", "amount": 1})
    assert invalid.status_code == 422
    assert client.get(BASE, headers=headers).json() == initial
    for _ in range(58):
        assert client.get(BASE, headers=headers).status_code == 200
    assert client.get(BASE, headers=headers).status_code == 200
    limited = client.get(BASE, headers=headers)
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"


def test_storage_path_cannot_be_the_coach_database(setup, monkeypatch):
    _, _, _, coach = setup
    monkeypatch.setenv("MULTIWAY_HISTORY_DB_PATH", str(coach))
    with pytest.raises(ValueError, match="separate"):
        practice._history_path()
    assert not coach.exists()
