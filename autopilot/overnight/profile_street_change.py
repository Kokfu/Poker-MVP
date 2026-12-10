"""Profile the first hero decision after a new turn or river card, in hand order.

For each sampled turn or river reference spot, the hand is entered as a
player would enter it: every earlier hero decision is requested first
(unprofiled, memory caches and the disk cache kept within the hand), then
the first hero decision after the new card is timed under the component
clock (and cProfile unless --no-cprofile). Every hand starts with empty
memory caches and a deleted disk cache. The board equity helpers start as
in the server unless POKER_COACH_EQUITY_WORKERS=0.

Components (nested work charged once): CFR, locks (tree_locks and the
fits), tree (StreetTree construction), locked preflop policy (inclusive),
equity, profile build (inclusive), replay, disk cache, explanation, other.

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/profile_street_change.py --scratch %TEMP%/x --per-street 12
"""

import argparse
from collections import defaultdict
from contextlib import ExitStack
import cProfile
import json
import os
from pathlib import Path
import pstats
from random import Random
import sys
from time import perf_counter, sleep
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from profile_coach_components import Clock  # noqa: E402

BOARD = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}


def hero_decisions(payload, request_type, replay):
    """Every hero decision of the hand up to and including ``payload``, in order, board trimmed."""
    requests = []
    for count in range(len(payload["actions"]) + 1):
        prefix = {**payload, "actions": payload["actions"][:count]}
        status, result, _ = replay(request_type(**prefix).to_spot())
        if status == "hero_to_act":
            street = result["state"]["street"]
            requests.append((street, {**prefix, "board": payload["board"][:BOARD[street]]}))
    return requests


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--per-street", type=int, default=12)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--no-cprofile", action="store_true")
    args = parser.parse_args()
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    from coach.profile_cold import clear_cold_caches, scratch_coach
    from coach.reference_spots import REFERENCE
    from coach.service import _replay
    from main import CoachAdviseRequest, coach_advise
    from solver import bot, cfr, preflop, tree
    from coach import equity_pool, explain, service, solve_disk
    from coach.store import solve_cache_path

    args.scratch.mkdir(parents=True, exist_ok=True)
    fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
    rng = Random(20261210)
    hands = []
    for street in ("turn", "river"):
        # Spots that reach the street with at least one hero decision on it.
        pool = [s for s in fixture["spots"] if s["id"].startswith(("turn-", "river-"))
                and len(s["request"]["board"]) >= BOARD[street]]
        found = []
        for spot in rng.sample(pool, len(pool)):
            decisions = hero_decisions(spot["request"], CoachAdviseRequest, _replay)
            first = next((i for i, (name, _) in enumerate(decisions) if name == street), None)
            if first is not None:
                found.append((street, spot["id"], decisions[:first], decisions[first][1]))
            if len(found) == args.per_street:
                break
        hands.extend(found)
    clock = Clock()
    targets = {
        "equity matrices": [(bot, "_full_equity", False)],
        "CFR": [(cfr.RangeSolver, "__init__", False), (cfr.RangeSolver, "solve", False),
                (cfr.RangeSolver, "action_values", False)],
        "locks": [(bot, "tree_locks", False), (cfr, "group_target", False), (cfr, "fit_frequencies", False),
                  *([(cfr, "fit_frequencies_many", False)] if hasattr(cfr, "fit_frequencies_many") else [])],
        "tree": [(tree.StreetTree, "__init__", False)],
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
    equity_pool.start()
    deadline = perf_counter() + 120
    while equity_pool.configured_workers() and not equity_pool.ready() and perf_counter() < deadline:
        sleep(0.05)
    profiler = cProfile.Profile()
    rows = []
    by_street = defaultdict(lambda: defaultdict(float))
    totals = defaultdict(float)  # target requests only (the clock also runs during earlier ones)
    with ExitStack() as stack:
        database = scratch_coach(stack, fixture, args.scratch, use_disk=True)
        for category, functions in targets.items():
            for owner, name, inclusive in functions:
                stack.enter_context(patch.object(owner, name, clock.wrap(category, getattr(owner, name), inclusive)))
        for street, spot_id, earlier, target in hands:
            clear_cold_caches()
            solve_disk.flush()
            solve_cache_path(database).unlink(missing_ok=True)
            for _, body in earlier:
                coach_advise(CoachAdviseRequest(**body))
            solve_disk.flush()
            before = dict(clock.seconds)
            request = CoachAdviseRequest(**target)
            start = perf_counter()
            coach_advise(request) if args.no_cprofile else profiler.runcall(coach_advise, request)
            elapsed = perf_counter() - start
            parts = {name: clock.seconds[name] - before.get(name, 0.0) for name in targets}
            for name, value in parts.items():
                by_street[street][name] += value
                totals[name] += value
            by_street[street]["wall"] += elapsed
            rows.append({"id": spot_id, "street": street, "earlier": len(earlier), "seconds": round(elapsed, 4),
                         "parts": {name: round(value, 4) for name, value in parts.items()}})
    equity_pool.stop()
    wall = sum(row["seconds"] for row in rows)

    def shares(seconds, total):
        result = {name: round(100 * seconds[name] / total, 2) for name in targets}
        result["other"] = round(100 - sum(result.values()), 2)
        return result

    entries = []
    if not args.no_cprofile:
        entries = sorted(pstats.Stats(profiler).stats.items(), key=lambda entry: entry[1][2], reverse=True)
    report = {
        "spots": rows,
        "wall_seconds": round(wall, 3),
        "share_percent": shares(totals, wall),
        "share_percent_by_street": {s: {**shares(v, v["wall"]), "wall_seconds": round(v["wall"], 3)}
                                    for s, v in by_street.items()},
        "top_self": [
            {"file": Path(filename).name, "line": line, "function": function,
             "self_seconds": round(own, 3), "cumulative_seconds": round(cumulative, 3), "calls": calls}
            for (filename, line, function), (_, calls, own, cumulative, _) in entries[:25]
        ],
    }
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(json.dumps({"wall_seconds": report["wall_seconds"], "by_street": report["share_percent_by_street"]}, indent=2))


if __name__ == "__main__":
    main()
