"""Paired cold Coach timing in fresh processes, arms interleaved in short chunks.

Each arm is a backend source tree (for example a `git archive` of the
control commit, or a snapshot of a candidate) plus optional environment
settings. A pass draws the same reference spots for every arm and splits
them, in a seeded random order, into chunks. Every chunk runs once per arm,
each arm in its own fresh child process, in a seeded random arm order, so
slow drift of the host hits all arms alike. Before each request a child
clears the in-memory caches and deletes its scratch disk cache, so every
request is a cold first use. Every answer must match its checked-in
fingerprint. Children run at high priority (all arms alike).

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_paired.py compare \
        --arm control=C:/path/to/control/backend --arm candidate=C:/path/to/candidate/backend \
        --compare candidate:control --scratch %TEMP%/poker-speed-1208/paired-x --per-street 24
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
from time import perf_counter, sleep, strftime

STREETS = ("preflop", "flop", "turn", "river")
REPO = Path(__file__).resolve().parents[2]
LOAD_SCRIPT = """
$os = Get-CimInstance Win32_OperatingSystem
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
$busy = (Get-Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1 -MaxSamples 5 -ErrorAction SilentlyContinue).CounterSamples | Measure-Object -Property CookedValue -Average
"free_mb=$([int]($os.FreePhysicalMemory/1024)) cpu_load=$cpu cpu_time=$([int]$busy.Average)"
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
    by_id = {spot["id"]: spot for spot in fixture["spots"]}
    spots = [by_id[spot] for spot in args.ids.split(",")]
    try:  # helper processes that a candidate starts with the server
        from coach import equity_pool
    except ImportError:
        equity_pool = None
    if equity_pool is not None:
        equity_pool.start()
        deadline = perf_counter() + 120
        while equity_pool.configured_workers() and not equity_pool.ready() and perf_counter() < deadline:
            sleep(0.05)
    Path(args.scratch).mkdir(parents=True, exist_ok=True)
    rows = []
    with ExitStack() as stack:
        database = scratch_coach(stack, fixture, Path(args.scratch), use_disk=not args.no_disk)
        for spot in spots:
            clear_cold_caches()
            solve_cache_path(database).unlink(missing_ok=True)
            request = CoachAdviseRequest(**spot["request"])
            start = perf_counter()
            result = coach_advise(request)
            elapsed = 1_000 * (perf_counter() - start)
            if fingerprint(result) != spot["expected"]:
                raise SystemExit(f"fingerprint differs for {spot['id']}")
            rows.append({"id": spot["id"], "street": spot["id"].split("-", 1)[0], "ms": elapsed})
    if equity_pool is not None:
        equity_pool.stop()
    Path(args.out).write_text(json.dumps(rows), encoding="utf-8")


def summarize(results, comparisons, streets):
    """results[pass][arm] -> rows. Paired speed-up is 100 * (1 - median(candidate / base))."""
    summary = {"passes": {}, "pooled": {}}
    pooled = {}
    arms = list(next(iter(results.values())))
    for pass_name, data in results.items():
        by_id = {arm: {row["id"]: row for row in rows} for arm, rows in data.items()}
        summary["passes"][pass_name] = {}
        for street in streets:
            ids = sorted(spot for spot, row in by_id[arms[0]].items() if row["street"] == street)
            entry = {}
            for arm in arms:
                times = [by_id[arm][spot]["ms"] for spot in ids]
                entry[arm] = {"median_ms": round(median(times), 1), "p95_ms": round(nearest_rank(times), 1)}
                pooled.setdefault((arm, street), []).extend(times)
            for candidate, base in comparisons:
                ratios = [by_id[candidate][spot]["ms"] / by_id[base][spot]["ms"] for spot in ids]
                entry[f"{candidate}_vs_{base}"] = round(100 * (1 - median(ratios)), 2)
                pooled.setdefault((candidate, base, street), []).extend(ratios)
            summary["passes"][pass_name][street] = entry
    for street in streets:
        entry = {arm: {"median_ms": round(median(pooled[(arm, street)]), 1),
                       "p95_ms": round(nearest_rank(pooled[(arm, street)]), 1)} for arm in arms}
        for candidate, base in comparisons:
            entry[f"{candidate}_vs_{base}"] = round(100 * (1 - median(pooled[(candidate, base, street)])), 2)
        summary["pooled"][street] = entry
    return summary


