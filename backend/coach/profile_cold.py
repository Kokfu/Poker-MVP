"""Profile direct cold Coach advice against synthetic reference requests."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import ExitStack
import cProfile
from functools import wraps
import json
import os
from pathlib import Path
import pstats
from random import Random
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
    from .advisor import _SOLVES
    from .service import _PROFILES

    _SOLVES.clear()
    bot._EQUITY_CACHE.clear()
    bot._PREFLOP_CACHE.clear()
    _PROFILES.clear()


def scratch_coach(stack, fixture, directory, *, use_disk=False):
    from .store import HandStore

    scratch = stack.enter_context(TemporaryDirectory(prefix="coach-cold-", dir=directory))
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


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--per-street", type=int, default=12, choices=range(1, 49), metavar="1..48")
    args = parser.parse_args()
    fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
    print(json.dumps(profile_cold(fixture, args.scratch, per_street=args.per_street), indent=2))


if __name__ == "__main__":
    main()
