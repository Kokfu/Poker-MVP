"""Break cold Coach advice into components under cProfile.

Each request starts with empty solve, equity, locked-preflop and profile
caches and, with --disk, a deleted disk cache. Static chart assets are loaded once. Component
timers charge nested work once. "Preflop policy" and "profile build" are
inclusive: the CFR, lock and replay work inside them stays in them.

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/profile_coach_components.py --scratch %TEMP%/x --per-street 12
"""

import argparse
from collections import defaultdict
from contextlib import ExitStack
import cProfile
from functools import wraps
import json
import os
from pathlib import Path
import pstats
from random import Random
import sys
from time import perf_counter
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[2] / "backend"


class Clock:
    def __init__(self):
        self.seconds = defaultdict(float)
        self.nested = []
        self.inclusive = 0

    def wrap(self, category, target, inclusive=False):
        @wraps(target)
        def measured(*args, **kwargs):
            if self.inclusive:
                return target(*args, **kwargs)
            start = perf_counter()
            self.nested.append(0.0)
            self.inclusive += inclusive
            try:
                return target(*args, **kwargs)
            finally:
                self.inclusive -= inclusive
                elapsed = perf_counter() - start
                self.seconds[category] += elapsed - self.nested.pop()
                if self.nested:
                    self.nested[-1] += elapsed
        return measured


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--per-street", type=int, default=12)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--disk", action="store_true", help="keep the disk cache on (deleted before each request)")
    parser.add_argument("--no-cprofile", action="store_true", help="component timers only (no cProfile overhead)")
    args = parser.parse_args()
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    from coach.profile_cold import clear_cold_caches, scratch_coach
    from coach.reference_spots import REFERENCE, fingerprint
    from main import CoachAdviseRequest, coach_advise
    from solver import bot, cfr, preflop
    from coach import explain, service, solve_disk
    from coach.store import solve_cache_path

    args.scratch.mkdir(parents=True, exist_ok=True)
    fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
    rng = Random(20261208)
    spots = [(street, spot) for street in ("flop", "turn", "river")
             for spot in rng.sample([s for s in fixture["spots"] if s["id"].startswith(street + "-")], args.per_street)]
    clock = Clock()
    targets = {
        "equity matrices": [(bot, "_full_equity", False)],
        "CFR": [(cfr.RangeSolver, "__init__", False), (cfr.RangeSolver, "solve", False),
                (cfr.RangeSolver, "action_values", False)],
        "locks": [(bot, "tree_locks", False), (cfr, "group_target", False), (cfr, "fit_frequencies", False),
                  *([(cfr, "fit_frequencies_many", False)] if hasattr(cfr, "fit_frequencies_many") else [])],
        "replay": [(bot, "replay_hand", False), (service, "_replay", False)],
        "preflop policy": [(bot.SolverBot, "_preflop_policy", True)],
        "profile build": [(service, "profile_for", True)],
        "disk cache": [(solve_disk, "_pack", False), (solve_disk, "_write", False), (solve_disk, "_read", False),
                       (solve_disk, "_key_digest", False)],
        "explanation": [(bot.SolverBot, "_range_report", False), (explain, "build", False),
                        (explain, "concretize", False)],
    }
    preflop.load_charts()
    preflop.load_class_equity()
    solve_disk._runtime_revision()
    solve_disk._solver_revision()
    profiler = cProfile.Profile()
    rows = []
    by_street = defaultdict(lambda: defaultdict(float))
    with ExitStack() as stack:
        database = scratch_coach(stack, fixture, args.scratch, use_disk=args.disk)
        for category, functions in targets.items():
            for owner, name, inclusive in functions:
                stack.enter_context(patch.object(owner, name, clock.wrap(category, getattr(owner, name), inclusive)))
        for street, spot in spots:
            clear_cold_caches()
            solve_cache_path(database).unlink(missing_ok=True)
            before = dict(clock.seconds)
            request = CoachAdviseRequest(**spot["request"])
            start = perf_counter()
            result = coach_advise(request) if args.no_cprofile else profiler.runcall(coach_advise, request)
            elapsed = perf_counter() - start
            if fingerprint(result) != spot["expected"]:
                raise SystemExit(f"reference fingerprint differs for {spot['id']}")
            parts = {name: clock.seconds[name] - before.get(name, 0.0) for name in targets}
            for name, value in parts.items():
                by_street[street][name] += value
            by_street[street]["wall"] += elapsed
            rows.append({"id": spot["id"], "street": street, "seconds": round(elapsed, 4),
                         "opponent": bool(spot["request"].get("opponent")),
                         "parts": {name: round(value, 4) for name, value in parts.items()}})
    wall = sum(row["seconds"] for row in rows)

    def shares(seconds, total):
        result = {name: round(100 * seconds[name] / total, 2) for name in targets}
        result["other"] = round(100 - sum(result.values()), 2)
        return result

    entries = []
    if not args.no_cprofile:
        statistics = pstats.Stats(profiler)
        entries = sorted(statistics.stats.items(), key=lambda entry: entry[1][2], reverse=True)
    report = {
        "spots": rows,
        "wall_seconds": round(wall, 3),
        "share_percent": shares(clock.seconds, wall),
        "share_percent_by_street": {street: {**shares(values, values["wall"]), "wall_seconds": round(values["wall"], 3)}
                                    for street, values in by_street.items()},
        "top_self": [
            {"file": Path(filename).name, "line": line, "function": function,
             "self_seconds": round(own, 3), "cumulative_seconds": round(cumulative, 3), "calls": calls}
            for (filename, line, function), (_, calls, own, cumulative, _) in entries[:25]
        ],
    }
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(json.dumps({"wall_seconds": report["wall_seconds"], "share_percent": report["share_percent"],
                      "by_street": report["share_percent_by_street"]}, indent=2))


if __name__ == "__main__":
    main()
