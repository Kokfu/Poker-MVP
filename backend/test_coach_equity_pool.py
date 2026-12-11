"""Board equity matrices built in helper processes equal the request thread's."""

from concurrent.futures import Future
import time

import numpy as np
import pytest

from coach import equity_pool
from solver import bot


@pytest.fixture
def helpers(monkeypatch):
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    equity_pool.start(1)
    deadline = time.monotonic() + 120
    while not equity_pool.ready() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert equity_pool.ready()
    yield
    equity_pool.stop()


@pytest.mark.parametrize("board", [("Ah", "7c", "2d"), ("Ah", "7c", "2d", "Ks"), ("Ah", "7c", "2d", "Ks", "3h")])
def test_helper_matrices_are_identical(helpers, board):
    bot._EQUITY_CACHE.clear()
    assert equity_pool.prefetch([board], bot.SolverBot.flop_runouts) == 1
    assert equity_pool.prefetch([board], bot.SolverBot.flop_runouts) == 0  # already pending or cached
    from_helper = bot._full_equity(board, bot.SolverBot.flop_runouts)
    local = bot.compute_full_equity(board, bot.SolverBot.flop_runouts)
    for left, right in zip(from_helper, local, strict=True):
        assert left.dtype == right.dtype and left.flags.c_contiguous == right.flags.c_contiguous
        assert left.tobytes() == right.tobytes()


def test_failed_helper_falls_back_to_the_request_thread(helpers, monkeypatch):
    bot._EQUITY_CACHE.clear()
    board = ("Qc", "Jd", "4s")

    def broken(*args):
        future = Future()
        future.set_exception(RuntimeError("helper failed"))
        return future

    monkeypatch.setattr(equity_pool._POOL, "submit", broken)
    assert equity_pool.prefetch([board], bot.SolverBot.flop_runouts) == 1
    live, d, compat = bot._full_equity(board, bot.SolverBot.flop_runouts)
    expected = bot.compute_full_equity(board, bot.SolverBot.flop_runouts)
    assert np.array_equal(live, expected[0]) and d.tobytes() == expected[1].tobytes()
    assert np.array_equal(compat, expected[2])


def test_off_and_not_ready_do_nothing(monkeypatch):
    equity_pool.stop()
    assert equity_pool.prefetch([("Ah", "7c", "2d")], 30) == 0
    monkeypatch.setenv("POKER_COACH_EQUITY_WORKERS", "0")
    assert equity_pool.configured_workers() == 0
    equity_pool.start()
    assert not equity_pool.ready()
