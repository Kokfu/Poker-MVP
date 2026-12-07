"""Bounded local storage of the Coach's exact policies and EV inputs.

Reads happen on the request thread. Writes (packing a solve and storing it)
happen afterwards on one background writer thread, under the revision the
request started with, so the answer is returned without waiting for them.
``flush()`` waits for pending writes.
"""

from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
import json
from os import getenv
from pathlib import Path
import platform
import sqlite3
from threading import Lock
from types import SimpleNamespace
from zipfile import BadZipFile

import numpy as np

from solver.bot import StreetSolve
from solver.cfr import RangeSolver
from solver.tree import StreetTree
from .store import current_solve_cache, solve_cache_revision


_READ_ONLY = False  # presolve workers read the cache; the server writes their results
_LIMIT = 32 * 1024 * 1024  # disposable; oldest solves go first
_PREFLOP_LIMIT = 32
_WRITER: ThreadPoolExecutor | None = None
_WRITER_LOCK = Lock()
_PENDING: set = set()
_NUMERIC_ENV = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                "OPENBLAS_CORETYPE", "NPY_DISABLE_CPU_FEATURES")


@lru_cache(maxsize=1)
def _solver_revision():
    from solver import cfr

    digest = sha256(b"coach-exact-cache-1")
    source = Path(cfr.__file__).parent
    for file in sorted(source.glob("*.py")):
        digest.update(file.name.encode())
        digest.update(file.read_bytes())
    return digest.hexdigest()


def _json_part(value):
    if isinstance(value, bytes):
        return {"bytes_sha256": sha256(value).hexdigest()}
    if isinstance(value, np.generic):
        return value.item()
    return asdict(value)


@lru_cache(maxsize=1)
def _runtime_revision():
    try:
        evaluator_version = version("eval7")
    except PackageNotFoundError:
        return None
    return (platform.python_version(), np.__version__, evaluator_version,
            platform.system(), platform.machine(), platform.processor())


def _later(job) -> None:
    """Run a cache write on the background writer thread."""
    global _WRITER
    with _WRITER_LOCK:
        if _WRITER is None:
            _WRITER = ThreadPoolExecutor(1, thread_name_prefix="coach-solve-disk")
        try:
            future = _WRITER.submit(job)
        except RuntimeError:
            return  # interpreter shutdown: the cache is disposable
        _PENDING.add(future)
    future.add_done_callback(_written)


def _written(future) -> None:
    with _WRITER_LOCK:
        _PENDING.discard(future)


def flush(timeout: float | None = None) -> None:
    """Wait for the cache writes started so far."""
    with _WRITER_LOCK:
        pending = list(_PENDING)
    wait(pending, timeout)


