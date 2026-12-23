"""Local SQLite storage for logged Coach hands (one row per hand)."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from threading import Lock
from typing import Any, Iterator

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "coach.sqlite"
MAX_NAME_LENGTH = 60
_SOLVE_CACHE_LOCK = Lock()
_SOLVE_CACHE_REVISIONS: dict[Path, int] = {}


def default_path() -> Path:
    return Path(os.environ.get("COACH_DB_PATH", DEFAULT_PATH))


def solve_cache_path(database: Path) -> Path:
    """Where the disposable exact-solve cache for this database lives.

    The default database sits in the project folder, which may be synced
    (OneDrive). Its cache churns, so on Windows it goes to local app data.
    Other databases (tests, scratch copies) keep the cache beside them.
    """
    database = Path(database)
    local = os.environ.get("LOCALAPPDATA")
    if local and database.resolve() == DEFAULT_PATH:
        return Path(local) / "PokerCoach" / "coach.exact-solves.sqlite"
    return database.with_suffix(".exact-solves.sqlite")


def solve_cache_revision(path: Path) -> int:
    with _SOLVE_CACHE_LOCK:
        return _SOLVE_CACHE_REVISIONS.get(Path(os.path.abspath(path)), 0)


@contextmanager
def current_solve_cache(path: Path, revision: int) -> Iterator[bool]:
    """Hold the write lock while checking that Delete all has not intervened."""
    with _SOLVE_CACHE_LOCK:
        yield _SOLVE_CACHE_REVISIONS.get(Path(os.path.abspath(path)), 0) == revision


def clear_solve_cache(database: Path) -> None:
    """Remove the exact-solve cache; it holds strategies derived from saved hands."""
    path = solve_cache_path(database)
    key = Path(os.path.abspath(path))
    with _SOLVE_CACHE_LOCK:
        _SOLVE_CACHE_REVISIONS[key] = _SOLVE_CACHE_REVISIONS.get(key, 0) + 1
        try:
            path.unlink(missing_ok=True)
            return
        except OSError:
            pass  # Windows keeps a file open by another request; empty it instead.
        try:
            with closing(sqlite3.connect(path, timeout=5)) as connection:
                for table in ("exact_solves", "preflop_policies"):
                    connection.execute(f"DROP TABLE IF EXISTS {table}")
                connection.commit()
                connection.execute("VACUUM")
        except sqlite3.Error:
            pass


def normalize_name(name: str) -> str:
    cleaned = " ".join(str(name).split())
    if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
        raise ValueError(f"opponent name must be 1-{MAX_NAME_LENGTH} characters")
    return cleaned


class HandStore:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path is not None else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS hands (id INTEGER PRIMARY KEY AUTOINCREMENT, opponent TEXT NOT NULL, "
                "created_at TEXT NOT NULL, spot TEXT NOT NULL)"
            )
            connection.execute("CREATE INDEX IF NOT EXISTS hands_by_opponent ON hands (opponent)")
            connection.execute("CREATE TABLE IF NOT EXISTS coach_identity (id INTEGER PRIMARY KEY, token TEXT NOT NULL)")
            if not connection.execute("SELECT token FROM coach_identity WHERE id=1").fetchone():
                connection.execute("INSERT OR IGNORE INTO coach_identity VALUES(1, lower(hex(randomblob(16))))")
            connection.execute("CREATE TABLE IF NOT EXISTS portable_ids (uid TEXT PRIMARY KEY, "
                               "hand_id INTEGER UNIQUE NOT NULL REFERENCES hands(id) ON DELETE CASCADE)")
            connection.execute("CREATE TABLE IF NOT EXISTS erased_saves (digest BLOB PRIMARY KEY)")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS practice_hands (source TEXT PRIMARY KEY, "
                "hand_id INTEGER NOT NULL REFERENCES hands(id) ON DELETE CASCADE)"
            )
            # Manual save retries must not classify these hands as practice sessions.
            connection.execute(
                "CREATE TABLE IF NOT EXISTS manual_saves (save_id TEXT PRIMARY KEY, "
                "hand_id INTEGER NOT NULL REFERENCES hands(id) ON DELETE CASCADE)"
            )
            # Proposal B (bet-size-conditioned reads): a derived cache of the opponent's responses to our
            # bets by size bucket.  Created if missing; the hands table is untouched, and the cache can
            # always be rebuilt by replaying the stored hands.
            connection.execute(
                "CREATE TABLE IF NOT EXISTS sized_reads (opponent TEXT NOT NULL, street_class TEXT NOT NULL, bucket TEXT NOT NULL, "
                "opportunities INTEGER NOT NULL, folds INTEGER NOT NULL, calls INTEGER NOT NULL, raises INTEGER NOT NULL, "
                "PRIMARY KEY (opponent, street_class, bucket))"
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA secure_delete = ON")
            with connection:
                yield connection

    def target(self, connection) -> str:
        token = connection.execute("SELECT token FROM coach_identity WHERE id=1").fetchone()[0]
        return sha256(f"{self.path.resolve()}:{token}".encode()).hexdigest()

    def _erase(self, connection, where="", args=()):
        from .backups import purge
        # BEGIN IMMEDIATE serializes erase, publish and restore across processes.
        connection.execute("BEGIN IMMEDIATE")
        if where and not connection.execute("SELECT 1 FROM hands " + where, args).fetchone():
            return 0
        try:
            purge(self.path)
        except OSError as error:
            raise ValueError("Could not purge backups. History kept. Check backup permissions and retry.") from error
        if where:
            rows = connection.execute("SELECT save_id FROM manual_saves JOIN hands ON id=hand_id " + where, args)
            connection.executemany("INSERT OR IGNORE INTO erased_saves VALUES (?)",
                                   [(sha256(key.encode()).digest(),) for key, in rows])
        else:
            connection.execute("UPDATE coach_identity SET token=lower(hex(randomblob(16)))")
            connection.execute("DELETE FROM erased_saves")
        connection.execute("DELETE FROM sized_reads WHERE opponent IN (SELECT opponent FROM hands " + where + ")", args)
        return connection.execute("DELETE FROM hands " + where, args).rowcount

    def add(self, opponent: str, spot: dict[str, Any], *, practice_source: str | None = None,
            save_id: str | None = None, target: str | None = None) -> int:
        name, payload = normalize_name(opponent), json.dumps(spot, sort_keys=True)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if target is not None and target != self.target(connection):
                raise ValueError("Coach database changed. Return to the original server.")
            if save_id is not None:
                if connection.execute("SELECT 1 FROM erased_saves WHERE digest=?",
                                      (sha256(save_id.encode()).digest(),)).fetchone():
                    raise ValueError("This save was erased. Discard the local retry.")
                previous = connection.execute(
                    "SELECT id, opponent, spot FROM manual_saves JOIN hands ON hand_id = id WHERE save_id = ?",
                    (save_id,),
                ).fetchone()
                if previous:
                    if previous[1:] != (name, payload):
                        raise ValueError("this save ID already belongs to a different hand")
                    return previous[0]
            if practice_source is not None:
                previous = connection.execute(
                    "SELECT hand_id FROM practice_hands WHERE source = ?", (practice_source,)
                ).fetchone()
                if previous:
                    return previous[0]
            cursor = connection.execute(
                "INSERT INTO hands (opponent, created_at, spot) VALUES (?, ?, ?)",
                (name, datetime.now(timezone.utc).isoformat(), payload),
            )
            if save_id is not None:
                connection.execute(
                    "INSERT INTO manual_saves (save_id, hand_id) VALUES (?, ?)", (save_id, cursor.lastrowid)
                )
            if practice_source is not None:
                connection.execute(
                    "INSERT INTO practice_hands (source, hand_id) VALUES (?, ?)", (practice_source, cursor.lastrowid)
                )
            hand_id = int(cursor.lastrowid)
        from .backups import automatic
        automatic(self)
        return hand_id

    def hands(self, opponent: str, *, through_id: int | None = None) -> list[dict[str, Any]]:
        return [json.loads(row) for row in self.hand_payloads(opponent, through_id=through_id)]

    def hand_payloads(self, opponent: str, *, through_id: int | None = None) -> list[str]:
        """Read the opponent's current, ordered history in one SQLite query."""
        query = "SELECT spot FROM hands WHERE opponent = ?"
        parameters = (normalize_name(opponent),)
        if through_id is not None:
            query += " AND id <= ?"
            parameters += (through_id,)
        with self._connect() as connection:
            rows = connection.execute(query + " ORDER BY id", parameters).fetchall()
        return [row[0] for row in rows]

    def latest_hand_id(self) -> int:
        with self._connect() as connection:
            return connection.execute("SELECT COALESCE(MAX(id), 0) FROM hands").fetchone()[0]

    def hands_with_meta(self, opponent: str) -> list[dict[str, Any]]:
        """Logged hands for one opponent, newest first, with id and created_at."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, created_at, spot, save_id FROM hands LEFT JOIN manual_saves ON id=hand_id "
                "WHERE opponent = ? ORDER BY id DESC",
                (normalize_name(opponent),),
            ).fetchall()
        return [{"id": row_id, "created_at": created_at, "spot": json.loads(spot),
                 **({"save_id": key} if key else {})} for row_id, created_at, spot, key in rows]

    def all_hands(self, opponent: str | None = None) -> list[dict[str, Any]]:
        """Every logged hand (optionally one opponent's), oldest first, with its opponent name."""
        query, args = "SELECT id, opponent, created_at, spot FROM hands", ()
        if opponent is not None:
            query, args = query + " WHERE opponent = ?", (normalize_name(opponent),)
        with self._connect() as connection:
            rows = connection.execute(query + " ORDER BY id", args).fetchall()
        return [{"id": row_id, "opponent": name, "created_at": created_at, "spot": json.loads(spot)} for row_id, name, created_at, spot in rows]

    def delete_hand(self, hand_id: int) -> bool:
        with self._connect() as connection:
            removed = self._erase(connection, "WHERE id=?", (hand_id,))
        if removed:
            self._backup_remaining()
        return removed > 0

    def delete_opponent(self, opponent: str) -> int:
        name = normalize_name(opponent)
        with self._connect() as connection:
            removed = self._erase(connection, "WHERE opponent=?", (name,))
            connection.execute("DELETE FROM sized_reads WHERE opponent=?", (name,))
        if removed:
            self._backup_remaining()
        return removed

    def _backup_remaining(self) -> None:
        # The old snapshots were purged under the erase lock. Snapshot only
        # committed survivors, using the same writer lock and empty-store guard
        # as a normal save. A backup failure must not undo an intentional erase.
        from .backups import automatic
        automatic(self)

    def save_sized_reads(self, opponent: str, cells: dict[str, tuple[int, int, int, int]], street_class: str = "postflop",
                         *, expected_history: list[dict] | None = None) -> None:
        """Replace the cached cells (bucket -> (opportunities, folds, calls, raises)) of one opponent."""
        name = normalize_name(opponent)
        with self._connect() as connection:
            if expected_history is not None:
                connection.execute("BEGIN IMMEDIATE")
                rows = connection.execute("SELECT spot FROM hands WHERE opponent=? ORDER BY id", (name,))
                if [json.loads(raw) for raw, in rows] != expected_history:
                    return  # a concurrent erase or save invalidated this computation
            connection.execute("DELETE FROM sized_reads WHERE opponent = ? AND street_class = ?", (name, street_class))
            connection.executemany(
                "INSERT INTO sized_reads (opponent, street_class, bucket, opportunities, folds, calls, raises) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(name, street_class, bucket, *map(int, values)) for bucket, values in sorted(cells.items())],
            )

    def sized_reads(self, opponent: str, street_class: str = "postflop") -> dict[str, tuple[int, int, int, int]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT bucket, opportunities, folds, calls, raises FROM sized_reads WHERE opponent = ? AND street_class = ? ORDER BY bucket",
                (normalize_name(opponent), street_class),
            ).fetchall()
        return {bucket: (n, folds, calls, raises) for bucket, n, folds, calls, raises in rows}

    def delete_all(self) -> int:
        """Remove every logged hand and every cached read; returns the number of hands removed."""
        with self._connect() as connection:
            removed = self._erase(connection)
            connection.execute("DELETE FROM sized_reads")
        # Rewrite the file so deleted hands do not linger in SQLite's free pages.
        connection = sqlite3.connect(self.path, isolation_level=None)
        try:
            connection.execute("VACUUM")
        finally:
            connection.close()
        clear_solve_cache(self.path)
        return removed

    def summary(self) -> dict[str, Any]:
        """Where the Coach keeps its data and how much is there."""
        with self._connect() as connection:
            hands, opponents, first, last = connection.execute(
                "SELECT COUNT(*), COUNT(DISTINCT opponent), MIN(created_at), MAX(created_at) FROM hands"
            ).fetchone()
        return {
            "path": str(self.path.resolve()),
            "size_bytes": self.path.stat().st_size if self.path.exists() else 0,
            "hands": hands, "opponents": opponents, "first_logged": first, "last_logged": last,
        }

    def opponents(self) -> list[tuple[str, int]]:
        with self._connect() as connection:
            return [(name, count) for name, count in connection.execute("SELECT opponent, COUNT(*) FROM hands GROUP BY opponent ORDER BY opponent")]
