"""Measure immediate disk-cached repeats of cold postflop Coach requests."""

from argparse import ArgumentParser
from contextlib import ExitStack
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter
from unittest.mock import patch

from .profile_cold import clear_cold_caches, sampled_spots, scratch_coach
from .reference_spots import REFERENCE, fingerprint
from .store import solve_cache_path


def summarize(rows):
    result = {}
    for street in ("turn", "river"):
        group = [row for row in rows if row["street"] == street]
        if not group:
            continue
        result[street] = {"spots": len(group), "repeats_with_disk_hits": sum(row["disk_hits"] > 0 for row in group)}
        for arm in ("cold_ms", "repeat_ms"):
            times = sorted(row[arm] for row in group)
            result[street][arm] = {"median": median(times), "p95": times[ceil(.95 * len(times)) - 1]}
    return result


def run(fixture, scratch, per_street):
    from main import CoachAdviseRequest, coach_advise
    from solver import preflop
    from . import solve_disk

    preflop.load_charts()
    preflop.load_class_equity()
    solve_disk._runtime_revision()
    solve_disk._solver_revision()
    spots = sampled_spots(fixture, ("turn", "river"), per_street)
    Random(91002).shuffle(spots)
    base_read = solve_disk._read
    rows = []
    with ExitStack() as stack:
        cache = solve_cache_path(scratch_coach(stack, fixture, scratch, use_disk=True))
        for street, spot in spots:
            solve_disk.flush()
            cache.unlink(missing_ok=True)
            request = CoachAdviseRequest(**spot["request"])
            row = {"street": street, "id": spot["id"], "disk_hits": 0}

            def read(*args, **kwargs):
                solve = base_read(*args, **kwargs)
                if solve is not None:
                    row["disk_hits"] += 1
                return solve

            with patch.object(solve_disk, "_read", read):
                for arm in ("cold_ms", "repeat_ms"):
                    clear_cold_caches()
                    start = perf_counter()
                    response = coach_advise(request)
                    row[arm] = 1_000 * (perf_counter() - start)
                    if fingerprint(response) != spot["expected"]:
                        raise ValueError(f"{arm} fingerprint differs for {spot['id']}")
                    if arm == "cold_ms":
                        row["disk_hits"] = 0
            rows.append(row)
    return {"rows": rows, "by_street": summarize(rows)}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--per-street", type=int, default=12, choices=range(1, 49), metavar="1..48")
    args = parser.parse_args()
    fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
    print(json.dumps(run(fixture, args.scratch, args.per_street), indent=2))


if __name__ == "__main__":
    main()
