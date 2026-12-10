"""Build a request's board equity matrices in helper processes.

A postflop answer needs one equity matrix per street board it replays
(flop, turn and river). A matrix depends only on its board, so the server
starts all of them as soon as it has replayed the entered actions, while
the request thread loads the opponent profile, the locked preflop policy
and the earlier streets' solves. A helper process runs the same function
on the same board and returns the arrays unchanged, so every answer is the
same as before.

The helpers start with the server. Until they are ready, when one fails,
and with ``POKER_COACH_EQUITY_WORKERS=0``, the request thread builds its
matrices itself, as before.
"""

from concurrent.futures import ProcessPoolExecutor
import multiprocessing
from os import getenv
from threading import Event, Lock, Thread

DEFAULT_WORKERS = 2
_LOCK = Lock()
_POOL: ProcessPoolExecutor | None = None
_READY = Event()


def configured_workers() -> int:
    try:
        return max(0, min(int(getenv("POKER_COACH_EQUITY_WORKERS", str(DEFAULT_WORKERS))), 4))
    except ValueError:
        return DEFAULT_WORKERS


def _warm() -> bool:
    from solver import bot  # noqa: F401  (loads NumPy, Eval7 and the combo tables)

    return True


def _compute(board: tuple[str, ...], runouts: int):
    from solver.bot import compute_full_equity

    return compute_full_equity(board, runouts)


def start(workers: int | None = None) -> None:
    """Start the helpers in the background (no-op when already started or off)."""
    global _POOL
    workers = configured_workers() if workers is None else workers
    with _LOCK:
        if _POOL is not None or workers <= 0:
            return
        pool = _POOL = ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"))
        warming = [pool.submit(_warm) for _ in range(workers)]

    def mark_ready():
        try:
            for future in warming:
                future.result()
        except Exception:
            return  # requests keep building their own matrices
        with _LOCK:
            if _POOL is pool:
                _READY.set()

    Thread(target=mark_ready, name="coach-equity-warmup", daemon=True).start()


def stop() -> None:
    global _POOL
    with _LOCK:
        pool, _POOL = _POOL, None
        _READY.clear()
    if pool is not None:
        pool.shutdown(wait=True, cancel_futures=True)


def ready() -> bool:
    return _READY.is_set()


def prefetch(boards, runouts: int) -> int:
    """Start each board's matrix in a helper; returns how many were started."""
    if not _READY.is_set():
        return 0
    from solver.bot import _EQUITY_CACHE, compute_full_equity

    started = 0
    for board in map(tuple, boards):
        key = (board, runouts)
        if _EQUITY_CACHE.has(key):
            continue
        with _LOCK:
            pool = _POOL
            if pool is None:
                return started
            try:
                future = pool.submit(_compute, board, runouts)
            except RuntimeError:  # a broken or stopped pool
                return started

        def result(future=future, board=board):
            try:
                return future.result()
            except Exception:
                return compute_full_equity(board, runouts)

        started += _EQUITY_CACHE.start(key, result)
    return started
