"""The higher-rank equity tally equals the signed block tally byte for byte."""

import random

import numpy as np
import pytest

from solver import equity
from solver.combos import CARDS, COMBO_COUNT, card_mask
from solver.equity import equity_matrix, symmetric_equity_from_parts, symmetric_tally_part


def _block_tally(monkeypatch, *args):
    """The previous signed block tally (still used from 256 runouts on)."""
    with monkeypatch.context() as patched:
        patched.setattr(equity, "_uses_higher_counts", lambda rows, cols, boards: False)
        return equity_matrix(*args)


def _same(left, right):
    for a, b in zip(left, right, strict=True):
        assert a.dtype == b.dtype and a.shape == b.shape and a.flags.c_contiguous == b.flags.c_contiguous
        assert a.tobytes() == b.tobytes()


def _cases():
    rng = random.Random(20261210)
    cases = []
    for index in range(18):
        size = (3, 4, 5)[index % 3]
        board = rng.sample(CARDS, size)
        live = np.flatnonzero(~card_mask(tuple(board)))
        kind = index // 3 % 3
        if kind == 0:
            combos = live  # the bots' full live range
        elif kind == 1:
            combos = np.array(sorted(rng.sample(range(COMBO_COUNT), rng.randint(97, 400))))  # some hit the board
        else:
            combos = np.array(rng.sample(list(live), rng.randint(97, 300)))  # unsorted combo order
        samples = None if size > 3 else 30
        if index in (4, 10):
            samples = 20  # a sampled turn
        cases.append((board, combos, samples))
    return cases


@pytest.mark.parametrize("board, combos, samples", _cases())
def test_higher_counts_equal_the_block_tally(monkeypatch, board, combos, samples):
    expected = _block_tally(monkeypatch, board, combos, combos, samples)
    _same(equity_matrix(board, combos, combos, samples), expected)


@pytest.mark.parametrize("board, combos, samples", _cases()[::3])
@pytest.mark.parametrize("parts", [1, 2, 3])
def test_split_runouts_give_the_same_matrix(monkeypatch, board, combos, samples, parts):
    pieces = [symmetric_tally_part(board, combos, samples, part, parts) for part in range(parts)]
    _same(symmetric_equity_from_parts(board, combos, pieces), _block_tally(monkeypatch, board, combos, combos, samples))


def test_other_shapes_keep_the_block_tally():
    board = ["As", "Kd", "7c", "2h"]
    small = np.arange(0, 1326, 15)[:96]
    assert symmetric_tally_part(board, small, None, 0, 1) is None  # 96 combos or fewer
    assert symmetric_tally_part(["As", "Kd"], np.arange(200), 300, 0, 1) is None  # 256 runouts or more
    assert not equity._uses_higher_counts(np.arange(200), np.arange(1, 201), 48)
