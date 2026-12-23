"""Pairing and the three access levels. Disposable databases, sockets simulated at the ASGI boundary."""
from contextlib import closing
import json
import re
import sqlite3

from fastapi.testclient import TestClient
import pytest

from coach import access, backups, pairing
from coach.access import GUEST, HOST, LEVELS, PAIRED
from coach.service import Spot, SpotAction, spot_to_dict
from coach.store import HandStore
from main import app
import multiway_practice
import practice_table

SPOT = spot_to_dict(Spot(["As", "Kd"], actions=[SpotAction("hero", "fold")]))
HAND = {**SPOT, "opponent": "Synthetic", "save_id": "a" * 32}
API = "/api/coach/"
LAN = "http://192.0.2.10:5173"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "data.sqlite"))
    monkeypatch.setenv("COACH_BACKUP_DIR", str(tmp_path / "copies"))
    monkeypatch.setattr(pairing, "_code", None)
    monkeypatch.setattr(practice_table, "_CREATES", {})
    monkeypatch.setattr(multiway_practice, "_CREATES", {})


@pytest.fixture
def host():
    return TestClient(app)


def remote(token=None, *, origin=LAN, peer="192.0.2.23", base=LAN):
    async def socket(scope, receive, send):
        scope["client"] = (peer, 12345)
        await app(scope, receive, send)
    headers = {**({"Origin": origin} if origin else {}), **({"X-Coach-Device": token} if token else {})}
    return TestClient(socket, base_url=base, headers=headers)


def pair(host, name="Phone"):
    code = host.post(API + "devices/code").raise_for_status().json()["code"]
    return remote().post(API + "pair", json={"code": code, "name": name}).raise_for_status().json()["token"]


def device_file():
    return pairing.devices_path(HandStore().path)


# ---------------------------------------------------------------- levels

def registered():
    return {(method, route.path) for route in app.routes for method in getattr(route, "methods", None) or ()}


def test_every_coach_drills_and_practice_route_has_a_level():
    guarded = {(method, path) for method, path in registered() if path.startswith(access.PREFIXES)}
    assert guarded - set(LEVELS) == set(), "give each new route a level in coach/access.py"
    assert set(LEVELS) - guarded == set(), "remove levels for routes that no longer exist"
    # Everything else under /api is a calculator or simulator that touches no saved hands.
    assert {path for _, path in registered() if path.startswith("/api/")} - {path for _, path in guarded} == {
        "/api/health", "/api/analyze", "/api/simulations/run", "/api/matches/simulate",
        "/api/histories/hand", "/api/histories/match", "/api/openapi.json"}


def test_saved_data_routes_are_not_open_to_guests():
    """The whole table, written out, so loosening a level needs a deliberate edit here too."""
    def paths(level):
        return {f"{method} {path.removeprefix('/api/')}" for (method, path), value in LEVELS.items() if value == level}
    assert paths(HOST) == {
        "GET coach/storage", "GET coach/presolve", "GET coach/export", "POST coach/import",
        "GET coach/backups", "POST coach/backups", "DELETE coach/backups", "POST coach/backups/{name}/restore",
        "DELETE coach/hands", "DELETE coach/hands/{hand_id}", "DELETE coach/opponent", "DELETE coach/opponents/{name}",
        "GET coach/devices", "DELETE coach/devices", "DELETE coach/devices/{device_id}",
        "POST coach/devices/code", "DELETE coach/devices/code"}
    assert paths(PAIRED) == {
        "POST coach/hands", "GET coach/opponents", "GET coach/opponent", "GET coach/opponents/{name}",
        "GET coach/opponent/hands", "GET coach/opponents/{name}/hands", "GET coach/review", "GET drills/stats",
        "POST drills/start", "GET drills/turns/{spot_id}", "POST drills/{spot_id}/answer", "GET drills/attempts",
        "GET drills/leaks"}


