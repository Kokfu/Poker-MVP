"""Profile direct cold Coach advice against synthetic reference requests."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import ExitStack, contextmanager, nullcontext
import cProfile
from functools import wraps
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import ceil
import os
from pathlib import Path
import pstats
from random import Random
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from .reference_spots import REFERENCE, fingerprint


def sampled_spots(fixture, streets, per_street):
    rng = Random(20261201)
    return [
        (street, spot)
        for street in streets
        for spot in rng.sample([spot for spot in fixture["spots"] if spot["id"].startswith(street + "-")],
                               per_street)
    ]


class ComponentClock:
    def __init__(self):
        self.seconds = defaultdict(float)
        self.nested = []

    def wrap(self, category, target):
        @wraps(target)
        def measured(*args, **kwargs):
            start = perf_counter()
            self.nested.append(0.0)
            try:
                return target(*args, **kwargs)
            finally:
                elapsed = perf_counter() - start
                self.seconds[category] += elapsed - self.nested.pop()
                if self.nested:
                    self.nested[-1] += elapsed
        return measured


def clear_cold_caches():
    from solver import bot
    from . import solve_disk
    from .advisor import _SOLVES
    from .service import _PROFILES

    if hasattr(solve_disk, "flush"):
        solve_disk.flush()  # earlier requests' cache writes land before the caller deletes the cache
    _SOLVES.clear()
    bot._EQUITY_CACHE.clear()
    bot._PREFLOP_CACHE.clear()
    _PROFILES.clear()


def scratch_coach(stack, fixture, directory, *, use_disk=False):
    from .store import HandStore

    scratch = stack.enter_context(TemporaryDirectory(prefix="coach-cold-", dir=directory))
    from . import solve_disk

    stack.callback(solve_disk.flush)  # pending cache writes finish before the folder is removed
    database = Path(scratch) / "coach.sqlite"
    stack.enter_context(patch.dict(os.environ, {
        "COACH_DB_PATH": str(database), "POKER_COACH_WARMUP": "0",
        "POKER_COACH_RIVER_SHADOW": "0", "POKER_COACH_PERSISTENT_RANGES": "0",
        "POKER_COACH_SOLVE_CACHE": "1", "POKER_COACH_SOLVE_DISK_CACHE": "1" if use_disk else "0",
    }))
    store = HandStore(database)
    for opponent, hands in fixture["histories"].items():
        for hand in hands:
            store.add(opponent, hand)
    return database


def profile_cold(fixture, directory, *, per_street=12):
    from main import CoachAdviseRequest, coach_advise
    from solver import bot, cfr, preflop
    from . import explain, service

    clock = ComponentClock()
    profiler = cProfile.Profile()
    targets = {
        "equity": [(bot, "_full_equity")],
        "CFR": [(cfr.RangeSolver, "__init__"), (cfr.RangeSolver, "solve")],
        "locks": [(bot, "tree_locks"), (cfr, "group_target"), (cfr, "fit_frequencies")],
        "replay": [(bot, "replay_hand"), (service, "_replay")],
        "explanation": [(bot.SolverBot, "_postflop_advice"), (explain, "build"), (explain, "concretize")],
    }
    # Load static chart assets once. Each request still clears computed results.
    preflop.load_charts()
    preflop.load_class_equity()
    rows = []
    with ExitStack() as stack:
        scratch_coach(stack, fixture, directory)
        for category, functions in targets.items():
            for owner, name in functions:
                stack.enter_context(patch.object(owner, name, clock.wrap(category, getattr(owner, name))))
        for street, spot in sampled_spots(fixture, ("turn", "river"), per_street):
            clear_cold_caches()
            request = CoachAdviseRequest(**spot["request"])
            start = perf_counter()
            result = profiler.runcall(coach_advise, request)
            elapsed = perf_counter() - start
            if fingerprint(result) != spot["expected"]:
                raise ValueError(f"reference fingerprint differs for {spot['id']}")
            rows.append({"id": spot["id"], "street": street, "seconds": elapsed})
    wall = sum(row["seconds"] for row in rows)
    statistics = pstats.Stats(profiler)
    entries = sorted(statistics.stats.items(), key=lambda entry: entry[1][3], reverse=True)
    entries = [(key, values) for key, values in entries if Path(key[0]).name != Path(__file__).name]
    return {
        "spots": rows,
        "wall_seconds": wall,
        "share_percent": {
            **{category: 100 * clock.seconds[category] / wall for category in targets},
            "other": 100 * (1 - sum(clock.seconds.values()) / wall),
        },
        "top_cumulative": [
            {"file": Path(filename).name, "line": line, "function": function,
             "cumulative_seconds": cumulative, "self_seconds": own, "calls": calls}
            for (filename, line, function), (_, calls, own, cumulative, _) in entries[:15]
        ],
    }


def summarize_timings(rows, arms, streets):
    result = {}
    for street in streets:
        group = [row["milliseconds"] for row in rows if row["street"] == street]
        result[street] = {}
        for arm in arms:
            durations = sorted(row[arm] for row in group)
            result[street][arm] = {
                "median_ms": median(durations),
                "p95_ms": durations[ceil(.95 * len(durations)) - 1],
                "median_speedup_percent": 100 * (1 - median(row[arm] / row["before"] for row in group)),
            }
    return result


def benchmark_cold(fixture, directory, variants, *, per_street=12, streets=("turn", "river"), use_disk=True):
    """Time paired requests with a random order of variants on each spot."""
    from main import CoachAdviseRequest, coach_advise
    from solver import preflop
    from .store import solve_cache_path

    preflop.load_charts()
    preflop.load_class_equity()
    if use_disk:
        from .solve_disk import _runtime_revision, _solver_revision

        _runtime_revision()
        _solver_revision()
    rng = Random(91002)
    spots = sampled_spots(fixture, streets, per_street)
    rng.shuffle(spots)
    rows = []
    with ExitStack() as stack:
        database = scratch_coach(stack, fixture, directory, use_disk=use_disk)
        for street, spot in spots:
            request = CoachAdviseRequest(**spot["request"])
            order = list(variants)
            rng.shuffle(order)
            durations = {}
            for name in order:
                clear_cold_caches()
                if use_disk:
                    solve_cache_path(database).unlink(missing_ok=True)
                with variants[name]():
                    start = perf_counter()
                    result = coach_advise(request)
                    durations[name] = 1_000 * (perf_counter() - start)
                if fingerprint(result) != spot["expected"]:
                    raise ValueError(f"{name} fingerprint differs for {spot['id']}")
            rows.append({"id": spot["id"], "street": street, "milliseconds": durations, "order": order})
    return {"rows": rows, "by_street": summarize_timings(rows, variants, streets), "disk_cache": use_disk}


def _baseline_module(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def benchmark_baseline(fixture, directory, cfr_path, disk_path, *, per_street=12, cache_control=False):
    """Compare current advice with the previous solver and disk write routines."""
    from solver.cfr import RangeSolver
    from . import solve_disk

    baseline_cfr = _baseline_module("solver._timing_baseline", cfr_path)
    baseline_disk = _baseline_module("coach._timing_baseline", disk_path)
    baseline_disk._solver_revision()
    baseline_disk._runtime_revision()

    def old_solver():
        return patch.multiple(
            RangeSolver, __init__=baseline_cfr.RangeSolver.__init__, policy=baseline_cfr.RangeSolver.policy,
        )

    @contextmanager
    def before():
        with ExitStack() as stack:
            stack.enter_context(old_solver())
            stack.enter_context(patch.multiple(
                solve_disk, load_or_compute=baseline_disk.load_or_compute,
                load_preflop_policy=baseline_disk.load_preflop_policy,
            ))
            yield

    streets = ("turn", "river", "preflop", "flop")
    variants = {"before": before, "after": nullcontext}
    if cache_control:
        variants["cache_order_only"] = old_solver
    result = benchmark_cold(fixture, directory, variants, per_street=per_street, streets=streets)
    if cache_control:
        result["solver_only_speedup_percent"] = {
            street: 100 * (1 - median(row["milliseconds"]["after"] / row["milliseconds"]["cache_order_only"]
                                      for row in result["rows"] if row["street"] == street))
            for street in streets
        }
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--per-street", type=int, default=12, choices=range(1, 49), metavar="1..48")
    parser.add_argument("--before", nargs=2, type=Path, metavar=("CFR_PY", "SOLVE_DISK_PY"),
                        help="compare all streets with these local baseline source snapshots")
    parser.add_argument("--cache-control", action="store_true",
                        help="also time the old solver with the current cache write order")
    args = parser.parse_args()
    if args.cache_control and not args.before:
        parser.error("--cache-control requires --before")
    fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
    if args.before:
        report = benchmark_baseline(fixture, args.scratch, *args.before,
                                    per_street=args.per_street, cache_control=args.cache_control)
    else:
        report = profile_cold(fixture, args.scratch, per_street=args.per_street)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
