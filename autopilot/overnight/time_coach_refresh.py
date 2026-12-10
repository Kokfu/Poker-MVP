"""Time the next hand's first request after logging a hand, with and without
the locked-preflop refresh (plan amendment 3).

Each child serves the app in process on a scratch database that holds the
first 24 reference history hands of both reference opponents. For one
opponent (one chunk) it then logs that opponent's other hands one by one
through ``POST /api/coach/hands`` and, after a gap, times the first hero
decision of the next hand. Arms differ only in
``POKER_COACH_REFRESH_AFTER_LOG``; a fresh server runs per arm and chunk,
in a seeded random arm order per chunk. Answers must match across arms.

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_refresh.py compare \
        --scratch %TEMP%/poker-speed-1208/refresh
"""

import argparse
import json
from math import ceil
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
from time import perf_counter, sleep, strftime

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
LOAD_SCRIPT = """
$os = Get-CimInstance Win32_OperatingSystem
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
$busy = (Get-Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1 -MaxSamples 5 -ErrorAction SilentlyContinue).CounterSamples | Measure-Object -Property CookedValue -Average
"free_mb=$([int]($os.FreePhysicalMemory/1024)) cpu_load=$cpu cpu_time=$([int]$busy.Average)"
"""
OPPONENTS = ("Reference tight", "Reference aggressive")
KEPT = 24


def nearest_rank(values, q=0.95):
    ordered = sorted(values)
    return ordered[ceil(q * len(ordered)) - 1]


