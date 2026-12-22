"""Pair the owner's phone once with a short code shown on the host computer.

Devices live in their own SQLite file, never in the Coach database, so exports
and backups cannot hold pairing data and a restore cannot bring a device back.
Only a SHA-256 hash of each 256-bit token is stored. The code stays in memory.
"""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import compare_digest
import os
from pathlib import Path
import re
from secrets import randbelow, token_hex, token_urlsafe
import sqlite3
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path as PathParam, Request
from pydantic import BaseModel, ConfigDict, Field

from .store import DEFAULT_PATH, default_path

CODE_SECONDS = 300
MAX_TRIES = 5
NAME_LENGTH = 40
SEEN_EVERY = timedelta(minutes=1)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_lock = Lock()
_code = None  # {"code", "expires", "tries"} while a code can still be used

router = APIRouter(prefix="/api/coach")


def devices_path(database: Path) -> Path:
    """Outside the possibly synced project folder for the default database, like the solve cache."""
    local = os.environ.get("LOCALAPPDATA")
    if local and Path(database).resolve() == DEFAULT_PATH:
        return Path(local) / "PokerCoach" / "coach.devices.sqlite"
    return Path(database).with_suffix(".devices.sqlite")


@contextmanager
def _devices():
    path = devices_path(default_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("PRAGMA secure_delete = ON")
        db.execute("CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, "
                   "name TEXT NOT NULL, paired_at TEXT NOT NULL, last_used TEXT NOT NULL)")
        yield db


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def identify(token: str) -> str | None:
    """The ID of the device holding this token. Read on every request, so removal is immediate."""
    if not _TOKEN.fullmatch(token) or not devices_path(default_path()).exists():
        return None
    with _devices() as db:
        row = db.execute("SELECT id, last_used FROM devices WHERE token_hash=?", (_digest(token),)).fetchone()
        if row is None:
            return None
        now = datetime.now(timezone.utc)
        if not timedelta(0) <= now - datetime.fromisoformat(row[1]) < SEEN_EVERY:
            db.execute("UPDATE devices SET last_used=? WHERE id=?", (now.isoformat(), row[0]))
        return row[0]


def device_name(device_id: str) -> str | None:
    with _devices() as db:
        row = db.execute("SELECT name FROM devices WHERE id=?", (device_id,)).fetchone()
    return row[0] if row else None


def _live_code():
    global _code
    if _code is not None and monotonic() >= _code["expires"]:
        _code = None
    return _code


def _listing() -> dict:
    with _devices() as db:
        rows = db.execute("SELECT id, name, paired_at, last_used FROM devices ORDER BY last_used DESC").fetchall()
    with _lock:
        waiting = _live_code() is not None
    return {"devices": [dict(zip(("id", "name", "paired_at", "last_used"), row)) for row in rows],
            "code_active": waiting}


@contextmanager
def _storage_errors():
    try:
        yield
    except (OSError, sqlite3.Error) as error:
        raise HTTPException(503, "Could not read or write the list of paired devices. Try again.") from error


@router.get("/devices")
def list_devices():
    with _storage_errors():
        return _listing()


@router.post("/devices/code")
def new_code():
    """Show one code at a time. Asking again replaces the previous one."""
    global _code
    with _lock:
        _code = {"code": f"{randbelow(10 ** 6):06}", "expires": monotonic() + CODE_SECONDS, "tries": MAX_TRIES}
        return {"code": _code["code"], "seconds": CODE_SECONDS}


@router.delete("/devices/code")
def cancel_code():
    global _code
    with _lock:
        _code = None
    return {"code_active": False}


def _close_tables(device_ids):
    # Without this, a running turn timer could still save one more practice hand.
    import multiway_practice
    import practice_table
    for device_id in device_ids:
        practice_table.close_device_tables(device_id)
        multiway_practice.close_device_tables(device_id)


@router.delete("/devices/{device_id}")
def remove_device(device_id: Annotated[str, PathParam(pattern=r"^[0-9a-f]{16}$")]):
    with _storage_errors(), _devices() as db:
        removed = db.execute("DELETE FROM devices WHERE id=?", (device_id,)).rowcount
    if not removed:
        raise HTTPException(404, "That device is already removed.")
    _close_tables([device_id])
    with _storage_errors():
        return _listing()


@router.delete("/devices")
def remove_all_devices(confirm: Literal["remove-all"]):
    global _code
    with _lock:  # a code shown before this must not add a device straight after it
        _code = None
        with _storage_errors(), _devices() as db:
            removed = [row[0] for row in db.execute("SELECT id FROM devices")]
            db.execute("DELETE FROM devices")
    _close_tables(removed)
    with _storage_errors():
        return _listing()


class PairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(default="", max_length=200)


def _clean_name(name: str) -> str:
    printable = "".join(c if c.isprintable() else " " for c in name)
    return " ".join(printable.split())[:NAME_LENGTH].strip() or "Unnamed device"


@router.post("/pair", status_code=201)
def pair(request: PairRequest, http: Request):
    from .access import same_site
    if not same_site(http.scope):
        raise HTTPException(403, "Open Coach at the address shown on the host computer, then pair again.")
    global _code
    entered = re.sub(r"[\s-]", "", request.code)
    with _lock:
        live = _live_code()
        if live is None:
            raise HTTPException(403, "No pairing code is active. Make a new code on the host computer.")
        if not compare_digest(entered.encode(), live["code"].encode()):
            live["tries"] -= 1
            if live["tries"] <= 0:
                _code = None
                raise HTTPException(403, "Too many wrong tries. Make a new code on the host computer.")
            left = live["tries"]
            raise HTTPException(403, f"That code is not right. {left} {'try' if left == 1 else 'tries'} left.")
        token, now, name = token_urlsafe(32), datetime.now(timezone.utc).isoformat(), _clean_name(request.name)
        with _storage_errors(), _devices() as db:
            db.execute("INSERT INTO devices VALUES (?, ?, ?, ?, ?)", (token_hex(8), _digest(token), name, now, now))
        _code = None  # used once
    return {"token": token, "name": name}