@pytest.mark.parametrize("method,path", sorted(LEVELS))
def test_each_route_enforces_its_level(host, method, path):
    token = pair(host)
    url = re.sub(r"\{[^}]+\}", "1", path)
    level = LEVELS[method, path]
    for client, has in ((remote(), GUEST), (remote("x" * 43), GUEST), (remote(token), PAIRED)):
        # An invalid body or missing key gives 4xx from the handler, but only the boundary answers 403 here.
        response = client.request(method, url)
        assert (response.status_code == 403) == (has < level), (has, response.text)
        assert response.headers["cache-control"] == "no-store"
    assert host.request(method, url).status_code != 403


@pytest.mark.parametrize("path", ["/api/coach/future", "/api/drills", "/api/practice/history", "/api/coach/storage/",
                                  "/api/coach/advise/", "/api/coach/opponents/A/extra"])
def test_unlisted_paths_and_methods_are_host_only(host, path):
    token = pair(host)
    assert access.required("GET", path) == HOST
    for client in (remote(), remote(token)):
        assert client.get(path, follow_redirects=False).status_code == 403
    assert remote(token).put(API + "opponents").status_code == 403


# ---------------------------------------------------------------- pairing

def test_paired_phone_saves_reads_and_reviews_but_cannot_manage_data(host):
    phone = remote(pair(host, "  My\tphone \x00 "))
    who = phone.get(API + "access").json()
    assert who["level"] == "paired" and who["device"] == "My phone"
    assert who["target"] == host.get(API + "access").json()["target"]
    for _ in range(2):  # a retry with the same ID after a lost response
        phone.post(API + "hands", json=HAND, headers={"X-Coach-Target": who["target"]}).raise_for_status()
    assert phone.get(API + "opponents").json() == [{"name": "Synthetic", "hands": 1}]
    assert len(phone.get(API + "opponent/hands?name=Synthetic").json()) == 1
    assert phone.get(API + "opponent?name=Synthetic").json()["profile"]["hands_observed"] == 1
    assert phone.post(API + "advise", json={**SPOT, "opponent": "Synthetic"}).is_success
    assert phone.get(API + "review").is_success
    assert phone.get("/api/drills/leaks").is_success
    for method, path in (("DELETE", "hands/1"), ("DELETE", "opponent?name=Synthetic"), ("GET", "export"),
                         ("DELETE", "hands?confirm=delete-all"), ("GET", "devices"), ("POST", "devices/code"),
                         ("DELETE", "devices?confirm=remove-all"), ("DELETE", "backups?confirm=delete-backups")):
        assert phone.request(method, API + path).status_code == 403
    assert HandStore().opponents() == [("Synthetic", 1)]


def test_removal_takes_effect_on_the_next_request(host):
    first, second = pair(host, "One"), pair(host, "Two")
    listed = host.get(API + "devices").json()["devices"]
    assert {row["name"] for row in listed} == {"One", "Two"}
    assert all(set(row) == {"id", "name", "paired_at", "last_used"} for row in listed)
    one = next(row["id"] for row in listed if row["name"] == "One")
    phone = remote(first)
    assert phone.get(API + "opponents").is_success
    left = host.delete(API + "devices/" + one).json()["devices"]
    assert [row["name"] for row in left] == ["Two"]
    assert phone.get(API + "opponents").status_code == 403
    assert phone.post(API + "hands", json=HAND).status_code == 403
    assert phone.post(API + "advise", json={**SPOT, "opponent": "Synthetic"}).status_code == 403
    assert phone.get(API + "access").json() == {"level": "guest"}
    assert host.delete(API + "devices/" + one).status_code == 404
    assert remote(second).get(API + "opponents").is_success
    assert host.delete(API + "devices").status_code == 422
    assert host.delete(API + "devices?confirm=remove-all").json()["devices"] == []
    assert remote(second).get(API + "opponents").status_code == 403