def host_load():
    try:
        return subprocess.run(["powershell", "-NoProfile", "-Command", LOAD_SCRIPT], capture_output=True,
                              text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "load unavailable"


def child(args):
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    database = scratch / f"{Path(args.out).stem}.sqlite"
    for path in (database, database.with_suffix(".exact-solves.sqlite")):
        path.unlink(missing_ok=True)
    os.environ.update({
        "COACH_DB_PATH": str(database), "POKER_COACH_WARMUP": "0", "POKER_COACH_RIVER_SHADOW": "0",
        "POKER_COACH_PERSISTENT_RANGES": "0", "POKER_COACH_SOLVE_CACHE": "1", "POKER_COACH_SOLVE_DISK_CACHE": "1",
        "POKER_COACH_REFRESH_AFTER_LOG": "1" if args.refresh else "0",
    })
    from fastapi.testclient import TestClient
    from coach.reference_spots import REFERENCE, fingerprint
    from coach.service import _replay, spot_from_dict
    from coach.store import HandStore
    from main import app

    histories = json.loads(REFERENCE.read_text(encoding="utf-8"))["histories"]
    store = HandStore()
    for name in OPPONENTS:
        for hand in histories[name][:KEPT]:
            store.add(name, hand)
    hands = histories[args.opponent]

    def first_decision(hand):
        for count in range(len(hand["actions"]) + 1):
            prefix = {**hand, "board": [], "actions": hand["actions"][:count]}
            status, _, _ = _replay(spot_from_dict(prefix))
            if status == "hero_to_act":
                return {**prefix, "opponent": args.opponent}
            if status != "villain_to_act":
                return None
        return None

    rows = []
    with TestClient(app) as client:
        for index in range(KEPT, len(hands) - 1):
            start = perf_counter()
            client.post("/api/coach/hands", json={**hands[index], "opponent": args.opponent}).raise_for_status()
            log_ms = 1_000 * (perf_counter() - start)
            body = first_decision(hands[index + 1])
            if args.gap:
                sleep(args.gap)
            if body is None:
                continue
            start = perf_counter()
            response = client.post("/api/coach/advise", json=body)
            elapsed = 1_000 * (perf_counter() - start)
            response.raise_for_status()
            rows.append({"id": f"{args.opponent}#{index + 1}", "ms": elapsed, "log_ms": log_ms,
                         "sha": fingerprint(response.json())["sha256"]})
    Path(args.out).write_text(json.dumps(rows), encoding="utf-8")


def summarize(results):
    summary = {"passes": {}}
    pooled = {"ratio": [], "off": [], "on": [], "log_off": [], "log_on": []}
    for pass_name, arms in results.items():
        off = {row["id"]: row for row in arms["off"]}
        on = {row["id"]: row for row in arms["on"]}
        ids = sorted(set(off) & set(on))
        mismatched = [key for key in ids if off[key]["sha"] != on[key]["sha"]]
        if mismatched:
            raise SystemExit(f"answers differ between arms: {mismatched[:5]}")
        ratios = [on[key]["ms"] / off[key]["ms"] for key in ids]
        entry = {"n": len(ids),
                 "off": {"median_ms": round(median(off[k]["ms"] for k in ids), 1),
                         "p95_ms": round(nearest_rank([off[k]["ms"] for k in ids]), 1)},
                 "on": {"median_ms": round(median(on[k]["ms"] for k in ids), 1),
                        "p95_ms": round(nearest_rank([on[k]["ms"] for k in ids]), 1)},
                 "log_p95_ms": {"off": round(nearest_rank([off[k]["log_ms"] for k in ids]), 1),
                                "on": round(nearest_rank([on[k]["log_ms"] for k in ids]), 1)},
                 "median_speedup_percent": round(100 * (1 - median(ratios)), 2)}
        summary["passes"][pass_name] = entry
        pooled["ratio"] += ratios
        pooled["off"] += [off[k]["ms"] for k in ids]
        pooled["on"] += [on[k]["ms"] for k in ids]
        pooled["log_off"] += [off[k]["log_ms"] for k in ids]
        pooled["log_on"] += [on[k]["log_ms"] for k in ids]
    summary["pooled"] = {
        "n": len(pooled["ratio"]),
        "off": {"median_ms": round(median(pooled["off"]), 1), "p95_ms": round(nearest_rank(pooled["off"]), 1)},
        "on": {"median_ms": round(median(pooled["on"]), 1), "p95_ms": round(nearest_rank(pooled["on"]), 1)},
        "log_p95_ms": {"off": round(nearest_rank(pooled["log_off"]), 1), "on": round(nearest_rank(pooled["log_on"]), 1)},
        "median_speedup_percent": round(100 * (1 - median(pooled["ratio"])), 2),
    }
    return summary


def compare(args):
    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    log_path = scratch / "job.log"

    def log(message):
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{strftime('%H:%M:%S')} {message}\n")

    log(f"job start pid {os.getpid()} gaps {args.gaps} passes {args.passes}")
    summaries = {}
    for gap in args.gaps:
        results = {}
        for index in range(args.passes):
            pass_name = f"pass{index + 1}"
            order_rng = Random(args.seed + 1000 * index + int(10 * gap))
            results[pass_name] = {"off": [], "on": []}
            log(f"start gap {gap} {pass_name} {host_load()}")
            for chunk, opponent in enumerate(OPPONENTS):
                order = ["off", "on"]
                order_rng.shuffle(order)
                for arm in order:
                    out = scratch / f"gap{gap}-{pass_name}-{chunk}-{arm}.json"
                    command = [sys.executable, str(Path(__file__).resolve()), "child", "--scratch", str(scratch),
                               "--out", str(out), "--opponent", opponent, "--gap", str(gap)]
                    if arm == "on":
                        command.append("--refresh")
                    completed = subprocess.run(command, capture_output=True, text=True)
                    if completed.returncode:
                        log(f"error gap {gap} {pass_name} chunk {chunk} {arm} rc={completed.returncode} "
                            f"{completed.stderr.strip()[-800:]}")
                        raise SystemExit(completed.returncode)
                    results[pass_name][arm].extend(json.loads(out.read_text(encoding="utf-8")))
                log(f"chunk gap {gap} {pass_name} {chunk + 1} done order {order}")
            log(f"exit gap {gap} {pass_name} {host_load()}")
        summaries[f"gap{gap}"] = summarize(results)
        (scratch / f"gap{gap}.rows.json").write_text(json.dumps(results), encoding="utf-8")
    main_gap, no_gap = summaries.get("gap2.0"), summaries.get("gap0.0")
    rule = None
    if main_gap and no_gap:
        passes = [entry["median_speedup_percent"] for entry in main_gap["passes"].values()]
        pooled = main_gap["pooled"]
        rule = {
            "median_speedup_at_least_5pct_both_passes_faster": pooled["median_speedup_percent"] >= 5
            and all(value > 0 for value in passes),
            "p95_improves": pooled["on"]["p95_ms"] < pooled["off"]["p95_ms"],
            "log_p95_at_most_5pct_slower": pooled["log_p95_ms"]["on"] <= 1.05 * pooled["log_p95_ms"]["off"],
            "no_gap_p95_at_most_5pct_slower": no_gap["pooled"]["on"]["p95_ms"] <= 1.05 * no_gap["pooled"]["off"]["p95_ms"],
        }
        rule["default_on"] = all(rule.values())
    output = {"gaps": summaries, "rule": rule, "settings": {"passes": args.passes, "seed": args.seed, "kept": KEPT}}
    (scratch / "summary.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    log(f"job exit 0 rule={json.dumps(rule)}")
    print(json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("child")
    run.add_argument("--scratch", required=True)
    run.add_argument("--out", required=True)
    run.add_argument("--opponent", required=True, choices=OPPONENTS)
    run.add_argument("--gap", type=float, default=2.0)
    run.add_argument("--refresh", action="store_true")
    both = sub.add_parser("compare")
    both.add_argument("--scratch", required=True)
    both.add_argument("--gaps", type=float, nargs="+", default=[2.0, 0.0])
    both.add_argument("--passes", type=int, default=2)
    both.add_argument("--seed", type=int, default=1208)
    args = parser.parse_args()
    child(args) if args.command == "child" else compare(args)


if __name__ == "__main__":
    main()