def _key_digest(exact_key):
    runtime = _runtime_revision()
    if runtime is None:
        raise OSError("eval7 package version is unavailable")
    namespace = (_solver_revision(), runtime, tuple(getenv(name) for name in _NUMERIC_ENV))
    payload = json.dumps((namespace, exact_key), default=_json_part, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def _pack(solve):
    data = BytesIO()
    arrays = {f"policy_{node}": policy for node, policy in solve.average.items()}
    np.savez(data, combo_0=solve.combos[0], combo_1=solve.combos[1],
             win=solve.solver.win[0], compat=solve.solver.compat[0].astype(bool), **arrays)
    return data.getvalue()


def _unpack(row, root_state, menu, ranges):
    payload, locked, candidates, seconds = row
    tree = StreetTree(root_state, menu)
    with np.load(BytesIO(payload), allow_pickle=False) as data:
        combos = (data["combo_0"], data["combo_1"])
        working_ranges = (ranges[0][combos[0]], ranges[1][combos[1]])
        solver = RangeSolver(tree, working_ranges, data["win"], data["compat"], combo_ids=combos)
        policies = {node.index: data[f"policy_{node.index}"] for node in solver.decisions}
        if any(policies[node.index].shape != (len(node.actions), len(combos[node.player])) for node in solver.decisions):
            raise ValueError("cached strategy shape differs from the current tree")
    return StreetSolve(tree, combos, policies, None, seconds, locked, solver, candidates)


def read_only() -> None:
    global _READ_ONLY
    _READ_ONLY = True


def unpack_row(row, root_state, menu, ranges):
    """A stored (payload, locked, candidates, seconds) row as a StreetSolve, or None."""
    try:
        return _unpack(row, root_state, menu, ranges)
    except (OSError, BadZipFile, ValueError, TypeError, IndexError, KeyError):
        return None


def store_payload(path, exact_key, row, *, revision):
    """Write a presolved row under the server's revision check."""
    try:
        key = _key_digest(exact_key)
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    payload, locked, candidates, seconds = row
    with current_solve_cache(path, revision) as current:
        if current:
            _write(path, key, SimpleNamespace(locked_nodes=locked, candidate_locks=candidates, seconds=seconds), payload)


def _read(path, key, root_state, menu, ranges):
    try:
        if not path.is_file():
            return None
        with closing(sqlite3.connect(path, timeout=0.05)) as connection:
            row = connection.execute(
                "SELECT payload, locked, candidates, seconds FROM exact_solves WHERE cache_key = ?", (key,)
            ).fetchone()
        return _unpack(row, root_state, menu, ranges) if row else None
    except (OSError, sqlite3.Error, BadZipFile, ValueError, TypeError, IndexError, KeyError):
        return None  # The cache is disposable and may be in use by another process.


def _write(path, key, solve, payload):
    try:
        with closing(sqlite3.connect(path, timeout=0.05)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS exact_solves (ordinal INTEGER PRIMARY KEY, cache_key TEXT UNIQUE, "
                "payload BLOB NOT NULL, locked INTEGER, candidates INTEGER, seconds REAL)"
            )
            connection.execute(
                "INSERT OR REPLACE INTO exact_solves (cache_key, payload, locked, candidates, seconds) VALUES (?, ?, ?, ?, ?)",
                (key, payload, solve.locked_nodes, solve.candidate_locks, solve.seconds),
            )
            connection.execute(
                "DELETE FROM exact_solves WHERE ordinal IN (SELECT ordinal FROM "
                "(SELECT ordinal, sum(length(payload)) OVER (ORDER BY ordinal DESC) AS total FROM exact_solves) "
                "WHERE total > ?)", (_LIMIT,),
            )
    except (OSError, sqlite3.Error):
        return  # A failed write must not interfere with advice.


def load_or_compute(path, exact_key, root_state, menu, ranges, compute, *, revision=None):
    if revision is None:
        revision = solve_cache_revision(path)
    try:
        key = _key_digest(exact_key)
    except OSError:
        return compute()
    cached = _read(path, key, root_state, menu, ranges)
    if cached is not None:
        return cached
    solve = compute()
    if _READ_ONLY or solve.solver is None or solve.unlocked_average is not None or solve.sized_info is not None:
        return solve
    _later(lambda: _store(path, key, solve, revision))
    return solve


def _store(path, key, solve, revision):
    try:
        payload = _pack(solve)
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    with current_solve_cache(path, revision) as current:
        if current:
            _write(path, key, solve, payload)


def load_preflop_policy(path, exact_key, tree, classes, compute, *, revision=None):
    if revision is None:
        revision = solve_cache_revision(path)
    try:
        key = _key_digest(("locked_preflop", exact_key))
    except OSError:
        return compute()
    try:
        if path.is_file():
            with closing(sqlite3.connect(path, timeout=0.05)) as connection:
                row = connection.execute("SELECT payload FROM preflop_policies WHERE cache_key = ?", (key,)).fetchone()
            if row:
                with np.load(BytesIO(row[0]), allow_pickle=False) as data:
                    policy = {node.index: data[f"policy_{node.index}"] for node in tree.nodes if node.kind == "decision"}
                if all(policy[node.index].shape == (len(node.actions), classes)
                       for node in tree.nodes if node.kind == "decision"):
                    return policy
    except (OSError, sqlite3.Error, BadZipFile, ValueError, TypeError, KeyError):
        pass

    policy = compute()
    if not _READ_ONLY:
        _later(lambda: _store_preflop(path, key, policy, revision))
    return policy


def _store_preflop(path, key, policy, revision):
    try:
        data = BytesIO()
        np.savez(data, **{f"policy_{node}": values for node, values in policy.items()})
        payload = data.getvalue()
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    with current_solve_cache(path, revision) as current:
        if not current:
            return
        try:
            with closing(sqlite3.connect(path, timeout=0.05)) as connection, connection:
                connection.execute("CREATE TABLE IF NOT EXISTS preflop_policies "
                                   "(ordinal INTEGER PRIMARY KEY, cache_key TEXT UNIQUE, payload BLOB NOT NULL)")
                connection.execute("INSERT OR REPLACE INTO preflop_policies (cache_key, payload) VALUES (?, ?)",
                                   (key, payload))
                connection.execute("DELETE FROM preflop_policies WHERE ordinal IN "
                                   "(SELECT ordinal FROM preflop_policies ORDER BY ordinal DESC LIMIT -1 OFFSET ?)",
                                   (_PREFLOP_LIMIT,))
        except (OSError, sqlite3.Error):
            pass
