"""Publish only checked snapshots. All publication and pruning holds the live DB writer lock."""
from contextlib import closing
from hashlib import sha256
import logging
import os
from pathlib import Path
import re
import sqlite3
from time import time_ns
from uuid import uuid4

from . import portable

KEEP = 5
INTERVAL = 15 * 60
FILE = re.compile(r"coach-(\d{19})-([a-f0-9]{64})\.sqlite")
_errors = {}


def folder(database):
    base = Path(os.getenv("LOCALAPPDATA") or os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    root = Path(os.getenv("COACH_BACKUP_DIR") or base / "PokerCoach" / "backups")
    return root / sha256(os.path.normcase(str(database.resolve())).encode()).hexdigest()[:24]


def files(database):
    root = folder(database)
    try:
        paths = list(root.iterdir())
    except FileNotFoundError:
        return []
    return sorted((p for p in paths if FILE.fullmatch(p.name)), reverse=True)


def purge(database):
    root = folder(database)
    try:
        paths = list(root.iterdir())
    except FileNotFoundError:
        paths = []
    for path in paths:
        if FILE.fullmatch(path.name) or path.name.startswith(".pending-"):
            path.unlink()
    _errors.pop(database, None)


def checksum(path):
    digest = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path, digest):
    portable.check(not path.is_symlink() and checksum(path) == digest)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        portable.check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        portable.check(db.execute("PRAGMA foreign_key_check").fetchone() is None)
        hands = list(portable.records(db))
        portable.document(hands)
        return hands


def snapshot(store, *, force=False):
    with store._connect() as lock:
        lock.execute("BEGIN IMMEDIATE")
        if not lock.execute("SELECT 1 FROM hands LIMIT 1").fetchone():
            return
        prior = files(store.path)
        now = time_ns()
        if prior and not force and 0 <= now - int(FILE.fullmatch(prior[0].name)[1]) < INTERVAL * 10**9:
            return
        root = folder(store.path)
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        for path in root.iterdir():
            if path.name.startswith(".pending-"):
                path.unlink()
        temp = root / (".pending-" + uuid4().hex)
        try:
            # A separate read connection makes SQLite's online backup API safe
            # while the first connection blocks concurrent writers (including erase).
            with store._connect() as source, closing(sqlite3.connect(temp)) as dest:
                source.backup(dest)
            digest = checksum(temp)
            hands = verify(temp, digest)
            portable.check(hands == list(portable.records(lock)))
            destination = root / f"coach-{now}-{digest}.sqlite"
            if destination.exists():
                raise FileExistsError("Backup already exists")
            temp.rename(destination)
            for path in prior[KEEP - 1:]:
                path.unlink()
            _errors.pop(store.path, None)
        finally:
            temp.unlink(missing_ok=True)


def automatic(store):
    try:
        snapshot(store)
    except Exception:
        # A committed hand stays committed even if backup storage is unavailable.
        _errors[store.path] = "Automatic backup failed. Check space and permissions, then back up again."
        logging.getLogger(__name__).exception("Automatic Coach backup failed")


def listing(store):
    return {"folder": str(folder(store.path)), "keep": KEEP, "error": _errors.get(store.path),
            "items": [{"id": p.name, "time": int(FILE.fullmatch(p.name)[1]) // 10**6,
                       "bytes": p.stat().st_size} for p in files(store.path)]}


def restore(store, name, confirmation):
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        match = FILE.fullmatch(name)
        portable.check(match)
        hands = verify(folder(store.path) / name, match[2])
        return portable.merge(store, db, hands, confirmation)
