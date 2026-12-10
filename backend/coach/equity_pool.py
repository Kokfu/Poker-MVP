"""Build a request's board equity matrices in helper processes.

A postflop answer needs one equity matrix per street board it replays
(flop, turn and river). A matrix depends only on its board, so the server
starts all of them as soon as it has replayed the entered actions, while
the request thread loads the opponent profile, the locked preflop policy
and the earlier streets' solves. A helper process runs the same function
on the same board and returns the arrays unchanged, so every answer is the
same as before.

A turn board (48 river cards) whose matrix is the only one started is split
over two helpers by river card: each returns its integer counts, and the
request thread adds them and finishes the matrix. Integer counts add up
the same in any order, so the matrix is identical byte for byte.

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
_WORKERS = 0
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


def _compute_part(board: tuple[str, ...], runouts: int, part: int, parts: int):
    from solver.bot import compute_full_equity_part

    return compute_full_equity_part(board, runouts, part, parts)


def start(workers: int | None = None) -> None:
    """Start the helpers in the background (no-op when already started or off)."""
    global _POOL, _WORKERS
    workers = configured_workers() if workers is None else workers
    with _LOCK:
        if _POOL is not None or workers <= 0:
            return
        pool = _POOL = ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"))
        _WORKERS = workers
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
    from solver.bot import _EQUITY_CACHE, compute_full_equity, full_equity_from_parts

    boards = [board for board in map(tuple, boards) if not _EQUITY_CACHE.has((board, runouts))]
    started = 0
    for board in boards:
        key = (board, runouts)
        # Split only a lone turn board, so no helper waits behind another board.
        parts = min(2, _WORKERS) if len(board) == 4 and len(boards) == 1 else 1
        with _LOCK:
            pool = _POOL
            if pool is None:
                return started
            futures = []
            try:
                if parts == 1:
                    futures.append(pool.submit(_compute, board, runouts))
                else:
                    futures.extend(pool.submit(_compute_part, board, runouts, part, parts) for part in range(parts))
            except RuntimeError:  # a broken or stopped pool
                for future in futures:
                    future.cancel()
                return started

        def result(futures=futures, board=board):
            try:
                if len(futures) == 1:
                    return futures[0].result()
                pieces = [future.result() for future in futures]
                if any(piece is None for piece in pieces):
                    return compute_full_equity(board, runouts)
                return full_equity_from_parts(board, pieces)
            except Exception:
                return compute_full_equity(board, runouts)

        started += _EQUITY_CACHE.start(key, result)
    return started
