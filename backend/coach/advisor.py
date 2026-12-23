"""Reuse exact postflop solves across Coach requests for the same hand."""
from contextlib import contextmanager

from solver.bot import AdaptiveSolverBot, StreetSolve
from solver.exact_cache import ExactCache
from solver.exploit import locks_key
from . import presolve
from .speculation import StaleSpeculation
from .store import solve_cache_revision


# One hand's streets plus an off-tree re-solve, with and without reads: the Coach shows both.
_SOLVES = ExactCache[StreetSolve](8)
_CAPTURE: list | None = None  # set only inside a presolve worker


@contextmanager
def captured_solves():
    """Collect the street solves this process computes (presolve workers only)."""
    global _CAPTURE
    _CAPTURE = []
    try:
        yield _CAPTURE
    finally:
        _CAPTURE = None


class CoachAdvisor(AdaptiveSolverBot):
    exact_preflop_cache = True

    def __init__(self, *, seed: int, exploit: bool, cache_solves: bool, disk_path=None, cancelled=None,
                 preflop_stop=None):
        super().__init__(seed=seed)
        self.exploit = exploit
        self.pool_streets = exploit
        self.cache_solves = cache_solves
        self.disk_path = disk_path
        # Capture the revision before the service loads any saved opponent hands.
        self.disk_revision = solve_cache_revision(disk_path) if disk_path is not None else None
        self.cancelled = cancelled
        self.preflop_stop = preflop_stop  # background rebuilds only (refresh.py, C2)

    def _check_speculation(self):
        if self.cancelled is not None and self.cancelled():
            raise StaleSpeculation

    def _locked_preflop_policy(self, tree, opponent, locks, class_d, class_w, iterations, stop=None):
        solve = super()._locked_preflop_policy

        def compute():
            # A stopped solve raises SolveStopped here, so nothing is stored on disk.
            arguments = (tree, opponent, locks, class_d, class_w, iterations)
            return solve(*arguments) if stop is None else solve(*arguments, stop)

        if self.disk_path is None or self.capture_river_shadow or self.gated_locks or self.sized_reads:
            return compute()

        from .solve_disk import load_preflop_policy

        nodes = tuple((node.index, node.kind, node.player, tuple(node.actions), tuple(node.children), node.contribution)
                      for node in tree.nodes)
        key = self._solve_cache_key((
            tree.root, nodes, opponent, iterations, self.lock_weighting, locks_key(locks, exact=True),
            tuple((matrix.shape, matrix.dtype.str, matrix.tobytes()) for matrix in (class_d, class_w)),
        ))
        return load_preflop_policy(self.disk_path, key, tree, class_d.shape[0], compute,
                                   revision=self.disk_revision)

    def _preflop_policy(self, depth, opponent, locks):
        # Check before joining an in-flight policy. Cancellation must never
        # reach the shared Future used by a confirmed request.
        self._check_speculation()
        return super()._preflop_policy(depth, opponent, locks)

    def _solve(self, root_state, board, ranges, hero_combo, hero, profile=None, *, working_ids=None):
        self._check_speculation()
        # Persistent-range research supplies its own projection of working IDs.
        if not self.cache_solves or self.capture_river_shadow or working_ids is not None:
            return super()._solve(root_state, board, ranges, hero_combo, hero, profile, working_ids=working_ids)

        # A solve depends on the exact start state, both ranges and the opponent
        # reads that feed postflop locks. It never uses the sampling RNG.
        reads = None if profile is None else (
            tuple((street, tuple(sorted(stats.items()))) for street, stats in sorted(profile.street_statistics.items())),
            tuple(sorted(self._strength_correlation().items())),
        )
        key = self._solve_cache_key((
            root_state, tuple(board), hero_combo, hero, reads,
            tuple((weights.dtype.str, weights.tobytes()) for weights in ranges),
            self.iterations[root_state.street], self.pool_streets, self.lock_weighting,
            self.postflop_menu, self.flop_runouts, self.prune, self.explain_ev,
        ))
        solve_street = super()._solve
        # StreetSolve's policy and EV data are read-only after solving. Compute
        # misses outside the lock so one hand cannot stall unrelated cache hits.
        def compute():
            solve = solve_street(root_state, board, ranges, hero_combo, hero, profile)
            if (_CAPTURE is not None and solve.solver is not None and solve.unlocked_average is None
                    and solve.sized_info is None):
                _CAPTURE.append((key, solve))
            return solve

        plain = self.explain_ev and not self.gated_locks and not self.sized_reads

        def presolved():
            # A presolve worker returns the payload the disk cache would hold
            # for this exact key; unpacked, it is the same as a disk hit.
            row = presolve.take(key) if plain else None
            if row is None:
                return None
            from .solve_disk import unpack_row

            return unpack_row(row, root_state, self.postflop_menu, ranges)

        if self.disk_path is None or not plain:
            return _SOLVES.get_or_compute(key, lambda: presolved() or compute())
        from .solve_disk import load_or_compute

        return _SOLVES.get_or_compute(key, lambda: presolved() or load_or_compute(
            self.disk_path, key, root_state, self.postflop_menu, ranges, compute,
            revision=self.disk_revision,
        ))
