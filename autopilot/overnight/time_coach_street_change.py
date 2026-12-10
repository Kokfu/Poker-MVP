"""Paired timing of the first hero decision after a new turn or river card, in hand order.

Each arm is a backend source tree. A hand is a turn or river reference spot
entered as a player would enter it: every earlier hero decision is
requested first (untimed), then the first hero decision after the new card
is timed right away (no gap, no speculative call). Every hand starts with
empty memory caches and a deleted scratch disk cache; the board equity
helpers start as in the server. Hands run in chunks; every chunk runs once
per arm, each arm in a fresh high-priority child process, in a seeded
random arm order. Every timed answer must have the same fingerprint in
every arm.

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_street_change.py compare \
        --arm control=C:/path/to/control/backend --arm candidate=C:/path/to/candidate/backend \
        --compare candidate:control --scratch %TEMP%/poker-speed-1210/street-x
"""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter, sleep, strftime

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from time_coach_paired import host_load, keep_rule, raise_priority, summarize  # noqa: E402

REPO = HERE.parents[1]
STREETS = ("turn", "river")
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


def chosen_hands(fixture, per_street, request_type, replay):
    """(street, spot id) for the same draw as profile_street_change.py (seed 20261210)."""
    rng = Random(20261210)
    hands = []
    for street in STREETS:
        pool = [s for s in fixture["spots"] if s["id"].startswith(("turn-", "river-"))
                and len(s["request"]["board"]) >= BOARD[street]]
        found = 0
        for spot in rng.sample(pool, len(pool)):
            decisions = hero_decisions(spot["request"], request_type, replay)
            if any(name == street for name, _ in decisions):
                hands.append((street, spot["id"]))
                found += 1
            if found == per_street:
                break
    return hands


def child(args):
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    raise_priority()
    source = Path(args.source).resolve()
    os.chdir(source)
    sys.path.insert(0, str(source))
    from coach import equity_pool, solve_disk
    from coach.profile_cold import clear_cold_caches, scratch_coach
    from coach.reference_spots import fingerprint
    from coach.service import _replay
    from coach.store import solve_cache_path
    from main import CoachAdviseRequest, coach_advise
    from solver import preflop

    preflop.load_charts()
    preflop.load_class_equity()
    solve_disk._runtime_revision()
    solve_disk._solver_revision()
    fixture = json.loads((REPO / "backend" / "coach" / "reference_spots.json").read_text(encoding="utf-8"))
    by_id = {spot["id"]: spot for spot in fixture["spots"]}
    equity_pool.start()
    deadline = perf_counter() + 120
    while equity_pool.configured_workers() and not equity_pool.ready() and perf_counter() < deadline:
        sleep(0.05)
    Path(args.scratch).mkdir(parents=True, exist_ok=True)
    rows = []
    with ExitStack() as stack:
        database = scratch_coach(stack, fixture, Path(args.scratch), use_disk=True)
        for item in args.hands.split(","):
            street, spot_id = item.split(":", 1)
            decisions = hero_decisions(by_id[spot_id]["request"], CoachAdviseRequest, _replay)
            first = next(i for i, (name, _) in enumerate(decisions) if name == street)
            clear_cold_caches()
            solve_disk.flush()
            solve_cache_path(database).unlink(missing_ok=True)
            for _, body in decisions[:first]:
                coach_advise(CoachAdviseRequest(**body))
            request = CoachAdviseRequest(**decisions[first][1])
            start = perf_counter()
            result = coach_advise(request)
            elapsed = 1_000 * (perf_counter() - start)
            rows.append({"id": item, "street": street, "ms": elapsed, "fingerprint": fingerprint(result)})
        solve_disk.flush()
    equity_pool.stop()
    Path(args.out).write_text(json.dumps(rows), encoding="utf-8")


