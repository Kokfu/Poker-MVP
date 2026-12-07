"""Measure a cache revision read while another thread packs a cold solve."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from . import solve_disk
from .profile_cold import _baseline_module
from .store import solve_cache_revision


def synthetic_solve():
    combos = (np.arange(1000), np.arange(950))
    win = np.zeros((len(combos[0]), len(combos[1])), dtype=np.float32)
    compat = np.ones_like(win, dtype=bool)
    policies = {index: np.full((3, len(combos[index % 2])), 1 / 3) for index in range(40)}
    return SimpleNamespace(
        combos=combos, average=policies, solver=SimpleNamespace(win=(win,), compat=(compat,)),
        unlocked_average=None, sized_info=None, locked_nodes=1, candidate_locks=1, seconds=0.0,
    )


def revision_during_pack(worker, module, cache, solve):
    ready, release = Event(), Event()
    base_pack = module._pack
    pack_time = []

    def gated_pack(value):
        ready.set()
        if not release.wait(timeout=10):
            raise TimeoutError("revision reader did not start")
        start = perf_counter()
        payload = base_pack(value)
        pack_time.append(1_000 * (perf_counter() - start))
        return payload

    with patch.object(module, "_pack", gated_pack):
        future = worker.submit(module.load_or_compute, cache, ("pack-probe",), None, None, None, lambda: solve)
        try:
            if not ready.wait(timeout=10):
                raise TimeoutError("writer did not enter packing")
            start = perf_counter()
            release.set()
            revision = solve_cache_revision(cache)
            elapsed = 1_000 * (perf_counter() - start)
        finally:
            release.set()
        result = future.result(timeout=10)
        if hasattr(module, "flush"):
            module.flush()
        if result is not solve or revision != 0 or not cache.is_file():
            raise ValueError("scratch writer did not publish its solve")
    return {"revision_read_ms": elapsed, "pack_ms": pack_time[0]}


def p95(values):
    return sorted(values)[ceil(.95 * len(values)) - 1]


def run(baseline, scratch, trials):
    solve = synthetic_solve()
    modules = {"before": baseline, "after": solve_disk}
    rng = Random(20261201)
    rows = []
    with TemporaryDirectory(dir=scratch, prefix="cache-contention-") as directory:
        with ThreadPoolExecutor(max_workers=1) as worker:
            for index in range(trials):
                order = list(modules)
                rng.shuffle(order)
                results = {}
                for arm in order:
                    cache = Path(directory) / f"{index:02d}-{arm}.sqlite"
                    results[arm] = revision_during_pack(worker, modules[arm], cache, solve)
                rows.append({"order": order, "measurements": results})
    summary = {}
    for arm in modules:
        waits = [row["measurements"][arm]["revision_read_ms"] for row in rows]
        packs = [row["measurements"][arm]["pack_ms"] for row in rows]
        summary[arm] = {"median_revision_ms": median(waits), "p95_revision_ms": p95(waits),
                        "median_pack_ms": median(packs)}
    return {"trials": trials, "summary": summary, "rows": rows}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=24)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("trials must be positive")
    baseline = _baseline_module("coach._contention_baseline", args.before)
    print(json.dumps(run(baseline, args.scratch, args.trials), indent=2))


if __name__ == "__main__":
    main()