def test_code_works_once_expires_and_stops_after_wrong_tries(host, monkeypatch):
    phone = remote()
    send = lambda code: phone.post(API + "pair", json={"code": code})
    assert send("000000").status_code == 403  # none active
    code = host.post(API + "devices/code").json()["code"]
    assert re.fullmatch(r"\d{6}", code)
    wrong = f"{(int(code) + 1) % 10 ** 6:06}"
    assert send(f"{code[:3]} {code[3:]}").status_code == 201
    assert send(code).status_code == 403

    code = host.post(API + "devices/code").json()["code"]
    wrong = f"{(int(code) + 1) % 10 ** 6:06}"
    replies = [send(wrong).json()["detail"] for _ in range(pairing.MAX_TRIES)]
    assert "4 tries left" in replies[0] and "Too many" in replies[-1]
    assert send(code).status_code == 403
    assert not host.get(API + "devices").json()["code_active"]

    now = [100.0]
    monkeypatch.setattr(pairing, "monotonic", lambda: now[0])
    code = host.post(API + "devices/code").json()
    assert code["seconds"] == 300
    now[0] += 300
    assert send(code["code"]).status_code == 403
    first = host.post(API + "devices/code").json()["code"]
    host.delete(API + "devices/code").raise_for_status()
    assert send(first).status_code == 403
    first = host.post(API + "devices/code").json()["code"]
    host.delete(API + "devices?confirm=remove-all").raise_for_status()
    assert send(first).status_code == 403


