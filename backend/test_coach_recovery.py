"""Recovery and access tests use disposable databases, sockets simulated at ASGI boundary."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

from coach import backups, portable
from coach.service import Spot, SpotAction, spot_to_dict
from coach.store import HandStore
from main import app

SPOT = spot_to_dict(Spot(["As", "Kd"], actions=[SpotAction("hero", "fold")]))
HAND = {**SPOT, "opponent": "A/B", "save_id": "a" * 32}
API = "/api/coach/"


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "data.sqlite"))
    monkeypatch.setenv("COACH_BACKUP_DIR", str(tmp_path / "copies"))
    return TestClient(app)


def guest_client(peer="192.0.2.23"):
    async def remote(scope, receive, send):
        scope["client"] = (peer, 12345)
        await app(scope, receive, send)
    return TestClient(remote, base_url="http://127.0.0.1:5188")


def test_peer_origin_proxy_and_aliases(local):
    owner = guest_client("127.0.0.1")
    local_origin = {"origin": "http://127.0.0.1:5188"}
    assert owner.post(API + "hands", json=HAND, headers=local_origin).is_success
    for bad in ({"host": "untrusted.invalid"}, {"origin": "null"}, {"origin": "http://untrusted.invalid"},
                {"X-Coach-Guest": "1"}, {"forwarded": "for=127.0.0.1"}):
        assert owner.get(API + "storage", headers=bad).status_code == 403
    guest = guest_client()
    for path in ("storage", "opponents", "opponents/A", "opponents/A/hands", "opponent?name=A",
                 "opponent/hands?name=A", "review", "export", "import", "hands", "hands/1",
                 "hands?confirm=delete-all", "backups", "backups/name/restore", "presolve"):
        for method in ("GET", "POST", "DELETE"):
            response = guest.request(method, API + path, headers={"X-Forwarded-For": "127.0.0.1"})
            assert response.status_code == 403
    assert guest.get("/api/drills/leaks").status_code == 403
    assert guest.get(API + "access").json() == {"level": "guest"}
    assert guest.post(API + "advise", json=HAND).status_code == 403
    assert guest.post(API + "advise", json=SPOT).is_success
    assert owner.get(API + "export").headers["cache-control"] == "no-store"
    assert HandStore().opponents() == [("A/B", 1)]


def test_guest_practice_is_ephemeral(local):
    guest = guest_client()
    path = "/api/practice/table"
    for client in (guest, local):
        seat = client.post(path, json={"opponent": "Private"}).json()
        headers = {"Authorization": "Bearer " + seat["key"]}
        try:
            if client is local:
                assert guest.get(path, headers=headers).status_code == 404
                continue
            result = client.post(path + "/action", headers=headers,
                                 json={"revision": seat["table"]["revision"], "action": "fold"})
            assert result.json()["status"] == "complete"
            assert "shown_bot_cards" not in result.json()
            assert client.get(path + "/session", headers=headers).is_success
        finally:
            client.delete(path, headers=headers)
    assert HandStore().opponents() == []


def test_target_restart_erasure_and_retry(local, tmp_path, monkeypatch):
    target = local.get(API + "access").json()["target"]
    header = {"X-Coach-Target": target}
    assert local.post(API + "hands", json=HAND, headers=header).is_success
    with monkeypatch.context() as env:
        env.setenv("COACH_DB_PATH", str(tmp_path / "other.sqlite"))
        assert local.post(API + "hands", json=HAND, headers=header).status_code == 422
        assert HandStore().opponents() == []
    assert TestClient(app).post(API + "hands", json=HAND, headers=header).is_success
    assert HandStore().opponents() == [("A/B", 1)]
    assert local.get(API + "opponent/hands", params={"name": "A/B"}).json()[0]["save_id"] == HAND["save_id"]
    assert local.delete(API + "hands/1").is_success
    assert local.post(API + "hands", json=HAND, headers=header).status_code == 422
    assert local.delete(API + "hands?confirm=delete-all").is_success
    assert local.post(API + "hands", json=HAND, headers=header).status_code == 422


def test_legacy_roundtrip_profiles_repeat_and_rollback(local, tmp_path, monkeypatch):
    with sqlite3.connect(tmp_path / "data.sqlite") as db:
        db.execute("CREATE TABLE hands(id INTEGER PRIMARY KEY AUTOINCREMENT, opponent TEXT NOT NULL,"
                   "created_at TEXT NOT NULL, spot TEXT NOT NULL)")
        db.execute("INSERT INTO hands(opponent,created_at,spot) VALUES('Old','2020-01-01T00:00:00+00:00',?)",
                   (json.dumps(SPOT),))
    local.post(API + "hands", json=HAND).raise_for_status()
    HandStore().add("A/B", SPOT, practice_source="session:1")
    data = local.get(API + "export").json()
    assert data["profiles"]["A/B"]["hands_observed"] == 2
    assert local.post(API + "import", json=data).json()["skip"] == 3
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "imported.sqlite"))
    preview = local.post(API + "import", json=data).json()
    assert preview["add"] == 3 and HandStore().opponents() == []
    params = {"confirm": preview["preview"]}
    with monkeypatch.context() as patch:
        def fail(*args):
            raise sqlite3.OperationalError()
        patch.setattr(portable, "rebuild", fail)
        assert local.post(API + "import", json=data, params=params).status_code == 503
        assert HandStore().opponents() == []
    local.post(API + "import", json=data, params=params).raise_for_status()
    assert local.post(API + "import", json=data, params=params).status_code == 422
    assert local.post(API + "import", json=data).json()["skip"] == 3
    assert local.get(API + "export").json() == data
    local.post(API + "hands", json=HAND).raise_for_status()
    assert HandStore().opponents() == [("A/B", 2), ("Old", 1)]
    assert local.get(API + "opponent", params={"name": "A/B"}).json()["profile"]["hands_observed"] == 2
    with HandStore()._connect() as db:
        assert db.execute("SELECT source FROM practice_hands").fetchone()[0] == "session:1"


def test_invalid_or_excessive_input_and_stale_preview(local, monkeypatch):
    local.post(API + "hands", json=HAND).raise_for_status()
    doc = local.get(API + "export").json()
    for change in ({"hero_cards": ["As", "As"]}, {"villain_cards": ["Ac", "Ad"]},
                   {"hero_stack": True}, {"actions": []}, {"board": ["Ac", "Ad", "Ah"]},
                   {"unknown": 1}, {"actions": [{"action": "check", "actor": "hero"}]}):
        bad = deepcopy(doc)
        bad["hands"][0]["spot"].update(change)
        assert local.post(API + "import", json=bad).status_code == 422
    for change in ({"version": True}, {"hands": doc["hands"] * 2}, {"profiles": {}},
                   {"hands": [None]}, {"version": 2}, {"format": "other"}):
        assert local.post(API + "import", json={**doc, **change}).status_code == 422
    for raw in (b"{", b'{"format":1,"format":2}', b'[]', b'\xff'):
        assert local.post(API + "import", content=raw).status_code == 422
    preview = local.post(API + "import", json=doc).json()["preview"]
    HandStore().add("Other", SPOT)
    assert local.post(API + "import", params={"confirm": preview}, json=doc).status_code == 422
    monkeypatch.setattr(portable, "MAX_BYTES", 128)
    assert local.post(API + "import", json=doc).status_code == 413
    assert HandStore().opponents() == [("A/B", 1), ("Other", 1)]


def test_concurrency_retention_corruption_and_verified_merge(local, monkeypatch):
    store = HandStore()
    store.add("First", SPOT)
    assert len(backups.files(store.path)) == 1
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(store.add, str(i), SPOT) if i % 2 else
                pool.submit(backups.snapshot, store, force=True) for i in range(14)]
        for job in jobs:
            job.result()
    local.post(API + "backups").raise_for_status()
    copies = backups.files(store.path)
    assert len(copies) == backups.KEEP
    with monkeypatch.context() as patch:
        patch.setattr(backups, "verify", lambda *args: portable.check(False))
        assert local.post(API + "backups").status_code == 422
        assert backups.files(store.path) == copies
    copies[1].write_bytes(b"broken")
    restore = lambda path: API + f"backups/{path.name}/restore"
    assert local.post(restore(copies[1])).status_code == 422
    assert local.post(API + "backups/not-a-file/restore").status_code == 422
    # Simulate missing rows, bypassing the explicit erase which removes backups.
    with store._connect() as db:
        db.execute("DELETE FROM hands WHERE opponent='First'")
    store.add("Newer", SPOT)
    url = restore(copies[0])
    preview = local.post(url).json()
    assert preview["add"] == 1 and store.hands("First") == []
    local.post(url, params={"confirm": preview["preview"]}).raise_for_status()
    assert store.hands("First") == store.hands("Newer") == [SPOT]
    assert local.post(url).json()["add"] == 0
    assert local.delete(API + "backups").status_code == 422
    assert local.delete(API + "backups?confirm=delete-backups").is_success
    assert not backups.files(store.path) and store.hands("First")


@pytest.mark.parametrize("url", ["hands/1", "opponent?name=A%2FB", "hands?confirm=delete-all"])
def test_erasure_fails_closed_then_purges(local, url, monkeypatch):
    local.post(API + "hands", json=HAND).raise_for_status()
    with monkeypatch.context() as patch:
        def denied(path):
            raise PermissionError()
        patch.setattr(backups, "purge", denied)
        assert local.delete(API + url).status_code == 422
        assert HandStore().opponents() and backups.files(HandStore().path)
    assert local.delete(API + url).is_success
    assert not HandStore().opponents() and not backups.files(HandStore().path)


def test_failed_backup_and_late_cache_write(local, tmp_path, monkeypatch):
    store = HandStore()
    with monkeypatch.context() as patch:
        patch.setattr(backups, "verify", lambda *args: portable.check(False))
        local.post(API + "hands", json=HAND).raise_for_status()
        assert local.get(API + "backups").json()["error"]
        assert not backups.files(store.path)
    assert local.post(API + "backups").json()["error"] is None
    old = store.hands("A/B")
    store.delete_all()
    store.save_sized_reads("A/B", {"small": (1, 1, 0, 0)}, expected_history=old)
    assert store.sized_reads("A/B") == {}
    monkeypatch.delenv("COACH_BACKUP_DIR")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    assert backups.folder(store.path).is_relative_to(tmp_path / "private")


def test_backup_interval_and_duplicate_legacy_rows(local, monkeypatch):
    store = HandStore()
    store.add("Player", SPOT)
    store.add("Player", SPOT)
    assert len(backups.files(store.path)) == 1
    later = backups.time_ns() + backups.INTERVAL * 10**9
    monkeypatch.setattr(backups, "time_ns", lambda: later)
    store.add("Player", SPOT)
    assert len(backups.files(store.path)) == 2
    data = local.get(API + "export").json()
    assert len({row["uid"] for row in data["hands"]}) == 3
    assert local.post(API + "import", json=data).json()["skip"] == 3
    monkeypatch.setattr(portable, "MAX_HANDS", 2)
    assert local.post(API + "import", json=data).status_code == 422


def test_stale_backup_preview_and_conflicting_ids(local):
    store = HandStore()
    store.add("Player", SPOT, save_id="d" * 32)
    data = local.get(API + "export").json()
    data["hands"][0]["created_at"] = "2000-01-01T00:00:00Z"
    assert local.post(API + "import", json=data).status_code == 422
    path = API + "backups/" + backups.files(store.path)[0].name + "/restore"
    token = local.post(path).json()["preview"]
    store.add("Newer", SPOT)
    assert local.post(path, params={"confirm": token}).status_code == 422
    assert store.hands("Newer") == [SPOT]


def test_legacy_fold_recovery_preserves_source_and_checks_new_inputs(local, monkeypatch, tmp_path):
    # 13d allowed unused board cards and shown cards even if the hand ended by fold.
    store = HandStore()
    flop = ["2c", "7d", "9h"]
    old = {**SPOT, "board": flop + ["Js", "3c"], "villain_cards": ["Qh", "Qd"],
           "actions": [{"actor": actor, "action": action, "amount": amount} for actor, action, amount in [
               ("hero", "call", None), ("villain", "check", None),
               ("villain", "bet", 100), ("hero", "fold", None)]]}
    store.add("Old", old, save_id="e" * 32)
    assert store.hands("Old") == [old]
    copies = backups.files(store.path)
    assert len(copies) == 1
    exported = local.get(API + "export").raise_for_status().json()
    assert exported["hands"][0]["spot"] == {**old, "board": flop, "villain_cards": None}
    assert local.post(API + "import", json=exported).json()["skip"] == 1
    assert store.hands("Old") == [old]
    assert local.post(API + "hands", json={**old, "opponent": "New"}).status_code == 422
    bad = deepcopy(exported)
    bad["hands"][0]["spot"] = old
    assert local.post(API + "import", json=bad).status_code == 422
    with store._connect() as db:
        db.execute("DELETE FROM hands")
    url = API + "backups/" + copies[0].name + "/restore"
    preview = local.post(url).raise_for_status().json()
    assert preview["add"] == 1
    local.post(url, params={"confirm": preview["preview"]}).raise_for_status()
    assert local.get(API + "export").json() == exported
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "new.sqlite"))
    digest = local.post(API + "import", json=exported).json()["preview"]
    local.post(API + "import", params={"confirm": digest}, json=exported).raise_for_status()
    assert local.get(API + "export").json() == exported


@pytest.mark.parametrize("url", ["hands/1", "opponent?name=A%2FB"])
def test_partial_erase_replaces_backups_with_only_survivors(local, url):
    store = HandStore()
    store.add("A/B", SPOT, save_id="a" * 32)
    store.add("Remaining", SPOT, save_id="b" * 32)
    backups.snapshot(store, force=True)
    old = backups.files(store.path)
    assert len(old) == 2
    local.delete(API + url).raise_for_status()
    assert not any(p.exists() for p in old)
    current = backups.files(store.path)
    assert len(current) == 1
    with store._connect() as db:
        db.execute("DELETE FROM hands")
    restore = API + "backups/" + current[0].name + "/restore"
    preview = local.post(restore).raise_for_status().json()
    assert preview["add"] == 1
    local.post(restore, params={"confirm": preview["preview"]}).raise_for_status()
    assert store.opponents() == [("Remaining", 1)]
    assert local.post(API + "hands", json=HAND).status_code == 422
    local.delete(API + "hands?confirm=delete-all").raise_for_status()
    assert not backups.files(store.path)


def test_replacement_failure_reports_error_without_undoing_erasure(local, monkeypatch):
    store = HandStore()
    first = store.add("Remove", SPOT)
    store.add("Keep", SPOT)
    with monkeypatch.context() as patch:
        patch.setattr(backups, "verify", lambda *args: portable.check(False))
        assert store.delete_hand(first)
    assert store.opponents() == [("Keep", 1)]
    assert not backups.files(store.path) and backups.listing(store)["error"]
    backups.snapshot(store, force=True)
    assert len(backups.files(store.path)) == 1 and not backups.listing(store)["error"]
