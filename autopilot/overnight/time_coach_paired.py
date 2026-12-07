"""Paired cold Coach timing: one fresh process per arm and pass.

Each arm is a backend source tree (for example a `git archive` of the
control commit and the working tree) plus optional environment settings.
Every child process times the same reference spots in a seeded random
order. Before each request it clears the in-memory caches and deletes the
scratch disk cache, so every request is a cold first use. Every answer is
checked against its checked-in fingerprint.

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_paired.py compare \
        --arm control=C:/path/to/control/backend --arm candidate=backend \
        --control control --scratch %TEMP%/poker-speed-1208/paired-x --per-street 24
"""

import argparse
from contextlib import ExitStack
import json
from math import ceil
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
from time import perf_counter, strftime

STREETS = ("preflop", "flop", "turn", "river")
REPO = Path(__file__).resolve().parents[2]
LOAD_SCRIPT = """
$os = Get-CimInstance Win32_OperatingSystem
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
"free_mb=$([int]($os.FreePhysicalMemory/1024)) cpu_load=$cpu"
"""


def nearest_rank(values, q=0.95):
    ordered = sorted(values)
    return ordered[ceil(q * len(ordered)) - 1]


def host_load():
    try:
        return subprocess.run(["powershell", "-NoProfile", "-Command", LOAD_SCRIPT], capture_output=True,
                              text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "load unavailable"


def chosen_spots(fixture, streets, per_street, seed):
    rng = Random(20261208)
    spots = []
    for street in streets:
        pool = [spot for spot in fixture["spots"] if spot["id"].startswith(street + "-")]
        spots.extend(rng.sample(pool, per_street))
    Random(seed).shuffle(spots)
    return spots


def raise_priority():
    """High priority class for a timing child (every arm alike) to damp desktop interference."""
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00000080)  # HIGH_PRIORITY_CLASS


def child(args):
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    if not args.normal_priority:
        raise_priority()
    source = Path(args.source).resolve()
    os.chdir(source)
    sys.path.insert(0, str(source))
    for item in args.env or ():
        name, _, value = item.partition("=")
        os.environ[name] = value
    from coach.profile_cold import clear_cold_caches, scratch_coach
    from coach.reference_spots import fingerprint
    from coach.store import solve_cache_path
    from main import CoachAdviseRequest, coach_advise
    import solver.bot  # noqa: F401  (import cost is not part of a request)
    from solver import preflop
    from coach.solve_disk import _runtime_revision, _solver_revision

    preflop.load_charts()
    preflop.load_class_equity()
    _runtime_revision()
    _solver_revision()
    fixture = json.loads((REPO / "backend" / "coach" / "reference_spots.json").read_text(encoding="utf-8"))
    spots = chosen_spots(fixture, args.streets, args.per_street, args.seed)
    rows = []
    with ExitStack() as stack:
        database = scratch_coach(stack, fixture, Path(args.scratch), use_disk=not args.no_disk)
        extra_clear = None
        try:
            from coach.profile_cold import clear_extra_caches as extra_clear
        except ImportError:
            pass
        for spot in spots:
            clear_cold_caches()
            if extra_clear is not None:
                extra_clear()
            solve_cache_path(database).unlink(missing_ok=True)
            request = CoachAdviseRequest(**spot["request"])
            start = perf_counter()
            result = coach_advise(request)
            elapsed = 1_000 * (perf_counter() - start)
            if fingerprint(result) != spot["expected"]:
                raise SystemExit(f"fingerprint differs for {spot['id']}")
            rows.append({"id": spot["id"], "street": spot["id"].split("-", 1)[0], "ms": elapsed})
    Path(args.out).write_text(json.dumps(rows), encoding="utf-8")


def summarize(results, control, streets):
    """results[pass][arm] -> rows. Paired speed-up is 100 * (1 - median(arm / control))."""
    summary = {"passes": {}, "pooled": {}}
    pooled = {}
    for pass_name, arms in results.items():
        by_id = {arm: {row["id"]: row for row in rows} for arm, rows in arms.items()}
        summary["passes"][pass_name] = {}
        for street in streets:
            ids = [row["id"] for row in arms[control] if row["street"] == street]
            entry = {}
            for arm in arms:
                times = [by_id[arm][spot]["ms"] for spot in ids]
                entry[arm] = {"median_ms": round(median(times), 1), "p95_ms": round(nearest_rank(times), 1)}
                if arm != control:
                    ratios = [by_id[arm][spot]["ms"] / by_id[control][spot]["ms"] for spot in ids]
                    entry[arm]["median_speedup_percent"] = round(100 * (1 - median(ratios)), 2)
                    pooled.setdefault((arm, street), []).extend(ratios)
                pooled.setdefault((arm, street, "times"), []).extend(times)
            summary["passes"][pass_name][street] = entry
    for street in streets:
        entry = {}
        for arm in results[next(iter(results))]:
            times = pooled[(arm, street, "times")]
            entry[arm] = {"median_ms": round(median(times), 1), "p95_ms": round(nearest_rank(times), 1)}
            if arm != control:
                entry[arm]["median_speedup_percent"] = round(100 * (1 - median(pooled[(arm, street)])), 2)
        summary["pooled"][street] = entry
    return summary