def keep_rule(summary, name, streets):
    pooled = {street: summary["pooled"][street][name] for street in streets}
    per_pass = {street: [summary["passes"][pass_name][street][name] for pass_name in summary["passes"]]
                for street in streets}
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
    comparisons = [tuple(item.split(":", 1)) for item in args.compare]
    log(f"job start pid {os.getpid()} arms {sorted(arms)} passes {args.passes} per_street {args.per_street} "
        f"chunk {args.chunk} comparisons {comparisons}")
    fixture = json.loads((REPO / "backend" / "coach" / "reference_spots.json").read_text(encoding="utf-8"))
    results = {}
    for index in range(args.passes):
        pass_name = f"pass{index + 1}"
        spots = [spot["id"] for spot in chosen_spots(fixture, args.streets, args.per_street, args.seed + index)]
        order_rng = Random(args.seed + 1000 * index)
        results[pass_name] = {arm: [] for arm in arms}
        log(f"start {pass_name} {host_load()}")
        for chunk_index, offset in enumerate(range(0, len(spots), args.chunk)):
            chunk = spots[offset:offset + args.chunk]
            order = sorted(arms)
            order_rng.shuffle(order)
            for arm in order:
                out = scratch / f"{pass_name}-{chunk_index:02d}-{arm}.json"
                command = [sys.executable, str(Path(__file__).resolve()), "child", "--source", arms[arm],
                           "--scratch", str(scratch), "--out", str(out), "--ids", ",".join(chunk)]
                for setting in env.get(arm, ()):
                    command += ["--env", setting]
                if args.no_disk:
                    command.append("--no-disk")
                completed = subprocess.run(command, capture_output=True, text=True)
                if completed.returncode:
                    log(f"error {pass_name} chunk {chunk_index} {arm} rc={completed.returncode} "
                        f"{completed.stderr.strip()[-600:]}")
                    raise SystemExit(completed.returncode)
                results[pass_name][arm].extend(json.loads(out.read_text(encoding="utf-8")))
            log(f"chunk {pass_name} {chunk_index + 1} done order {order}")
        log(f"exit {pass_name} {host_load()}")
    summary = summarize(results, comparisons, args.streets)
    summary["keep_rule"] = {f"{candidate}_vs_{base}": keep_rule(summary, f"{candidate}_vs_{base}", args.streets)
                            for candidate, base in comparisons}
    summary["settings"] = {"arms": arms, "arm_env": env, "comparisons": comparisons, "seed": args.seed,
                           "per_street": args.per_street, "passes": args.passes, "chunk": args.chunk,
                           "disk_cache": not args.no_disk}
    (scratch / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (scratch / "rows.json").write_text(json.dumps(results), encoding="utf-8")
    log(f"job exit 0 keep={json.dumps({name: rule['keep'] for name, rule in summary['keep_rule'].items()})}")
    print(json.dumps(summary["pooled"], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("child")
    run.add_argument("--source", required=True)
    run.add_argument("--scratch", required=True)
    run.add_argument("--out", required=True)
    run.add_argument("--ids", required=True, help="comma-separated reference spot ids")
    run.add_argument("--env", action="append")
    run.add_argument("--no-disk", action="store_true")
    run.add_argument("--normal-priority", action="store_true")
    both = sub.add_parser("compare")
    both.add_argument("--arm", action="append", required=True, help="name=backend source directory")
    both.add_argument("--arm-env", action="append", help="name:VARIABLE=value for one arm")
    both.add_argument("--compare", action="append", required=True, help="candidate:base arm names")
    both.add_argument("--chunk", type=int, default=12, help="spots per fresh child process")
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