def test_only_a_hash_is_stored_and_nothing_secret_is_logged(host, caplog):
    caplog.set_level(0)
    code = host.post(API + "devices/code").json()["code"]
    reply = remote().post(API + "pair", json={"code": code, "name": "Phone"})
    token = reply.json()["token"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    assert reply.headers["cache-control"] == "no-store" and token not in str(reply.url)
    remote(token).get(API + "opponents").raise_for_status()
    raw = device_file().read_bytes()
    assert token.encode() not in raw and code.encode() not in raw
    with closing(sqlite3.connect(device_file())) as db:
        assert len(db.execute("SELECT token_hash FROM devices").fetchone()[0]) == 64
    assert token not in caplog.text and code not in caplog.text


def test_pairing_survives_a_restart(host, monkeypatch):
    token = pair(host)
    monkeypatch.setattr(pairing, "_code", None)  # all the in-memory pairing state there is
    assert remote(token).get(API + "opponents").is_success


def test_last_used_moves_at_most_once_a_minute(host):
    token = pair(host)
    with closing(sqlite3.connect(device_file())) as db, db:
        db.execute("UPDATE devices SET last_used='2020-01-01T00:00:00+00:00'")
    remote(token).get(API + "opponents").raise_for_status()
    used = host.get(API + "devices").json()["devices"][0]["last_used"]
    assert not used.startswith("2020")
    remote(token).get(API + "opponents").raise_for_status()
    assert host.get(API + "devices").json()["devices"][0]["last_used"] == used


def test_a_busy_device_list_is_not_reported_as_removal(host, monkeypatch):
    token = pair(host)

    def locked(_):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(pairing, "identify", locked)
    assert remote(token).get(API + "access").status_code == 503


# ---------------------------------------------------------------- other websites

def test_address_and_forwarded_headers_never_grant_access(host):
    pair(host)  # a paired device at the same address does not help another caller
    for extra in ({"X-Forwarded-For": "127.0.0.1"}, {"Forwarded": "for=127.0.0.1;host=localhost"},
                  {"X-Real-IP": "127.0.0.1"}, {"X-Forwarded-Host": "localhost"}, {"Host": "localhost:5173"},
                  {"X-Coach-Client": "host"}, {"X-Coach-Level": "host"}):
        assert remote().get(API + "opponents", headers=extra).status_code == 403


def test_other_websites_cannot_use_a_paired_token(host):
    token = pair(host)
    assert remote(token).get(API + "opponents").is_success
    assert remote(token, origin=None).get(API + "opponents").is_success  # browsers omit Origin on a same-site GET
    for origin in ("http://evil.invalid", "null", "http://192.0.2.10:8080", "https://192.0.2.10:5173", "http://192.0.2.11:5173"):
        assert remote(token, origin=origin).get(API + "opponents").status_code == 403
        assert remote(token, origin=origin).post(API + "hands", json=HAND).status_code == 403
    assert remote(token, origin=None).post(API + "hands", json=HAND).status_code == 403
    # DNS rebinding: the page and Host agree, but on a name instead of an address.
    for name in ("evil.invalid:5173", "192.0.2.10.evil.invalid", "1.2.3:5173", "localhost.evil.invalid"):
        rebound = remote(token, origin="http://" + name, base="http://" + name)
        assert rebound.get(API + "opponents").status_code == 403
        assert rebound.post(API + "hands", json=HAND).status_code == 403
    assert HandStore().opponents() == []


def test_other_websites_cannot_enter_a_code(host):
    code = host.post(API + "devices/code").json()["code"]
    for client in (remote(origin=None), remote(origin="http://evil.invalid"),
                   remote(origin="http://evil.invalid", base="http://evil.invalid")):
        assert client.post(API + "pair", json={"code": code}).status_code == 403
        assert client.post(API + "pair", json={"code": "999999"}).status_code == 403
    # Those did not use up the tries.
    assert remote().post(API + "pair", json={"code": code}).status_code == 201


def test_a_cross_site_preflight_does_not_allow_the_token_header():
    reply = remote(origin="http://evil.invalid").options(API + "opponents", headers={
        "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-coach-device"})
    assert "access-control-allow-origin" not in reply.headers


# ---------------------------------------------------------------- exports, backups, upgrade

def test_exports_and_backups_hold_no_pairing_data_and_restore_revives_nothing(host):
    token = pair(host, "Distinctive phone name")
    phone = remote(token)
    phone.post(API + "hands", json=HAND).raise_for_status()
    host.post(API + "backups").raise_for_status()
    copies = backups.files(HandStore().path)
    digest = pairing._digest(token)
    for blob in (host.get(API + "export").content, *(copy.read_bytes() for copy in copies)):
        for secret in (token, digest, "Distinctive phone name", "token_hash"):
            assert secret.encode() not in blob
    host.delete(API + "devices?confirm=remove-all").raise_for_status()
    with HandStore()._connect() as db:
        db.execute("DELETE FROM hands")
    url = API + f"backups/{copies[0].name}/restore"
    preview = host.post(url).json()
    host.post(url, params={"confirm": preview["preview"]}).raise_for_status()
    assert HandStore().opponents() == [("Synthetic", 1)]
    assert phone.get(API + "opponents").status_code == 403
    assert host.get(API + "devices").json()["devices"] == []


def test_the_default_device_list_stays_out_of_the_project_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert pairing.devices_path(pairing.DEFAULT_PATH) == tmp_path / "PokerCoach" / "coach.devices.sqlite"


def test_upgrading_a_database_from_before_pairing_keeps_every_row(host, tmp_path):
    """The schema main used before this change, with synthetic rows of each kind."""
    with closing(sqlite3.connect(tmp_path / "data.sqlite")) as db, db:
        db.executescript("""
            CREATE TABLE hands (id INTEGER PRIMARY KEY AUTOINCREMENT, opponent TEXT NOT NULL, created_at TEXT NOT NULL, spot TEXT NOT NULL);
            CREATE INDEX hands_by_opponent ON hands (opponent);
            CREATE TABLE practice_hands (source TEXT PRIMARY KEY, hand_id INTEGER NOT NULL REFERENCES hands(id) ON DELETE CASCADE);
            CREATE TABLE manual_saves (save_id TEXT PRIMARY KEY, hand_id INTEGER NOT NULL REFERENCES hands(id) ON DELETE CASCADE);
            CREATE TABLE sized_reads (opponent TEXT NOT NULL, street_class TEXT NOT NULL, bucket TEXT NOT NULL,
                opportunities INTEGER NOT NULL, folds INTEGER NOT NULL, calls INTEGER NOT NULL, raises INTEGER NOT NULL,
                PRIMARY KEY (opponent, street_class, bucket));
        """)
        for number in range(1, 7):
            db.execute("INSERT INTO hands VALUES (?, ?, '2026-12-01T00:00:00+00:00', ?)",
                       (number, "Ann" if number % 2 else "A/B", json.dumps(SPOT, sort_keys=True)))
        db.execute("INSERT INTO manual_saves VALUES (?, 2)", ("b" * 32,))
        db.execute("INSERT INTO practice_hands VALUES ('session:1', 3)")
        db.execute("INSERT INTO sized_reads VALUES ('Ann', 'postflop', 'small', 1, 1, 0, 0)")
        tables = ("hands", "manual_saves", "practice_hands", "sized_reads")
        before = {name: db.execute(f"SELECT * FROM {name}").fetchall() for name in tables}
    phone = remote(pair(host))
    assert phone.get(API + "opponents").json() == [{"name": "A/B", "hands": 3}, {"name": "Ann", "hands": 3}]
    assert phone.post(API + "hands", json={**HAND, "opponent": "A/B", "save_id": "b" * 32}).is_success  # an old retry
    host.get(API + "export").raise_for_status()
    phone.get("/api/drills/leaks").raise_for_status()
    with closing(sqlite3.connect(tmp_path / "data.sqlite")) as db:
        assert {name: db.execute(f"SELECT * FROM {name}").fetchall() for name in tables} == before


# ---------------------------------------------------------------- practice tables

TABLES = [("/api/practice/table", practice_table), ("/api/practice/multiway/table", multiway_practice)]


@pytest.mark.parametrize("base,module", TABLES)
def test_a_table_answers_only_to_the_device_that_opened_it(host, base, module):
    clients = {"host": host, "one": remote(pair(host, "One")), "two": remote(pair(host, "Two")), "guest": remote()}
    for owner, client in clients.items():
        key = {"Authorization": "Bearer " + client.post(base).raise_for_status().json()["key"]}
        try:
            for other, visitor in clients.items():
                # A guest table is anonymous, so its key is the only identity it has.
                allowed = other == owner or owner == "guest"
                assert visitor.get(base, headers=key).status_code == (200 if allowed else 404), (owner, other)
                if not allowed:
                    revision = {"revision": 1, "action": "fold"}
                    assert visitor.post(base + "/action", headers=key, json=revision).status_code == 404
                    assert visitor.delete(base, headers=key).status_code == 404
        finally:
            assert client.delete(base, headers=key).status_code == 204


def fold(client, base, **settings):
    opened = client.post(base, json=settings).raise_for_status().json()
    key = {"Authorization": "Bearer " + opened["key"]}
    body = {"revision": opened["table"]["revision"], "action": "fold"}
    client.post(base + "/action", headers=key, json=body).raise_for_status()
    return key


def test_paired_heads_up_practice_is_saved_and_guest_practice_is_not(host):
    base = "/api/practice/table"
    guest, phone = remote(), remote(pair(host))
    guest.delete(base, headers=fold(guest, base, opponent="Guest bot"))
    assert HandStore().opponents() == []
    phone.delete(base, headers=fold(phone, base, opponent="Phone bot"))
    assert HandStore().opponents() == [("Phone bot", 1)]


def test_guest_six_max_hands_are_not_stored(host):
    base = "/api/practice/multiway/table"
    database = multiway_practice._history_path()
    guest, phone = remote(), remote(pair(host))
    guest.delete(base, headers=fold(guest, base))
    assert not database.exists()
    phone.delete(base, headers=fold(phone, base))
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM multiway_hand_history").fetchone() == (1,)


@pytest.mark.parametrize("base,module", TABLES)
def test_removing_a_device_closes_its_tables_before_a_timer_can_save(host, base, module):
    phone = remote(pair(host))
    key = phone.post(base).raise_for_status().json()["key"]
    table = module._TABLES[key]
    host.delete(API + "devices?confirm=remove-all").raise_for_status()
    assert key not in module._TABLES and table.closed and table.deadline is None
    assert phone.get(base, headers={"Authorization": "Bearer " + key}).status_code == 404