def keep_rule(summary, control, arm, streets):
    pooled = {street: summary["pooled"][street][arm]["median_speedup_percent"] for street in streets}
    per_pass = {street: [summary["passes"][name][street][arm]["median_speedup_percent"]
                         for name in summary["passes"]] for street in streets}
    qualifying = [street for street in streets if street != "preflop" and pooled[street] >= 5
                  and all(value > 0 for value in per_pass[street])]
    slower = [street for street in streets if pooled[street] < -2]
    return {"qualifying_streets": qualifying, "streets_slower_than_2pct": slower,
            "keep": bool(qualifying) and not slower}


def compare(args):
    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    log_path = scratch / "job.log"

    def log(message):
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{strftime('%H:%M:%S')} {message}\n")

    arms = dict(item.split("=", 1) for item in args.arm)
    env = {}
    for item in args.arm_env or ():
        arm, _, setting = item.partition(":")
        env.setdefault(arm, []).append(setting)
    log(f"job start pid {os.getpid()} arms {sorted(arms)} passes {args.passes} per_street {args.per_street}")
    results = {}
    for index in range(args.passes):
        pass_name = f"pass{index + 1}"
        order = sorted(arms)
        Random(args.seed + 1000 * index).shuffle(order)
        results[pass_name] = {}
        for arm in order:
            out = scratch / f"{pass_name}-{arm}.json"
            log(f"start {pass_name} {arm} {host_load()}")
            command = [sys.executable, str(Path(__file__).resolve()), "child", "--source", arms[arm],
                       "--scratch", str(scratch), "--out", str(out), "--seed", str(args.seed + index),
                       "--per-street", str(args.per_street), "--streets", *args.streets]
            for setting in env.get(arm, ()):
                command += ["--env", setting]
            if args.no_disk:
                command.append("--no-disk")
            started = perf_counter()
            completed = subprocess.run(command, capture_output=True, text=True)
            if completed.returncode:
                log(f"error {pass_name} {arm} rc={completed.returncode} {completed.stderr.strip()[-600:]}")
                raise SystemExit(completed.returncode)
            log(f"exit {pass_name} {arm} rc=0 {perf_counter() - started:.0f}s")
            results[pass_name][arm] = json.loads(out.read_text(encoding="utf-8"))
    summary = summarize(results, args.control, args.streets)
    summary["keep_rule"] = {arm: keep_rule(summary, args.control, arm, args.streets)
                            for arm in arms if arm != args.control}
    summary["settings"] = {"arms": arms, "arm_env": env, "control": args.control, "seed": args.seed,
                           "per_street": args.per_street, "passes": args.passes, "disk_cache": not args.no_disk}
    (scratch / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (scratch / "rows.json").write_text(json.dumps(results), encoding="utf-8")
    log(f"job exit 0 keep={json.dumps(summary['keep_rule'])}")
    print(json.dumps(summary["pooled"], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("child")
    run.add_argument("--source", required=True)
    run.add_argument("--scratch", required=True)
    run.add_argument("--out", required=True)
    run.add_argument("--seed", type=int, required=True)
    run.add_argument("--per-street", type=int, required=True)
    run.add_argument("--streets", nargs="+", choices=STREETS, required=True)
    run.add_argument("--env", action="append")
    run.add_argument("--no-disk", action="store_true")
    run.add_argument("--normal-priority", action="store_true")
    both = sub.add_parser("compare")
    both.add_argument("--arm", action="append", required=True, help="name=backend source directory")
    both.add_argument("--arm-env", action="append", help="name:VARIABLE=value for one arm")
    both.add_argument("--control", required=True)
    both.add_argument("--scratch", required=True)
    both.add_argument("--per-street", type=int, default=24)
    both.add_argument("--passes", type=int, default=2)
    both.add_argument("--seed", type=int, default=1208)
    both.add_argument("--streets", nargs="+", choices=STREETS, default=list(STREETS))
    both.add_argument("--no-disk", action="store_true")
    args = parser.parse_args()
    child(args) if args.mode == "child" else compare(args)


if __name__ == "__main__":
    main()
