"""Time multiway arms A and D on the stock typical and 32-action cohorts, plus 7 and 8 opponents.

Copy of dec19-multiway-timing.py (December 19), with arms A and D only. The December 19
request sequence (2, 3, 5, then 4 and 6 opponents) is yielded first and unchanged. After
it come 7- and 8-opponent cohorts, built from the same 3-opponent payloads:

- typical histories: on each street, seat s (4..n) copies the action of seat ((s - 4) mod 3) + 1.
  For 4, 5 and 6 opponents this is exactly December 19's rule ("copy the first n - 3 actions
  of each street to seats 4..n"); it is extended so that seats 7 and 8 also act;
- long histories: the 32 actions are reassigned round-robin over n seats, as before.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
import importlib.util
import json
import math
import os
from pathlib import Path
from statistics import median
from time import perf_counter

ARMS = {"A": ("0", "0"), "D": ("1", "1")}


def load_fixtures(repo):
    path = repo / "autopilot" / "overnight" / "time_coach_multiway.py"
    spec = importlib.util.spec_from_file_location("stock_multiway_timing", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def extend(payload, opponents, max_history):
    """Build an n-opponent payload from a 3-opponent one."""
    if max_history:
        extended = [{**action, "seat": index % opponents + 1}
                    for index, action in enumerate(payload["actions"])]
    else:
        extended = []
        for street in ("preflop", "flop", "turn", "river"):
            actions = [action for action in payload["actions"] if action["street"] == street]
            extended.extend(actions)
            if actions:
                extended.extend({**actions[(seat - 4) % len(actions)], "seat": seat}
                                for seat in range(4, opponents + 1))
    return {**payload, "opponents": opponents, "actions": extended}


def cohorts(fixtures, max_history):
    original = fixtures.long_histories if max_history else fixtures.requests
    three = []
    for key, payload in original():
        yield key, payload
        if key[0] != 3:
            continue
        three.append((key, payload))
        yield (5, key[1], key[2]), extend(payload, 5, max_history)
    for opponents in (4, 6, 7, 8):
        for key, payload in three:
            yield (opponents, key[1], key[2]), extend(payload, opponents, max_history)


def timing_summary(values):
    ordered = sorted(values)
    return {"requests": len(ordered), "median_ms": round(median(ordered), 2),
            "p95_ms": round(ordered[math.ceil(.95 * len(ordered)) - 1], 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--arm", required=True, choices=ARMS)
    parser.add_argument("--max-history", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--db", required=True, type=Path)
    args = parser.parse_args()

    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = "1"
    os.environ["POKER_COACH_MULTIWAY_RANGES"], os.environ["POKER_COACH_MULTIWAY_IMPLICIT"] = ARMS[args.arm]
    os.environ["POKER_COACH_WARMUP"] = "0"
    os.environ["COACH_DB_PATH"] = str(args.db)
    fixtures = load_fixtures(args.repo)
    from fastapi.testclient import TestClient
    from main import app

    endpoint = "/api/coach/multiway"
    actions_enabled, implicit = (flag == "1" for flag in ARMS[args.arm])
    timings = defaultdict(list)
    rejected = []
    print(f"start {datetime.now().astimezone().isoformat()} arm={args.arm} max_history={args.max_history}", flush=True)
    with TestClient(app) as client:
        settings = client.get(endpoint + "/settings").json()
        assert settings["opponent_actions"] == actions_enabled
        assert settings.get("implicit_range", False) == implicit
        for (opponents, street, index), source in cohorts(fixtures, args.max_history):
            payload = dict(source)
            if not actions_enabled:
                payload.pop("actions")
            start = perf_counter()
            response = client.post(endpoint, json=payload)
            elapsed = (perf_counter() - start) * 1000
            if args.max_history and response.status_code == 422:
                rejected.append({"opponents": opponents, "street": street, "index": index,
                                 "ms": round(elapsed, 2), "detail": response.json()["detail"]})
                continue
            response.raise_for_status()
            summaries = response.json().get("opponent_ranges", ())
            expected = opponents if actions_enabled or (implicit and payload["board"]) else 0
            assert len(summaries) == expected
            timings[opponents, street].append(elapsed)
            timings[opponents, "all"].append(elapsed)
            if index == (15 if args.max_history else 7):
                print(f"progress arm={args.arm} opponents={opponents} street={street}", flush=True)
        if args.max_history:
            oversized = {**source, "actions": [*source["actions"], source["actions"][-1]]}
            assert client.post(endpoint, json=oversized).status_code == 422

    results = {f"{count}/{street}": timing_summary(samples)
               for (count, street), samples in timings.items()}
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump({"arm": args.arm, "max_history": args.max_history,
                   "results": results, "rejected": rejected}, handle, indent=2)
        handle.write("\n")
    print(json.dumps({key: result for key, result in results.items() if key.endswith("/all")}), flush=True)
    print(f"exit {datetime.now().astimezone().isoformat()} code=0", flush=True)


if __name__ == "__main__":
    main()
