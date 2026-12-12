"""Coach exchange v1. The hands are authoritative, profiles are a readable checksum."""
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
import re

from .service import _build_profile, _replay, profile_summary, spot_from_dict, spot_to_dict
from .store import normalize_name

MAX_BYTES = 16 * 1024 * 1024
MAX_HANDS = 10_000
IDENTITY = re.compile(r"(?:manual:[a-f0-9]{32}|practice:[A-Za-z0-9_-]{1,128}:[1-9]\d{0,15}|legacy:[a-f0-9]{32}:[1-9]\d{0,18})", re.ASCII)


def encode(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()


def _stored_spot(raw):
    """Project old folded hands onto the cards actually dealt, without editing SQLite."""
    actions = raw.get("actions")
    if actions and actions[-1].get("action") == "fold" and (raw.get("board") or raw.get("villain_cards")):
        # Through 13d an otherwise legal fold could have extra board or opponent
        # cards. Replay before trimming so invalid cards/actions are still rejected.
        # Uploaded documents never take this path and remain strictly validated.
        status, payload, _ = _replay(spot_from_dict(raw))
        check(status == "hand_complete" and not payload["result"]["showdown"])
        dealt = list(payload["result"]["state"].community_cards)
        check(raw.get("board", [])[:len(dealt)] == dealt)
        if raw.get("villain_cards") is not None or raw.get("board", []) != dealt:
            return {**raw, "board": dealt, "villain_cards": None}
    return raw


def records(db):
    token = db.execute("SELECT token FROM coach_identity WHERE id=1").fetchone()[0]
    rows = db.execute("""
        SELECT h.id, h.opponent, h.created_at, h.spot, m.save_id, p.source, u.uid
        FROM hands h LEFT JOIN manual_saves m ON m.hand_id=h.id
        LEFT JOIN practice_hands p ON p.hand_id=h.id LEFT JOIN portable_ids u ON u.hand_id=h.id
        ORDER BY h.id
    """)
    for row_id, name, created, spot, key, source, uid in rows:
        identity = (f"manual:{key}" if key else f"practice:{source}" if source
                    else uid or f"legacy:{token}:{row_id}")
        yield {"uid": identity, "opponent": name, "created_at": created, "spot": _stored_spot(json.loads(spot))}


def check(condition):
    if not condition:
        raise ValueError("Invalid Coach history")


def validate_hand(row):
    check(isinstance(row, dict) and set(row) == {"uid", "opponent", "created_at", "spot"})
    check(IDENTITY.fullmatch(row["uid"]))
    name = row["opponent"]
    check(isinstance(name, str) and name == normalize_name(name) and "\0" not in name)
    name.encode("utf-8")
    check(len(row["created_at"]) <= 48 and datetime.fromisoformat(row["created_at"]).tzinfo)
    raw = row["spot"]
    check(isinstance(raw, dict) and raw.get("hero_position", "button") in ("button", "big_blind"))
    check(isinstance(raw.get("actions"), list) and len(raw["actions"]) <= 80)
    check(isinstance(raw.get("hero_cards"), list) and isinstance(raw.get("board", []), list))
    check(raw.get("villain_cards") is None or isinstance(raw["villain_cards"], list))
    for k in ("small_blind", "big_blind", "hero_stack", "villain_stack"):
        n = raw.get(k, 1)
        check(type(n) is int and 0 < n <= (10_000_000 if k.endswith("stack") else 2**63 - 1))
    for action in raw["actions"]:
        check(isinstance(action, dict) and set(action) <= {"actor", "action", "amount"})
        n = action.get("amount")
        check(n is None or (type(n) is int and 0 < n <= 10_000_000))
    spot = spot_from_dict(raw)
    check(set(raw) <= set(spot_to_dict(spot)))
    status, payload, _ = _replay(spot)
    check(status == "hand_complete")
    result = payload["result"]
    check(list(result["state"].community_cards) == spot.board)
    check(spot.villain_cards is None or result["showdown"])


def document(hands):
    grouped = defaultdict(list)
    seen = set()
    for row in hands:
        validate_hand(row)
        check(row["uid"] not in seen)
        seen.add(row["uid"])
        grouped[row["opponent"]].append(row["spot"])
    profiles = {name: profile_summary(_build_profile(spots).snapshot()) for name, spots in grouped.items()}
    return {"format": "poker-coach", "version": 1, "hands": hands, "profiles": profiles}


def export(db):
    hands = list(records(db))
    check(len(hands) <= MAX_HANDS)
    data = encode(document(hands))
    check(len(data) <= MAX_BYTES)
    return data


def unique_fields(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs))
    return obj


def parse(data):
    check(len(data) <= MAX_BYTES)
    value = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    check(isinstance(value, dict) and value.get("format") == "poker-coach")
    check(type(value.get("version")) is int and value["version"] == 1)
    hands = value["hands"]
    check(isinstance(hands, list) and len(hands) <= MAX_HANDS)
    check(encode(document(hands)) == encode(value))
    return hands


def rebuild(db, name):
    rows = db.execute("SELECT spot FROM hands WHERE opponent=? ORDER BY id", (name,))
    model = _build_profile(json.loads(raw) for raw, in rows)
    db.execute("DELETE FROM sized_reads WHERE opponent=?", (name,))
    db.executemany("INSERT INTO sized_reads VALUES (?, 'postflop', ?, ?, ?, ?, ?)", [
        (name, key, cell.opportunities, cell.folds, cell.calls, cell.raises)
        for key, cell in model.sized_stats.items()
    ])


def merge(store, db, hands, confirmation):
    # Bind the preview to both histories. A concurrent save invalidates it.
    existing = {r["uid"]: r for r in records(db)}
    digest = sha256(encode([store.target(db), existing, hands])).hexdigest()
    new = []
    for row in hands:
        old = existing.get(row["uid"])
        if old is None:
            new.append(row)
        elif old != row:
            raise ValueError("Conflicting hand identity")
    changed = {row["opponent"] for row in new}
    if confirmation is not None:
        check(confirmation == digest)
        for row in new:
            cur = db.execute("INSERT INTO hands(opponent, created_at, spot) VALUES (?, ?, ?)",
                             (row["opponent"], row["created_at"], json.dumps(row["spot"], sort_keys=True)))
            kind, key = row["uid"].split(":", 1)
            if kind == "manual":
                db.execute("INSERT INTO manual_saves VALUES (?, ?)", (key, cur.lastrowid))
                db.execute("DELETE FROM erased_saves WHERE digest=?", (sha256(key.encode()).digest(),))
            elif kind == "practice":
                db.execute("INSERT INTO practice_hands VALUES (?, ?)", (key, cur.lastrowid))
            else:
                db.execute("INSERT INTO portable_ids VALUES (?, ?)", (row["uid"], cur.lastrowid))
        for name in changed:
            rebuild(db, name)
    return {"preview": digest, "add": len(new), "skip": len(hands) - len(new),
            "opponents": len(changed), "total": len(existing) + len(new)}
