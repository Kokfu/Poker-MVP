"""Board equity matrices built in helper processes equal the request thread's."""

from concurrent.futures import Future
import time

import numpy as np
import pytest

from coach import equity_pool
from solver import bot


def _started(monkeypatch, workers):
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    equity_pool.start(workers)
    deadline = time.monotonic() + 120
    while not equity_pool.ready() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert equity_pool.ready()


@pytest.fixture
def helpers(monkeypatch):
    _started(monkeypatch, 1)
    yield
    equity_pool.stop()


@pytest.fixture
def two_helpers(monkeypatch):
    _started(monkeypatch, 2)
    yield
    equity_pool.stop()


def _identical(left, right):
    for a, b in zip(left, right, strict=True):
        assert a.dtype == b.dtype and a.shape == b.shape and a.flags.c_contiguous == b.flags.c_contiguous
        assert a.tobytes() == b.tobytes()


def _recording(monkeypatch):
    submitted = []
    submit = equity_pool._POOL.submit

    def record(function, *args):
        submitted.append(function.__name__)
        return submit(function, *args)

    monkeypatch.setattr(equity_pool._POOL, "submit", record)
    return submitted


@pytest.mark.parametrize("board", [("Ah", "7c", "2d", "Ks"), ("9h", "8h", "7d", "7c")])
def test_a_lone_turn_board_is_split_over_two_helpers(two_helpers, monkeypatch, board):
    bot._EQUITY_CACHE.clear()
    runouts = bot.SolverBot.flop_runouts
    submitted = _recording(monkeypatch)
    assert equity_pool.prefetch([board[:3], board], runouts) == 2  # flop and turn both new: one helper each
    assert submitted == ["_compute", "_compute"]
    _identical(bot._full_equity(board, runouts), bot.compute_full_equity(board, runouts))
    bot._EQUITY_CACHE.clear()
    submitted.clear()
    bot._full_equity(board[:3], runouts)  # the flop is cached, as on a new turn card
    assert equity_pool.prefetch([board[:3], board, (*board, "2s")], runouts) == 2  # turn and river: not split
    assert submitted == ["_compute", "_compute"]
    bot._full_equity(board, runouts)  # collect the started matrices before clearing
    bot._full_equity((*board, "2s"), runouts)
    bot._EQUITY_CACHE.clear()
    submitted.clear()
    bot._full_equity(board[:3], runouts)
    assert equity_pool.prefetch([board[:3], board], runouts) == 1
    assert submitted == ["_compute_part", "_compute_part"]
    _identical(bot._full_equity(board, runouts), bot.compute_full_equity(board, runouts))


def test_a_failed_part_falls_back_to_the_request_thread(two_helpers, monkeypatch):
    bot._EQUITY_CACHE.clear()
    board = ("Qc", "Jd", "4s", "4h")
    submit = equity_pool._POOL.submit
    calls = []

    def second_fails(function, *args):
        calls.append(function.__name__)
        if len(calls) == 2:
            future = Future()
            future.set_exception(RuntimeError("helper failed"))
            return future
        return submit(function, *args)

    monkeypatch.setattr(equity_pool._POOL, "submit", second_fails)
    assert equity_pool.prefetch([board], bot.SolverBot.flop_runouts) == 1
    assert calls == ["_compute_part", "_compute_part"]
    _identical(bot._full_equity(board, bot.SolverBot.flop_runouts),
               bot.compute_full_equity(board, bot.SolverBot.flop_runouts))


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