def compare(args):
    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    log_path = scratch / "job.log"

    def log(message):
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{strftime('%H:%M:%S')} {message}\n")

    arms = dict(item.split("=", 1) for item in args.arm)
    comparisons = [tuple(item.split(":", 1)) for item in args.compare]
    log(f"job start pid {os.getpid()} arms {sorted(arms)} passes {args.passes} per_street {args.per_street} "
        f"chunk {args.chunk} comparisons {comparisons}")
    # Hands are drawn with the first arm's replay (nothing is written in the repository).
    select = Path(args.arm[0].split("=", 1)[1]).resolve()
    sys.path.insert(0, str(select))
    os.chdir(select)
    from coach.service import _replay
    from main import CoachAdviseRequest

    fixture = json.loads((REPO / "backend" / "coach" / "reference_spots.json").read_text(encoding="utf-8"))
    hands = [f"{street}:{spot_id}" for street, spot_id in chosen_hands(fixture, args.per_street, CoachAdviseRequest, _replay)]
    log(f"hands {len(hands)}")
    results = {}
    for index in range(args.passes):
        pass_name = f"pass{index + 1}"
        order = list(hands)
        Random(args.seed + index).shuffle(order)
        order_rng = Random(args.seed + 1000 * index)
        results[pass_name] = {arm: [] for arm in arms}
        log(f"start {pass_name} {host_load()}")
        for chunk_index, offset in enumerate(range(0, len(order), args.chunk)):
            chunk = order[offset:offset + args.chunk]
            arm_order = sorted(arms)
            order_rng.shuffle(arm_order)
            for arm in arm_order:
                out = scratch / f"{pass_name}-{chunk_index:02d}-{arm}.json"
                command = [sys.executable, str(Path(__file__).resolve()), "child", "--source", arms[arm],
                           "--scratch", str(scratch / "tmp"), "--out", str(out), "--hands", ",".join(chunk)]
                completed = subprocess.run(command, capture_output=True, text=True)
                if completed.returncode:
                    log(f"error {pass_name} chunk {chunk_index} {arm} rc={completed.returncode} "
                        f"{completed.stderr.strip()[-600:]}")
                    raise SystemExit(completed.returncode)
                results[pass_name][arm].extend(json.loads(out.read_text(encoding="utf-8")))
            log(f"chunk {pass_name} {chunk_index + 1} done order {arm_order}")
        log(f"exit {pass_name} {host_load()}")
    mismatches = []
    for pass_name, data in results.items():
        prints = {arm: {row["id"]: json.dumps(row["fingerprint"], sort_keys=True) for row in rows}
                  for arm, rows in data.items()}
        names = sorted(prints)
        for hand in prints[names[0]]:
            if len({prints[arm][hand] for arm in names}) != 1:
                mismatches.append(f"{pass_name} {hand}")
    summary = summarize(results, comparisons, STREETS)
    summary["keep_rule"] = {f"{candidate}_vs_{base}": keep_rule(summary, f"{candidate}_vs_{base}", STREETS)
                            for candidate, base in comparisons}
    summary["answers_identical_across_arms"] = not mismatches
    summary["mismatches"] = mismatches
    summary["settings"] = {"arms": arms, "comparisons": comparisons, "seed": args.seed, "per_street": args.per_street,
                           "passes": args.passes, "chunk": args.chunk, "hands": hands}
    (scratch / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (scratch / "rows.json").write_text(json.dumps(results), encoding="utf-8")
    log(f"job exit 0 identical={not mismatches} "
        f"keep={json.dumps({name: rule['keep'] for name, rule in summary['keep_rule'].items()})}")
    print(json.dumps(summary["pooled"], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("child")
    run.add_argument("--source", required=True)
    run.add_argument("--scratch", required=True)
    run.add_argument("--out", required=True)
    run.add_argument("--hands", required=True, help="comma-separated street:spot_id")
    both = sub.add_parser("compare")
    both.add_argument("--arm", action="append", required=True, help="name=backend source directory")
    both.add_argument("--compare", action="append", required=True, help="candidate:base arm names")
    both.add_argument("--chunk", type=int, default=12, help="hands per fresh child process")
    both.add_argument("--scratch", required=True)
    both.add_argument("--per-street", type=int, default=24)
    both.add_argument("--passes", type=int, default=2)
    both.add_argument("--seed", type=int, default=1210)
    args = parser.parse_args()
    child(args) if args.mode == "child" else compare(args)


if __name__ == "__main__":
    main()
