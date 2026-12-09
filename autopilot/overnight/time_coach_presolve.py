"""Time Coach requests in hand order, with and without server presolve.

Each child process serves the app in process (lifespan included, so the
presolve workers start) on a scratch database with the reference
histories, and replays sampled reference hands request by request as the
Coach page sends them: every hero decision, every confirmed hero action and
every opponent reply, with the board entered as it is reached. A "typing"
gap separates each response that leaves the opponent to act from the
opponent's reply.

Modes:
- ``hand``: the reference hands as recorded. Every hero decision is timed.
- ``alternatives``: at each point where the opponent is to act, one
  alternative reply is timed instead: a one-click size chip (three in four
  times) or a typed amount that matches no chip. The recorded hand then
  continues untimed.

Each pass shuffles the sampled hands (seeded) and splits them into chunks
of 12; every chunk runs once per arm, each in a fresh server process, in a
seeded random arm order (plan amendment 2). Arms differ only in
``POKER_COACH_PRESOLVE_WORKERS``. Responses must match
across arms, and recorded hero decisions must match their reference
fingerprints.

From the repository root:

    backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_presolve.py compare \
        --scratch %TEMP%/poker-speed-1208/presolve --gap 1.0
"""

import argparse
from collections import defaultdict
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
CARDS = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}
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


def sampled_hands(fixture, per_street):
    rng = Random(20261208)
    hands = []
    for street in ("flop", "turn", "river"):
        pool = [spot for spot in fixture["spots"] if spot["id"].startswith(street + "-")]
        hands.extend(rng.sample(pool, per_street))
    Random(808).shuffle(hands)
    return hands


def hand_steps(spot, replay, spot_from_dict):
    """The requests the page sends for a recorded hand, in order."""
    request = spot["request"]
    actions, board = request["actions"], request["board"]
    steps = []
    for count in range(len(actions) + 1):
        prefix = {**request, "actions": actions[:count]}
        status, payload, _ = replay(spot_from_dict(prefix))
        if status == "need_board":
            continue
        dealt = payload["state"]["board"] if "state" in payload else board
        body = {**prefix, "board": list(dealt)}
        if status == "hero_to_act":
            steps.append(("decision", body, payload["state"]["street"]))
        elif status == "villain_to_act":
            steps.append(("villain", body, payload["state"]["street"]))
    return steps


def typed_amount(state, chips):
    pot, to_call = state["pot"], state["to_call"]
    highest = state["maximum_target"] - state["villain_stack"] + to_call
    low, high = state["minimum_target"], min(chips[-1], state["maximum_target"])
    for fraction in (0.6, 0.4, 0.9, 0.25, 0.8):
        raw = highest + fraction * (pot + 2 * to_call) if to_call > 0 else fraction * pot
        amount = min(high, max(low, int(raw + 0.5)))
        if amount not in chips:
            return amount
    return None


def child(args):
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    scratch = Path(args.scratch)
    database = scratch / f"{Path(args.out).stem}.sqlite"
    for path in (database, database.with_suffix(".exact-solves.sqlite")):
        path.unlink(missing_ok=True)
    os.environ.update({
        "COACH_DB_PATH": str(database), "POKER_COACH_WARMUP": "0", "POKER_COACH_RIVER_SHADOW": "0",
        "POKER_COACH_PERSISTENT_RANGES": "0", "POKER_COACH_SOLVE_CACHE": "1", "POKER_COACH_SOLVE_DISK_CACHE": "1",
        "POKER_COACH_PRESOLVE_WORKERS": str(args.workers),
    })
    from fastapi.testclient import TestClient
    from coach.presolve import chip_amounts
    from coach.reference_spots import REFERENCE, fingerprint
    from coach.service import _replay, spot_from_dict
    from coach.store import HandStore
    from main import app

    fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
    store = HandStore()
    for opponent, hands in fixture["histories"].items():
        for hand in hands:
            store.add(opponent, hand)
    rng = Random(args.seed)
    by_id = {spot["id"]: spot for spot in fixture["spots"]}
    hands = [by_id[spot] for spot in args.ids.split(",")] if args.ids else sampled_hands(fixture, args.per_street)
    rows = []
    with TestClient(app) as client:
        deadline = perf_counter() + 60
        while args.workers and perf_counter() < deadline:  # let the workers finish importing
            if client.get("/api/coach/presolve").json().get("ready"):
                break
            sleep(0.1)

        def hits():
            return client.get("/api/coach/presolve").json().get("hits", 0)

        def post(body):
            before = hits()
            start = perf_counter()
            response = client.post("/api/coach/advise", json=body)
            elapsed = 1_000 * (perf_counter() - start)
            response.raise_for_status()
            return response.json(), elapsed, hits() - before

        for spot in hands:
            steps = hand_steps(spot, _replay, spot_from_dict)
            for index, (kind, body, street) in enumerate(steps):
                if index and steps[index - 1][0] == "villain" and args.gap:
                    sleep(args.gap)
                if args.mode == "alternatives" and kind == "decision" and index and steps[index - 1][0] == "villain":
                    state = previous_state
                    sized = next((a for a in state["legal_actions"] if a in ("bet", "raise")), None)
                    reply = None
                    if sized is not None and state["minimum_target"] is not None:
                        chips = chip_amounts(state)
                        if rng.random() < 0.75:
                            reply = ("chip", {"actor": "villain", "action": sized, "amount": rng.choice(chips)})
                        else:
                            amount = typed_amount(state, chips)
                            if amount is not None:
                                reply = ("typed", {"actor": "villain", "action": sized, "amount": amount})
                    if reply is not None:
                        alternative = {**steps[index - 1][1], "actions": [*steps[index - 1][1]["actions"], reply[1]]}
                        result, elapsed, hit = post(alternative)
                        if result["status"] == "hero_to_act":
                            rows.append({"id": f"{spot['id']}#{index}", "kind": reply[0], "street": street,
                                         "ms": elapsed, "hit": hit, "sha": fingerprint(result)["sha256"]})
                result, elapsed, hit = post(body)
                if kind == "villain":
                    previous_state = result["state"]
                    continue
                if result["status"] != "hero_to_act":
                    raise SystemExit(f"{spot['id']} step {index} returned {result['status']}")
                advice = fingerprint(result)
                if index == len(steps) - 1 and advice != spot["expected"]:
                    raise SystemExit(f"fingerprint differs for {spot['id']}")
                if args.mode == "hand":
                    rows.append({"id": f"{spot['id']}#{index}", "kind": "decision", "street": street, "ms": elapsed,
                                 "hit": hit, "after_villain": bool(index and steps[index - 1][0] == "villain"),
                                 "sha": advice["sha256"]})
        status = client.get("/api/coach/presolve").json()
    Path(args.out).write_text(json.dumps({"rows": rows, "presolve": status}), encoding="utf-8")


def summarize(results, streets=("preflop", "flop", "turn", "river")):
    summary = {"passes": {}, "pooled": {}, "kinds": {}}
    pooled = defaultdict(list)
    for pass_name, arms in results.items():
        by_id = {arm: {row["id"]: row for row in data["rows"]} for arm, data in arms.items()}
        mismatched = [key for key in by_id["off"] if key in by_id["on"] and by_id["off"][key]["sha"] != by_id["on"][key]["sha"]]
        if mismatched:
            raise SystemExit(f"answers differ between arms: {mismatched[:5]}")
        summary["passes"][pass_name] = {}
        for street in (*streets, "all"):
            ids = [key for key, row in by_id["off"].items() if street in (row["street"], "all") and key in by_id["on"]]
            if not ids:
                continue
            entry = {}
            for arm in ("off", "on"):
                times = [by_id[arm][key]["ms"] for key in ids]
                entry[arm] = {"n": len(times), "median_ms": round(median(times), 1), "p95_ms": round(nearest_rank(times), 1)}
                pooled[(arm, street)].extend(times)
            ratios = [by_id["on"][key]["ms"] / by_id["off"][key]["ms"] for key in ids]
            entry["median_speedup_percent"] = round(100 * (1 - median(ratios)), 2)
            pooled[("ratio", street)].extend(ratios)
            entry["hits"] = sum(by_id["on"][key]["hit"] > 0 for key in ids)
            summary["passes"][pass_name][street] = entry
        kinds = defaultdict(lambda: {"n": 0, "hits": 0, "on": [], "off": []})
        for key, row in by_id["on"].items():
            if key in by_id["off"]:
                group = kinds[row["kind"]]
                group["n"] += 1
                group["hits"] += row["hit"] > 0
                group["on"].append(row["ms"])
                group["off"].append(by_id["off"][key]["ms"])
        summary["kinds"][pass_name] = {
            kind: {"n": group["n"], "hits": group["hits"],
                   "on_p95_ms": round(nearest_rank(group["on"]), 1), "off_p95_ms": round(nearest_rank(group["off"]), 1),
                   "on_median_ms": round(median(group["on"]), 1), "off_median_ms": round(median(group["off"]), 1)}
            for kind, group in kinds.items()}
        # Contention: requests that matched no presolve, timed while presolves may run.
        misses = [key for key, row in by_id["on"].items() if key in by_id["off"] and not row["hit"]]
        if misses:
            on = [by_id["on"][key]["ms"] for key in misses]
            off = [by_id["off"][key]["ms"] for key in misses]
            summary.setdefault("misses", {})[pass_name] = {
                "n": len(misses), "on_p95_ms": round(nearest_rank(on), 1), "off_p95_ms": round(nearest_rank(off), 1),
                "p95_slower_percent": round(100 * (nearest_rank(on) / nearest_rank(off) - 1), 2),
                "median_paired_speedup_percent": round(
                    100 * (1 - median(by_id["on"][key]["ms"] / by_id["off"][key]["ms"] for key in misses)), 2)}
        summary.setdefault("presolve_status", {})[pass_name] = arms["on"]["presolve"]
    for street in (*streets, "all"):
        if not pooled[("off", street)]:
            continue
        summary["pooled"][street] = {
            arm: {"median_ms": round(median(pooled[(arm, street)]), 1), "p95_ms": round(nearest_rank(pooled[(arm, street)]), 1)}
            for arm in ("off", "on")}
        summary["pooled"][street]["median_speedup_percent"] = round(100 * (1 - median(pooled[("ratio", street)])), 2)
    summary["keep_rule"] = presolve_rule(summary, streets)
    return summary


def presolve_rule(summary, streets):
    """The plan's presolve default rule on hero decisions (contention is judged from ``misses``)."""
    present = [street for street in streets if street in summary["pooled"]]
    pooled = {street: summary["pooled"][street]["median_speedup_percent"] for street in present}
    per_pass = {street: [summary["passes"][name][street]["median_speedup_percent"]
                         for name in summary["passes"] if street in summary["passes"][name]] for street in present}
    qualifying = [street for street in present if street != "preflop" and pooled[street] >= 5
                  and all(value > 0 for value in per_pass[street])]
    slower = [street for street in present if pooled[street] < -2]
    p95_worse = [street for street in present
                 if summary["pooled"][street]["on"]["p95_ms"] > summary["pooled"][street]["off"]["p95_ms"]]
    misses = summary.get("misses", {})
    contention = [name for name, entry in misses.items() if entry["p95_slower_percent"] > 5]
    return {"qualifying_streets": qualifying, "streets_slower_than_2pct": slower, "streets_p95_worse": p95_worse,
            "passes_misses_p95_slower_than_5pct": contention,
            "keep": bool(qualifying) and not slower and not p95_worse and not contention}


def compare(args):
    scratch = Path(args.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    log_path = scratch / "job.log"

    def log(message):
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{strftime('%H:%M:%S')} {message}\n")

    log(f"job start pid {os.getpid()} mode {args.mode} gap {args.gap} passes {args.passes} per_street {args.per_street} "
        f"chunk {args.chunk}")
    fixture = json.loads((BACKEND / "coach" / "reference_spots.json").read_text(encoding="utf-8"))
    results = {}
    for index in range(args.passes):
        pass_name = f"pass{index + 1}"
        hands = [spot["id"] for spot in sampled_hands(fixture, args.per_street)]
        Random(args.seed + index).shuffle(hands)
        order_rng = Random(args.seed + 1000 * index)
        results[pass_name] = {arm: {"rows": [], "presolve": {}} for arm in ("off", "on")}
        log(f"start {pass_name} {host_load()}")
        for chunk_index, offset in enumerate(range(0, len(hands), args.chunk)):
            chunk = hands[offset:offset + args.chunk]
            order = ["off", "on"]
            order_rng.shuffle(order)
            for arm in order:
                out = scratch / f"{args.mode}-gap{args.gap}-{pass_name}-{chunk_index:02d}-{arm}.json"
                command = [sys.executable, str(Path(__file__).resolve()), "child", "--scratch", str(scratch),
                           "--out", str(out), "--seed", str(args.seed + 100 * index + chunk_index),
                           "--mode", args.mode, "--gap", str(args.gap), "--workers", "1" if arm == "on" else "0",
                           "--ids", ",".join(chunk)]
                completed = subprocess.run(command, capture_output=True, text=True)
                if completed.returncode:
                    log(f"error {pass_name} chunk {chunk_index} {arm} rc={completed.returncode} "
                        f"{completed.stderr.strip()[-800:]}")
                    raise SystemExit(completed.returncode)
                data = json.loads(out.read_text(encoding="utf-8"))
                results[pass_name][arm]["rows"].extend(data["rows"])
                totals = results[pass_name][arm]["presolve"]
                for key, value in data["presolve"].items():
                    if isinstance(value, int) and not isinstance(value, bool) and key not in ("workers", "stored"):
                        totals[key] = totals.get(key, 0) + value
            log(f"chunk {pass_name} {chunk_index + 1} done order {order}")
        log(f"exit {pass_name} {host_load()}")
    summary = summarize(results)
    summary["settings"] = {"mode": args.mode, "gap_seconds": args.gap, "passes": args.passes,
                           "per_street": args.per_street, "seed": args.seed, "chunk": args.chunk}
    (scratch / f"{args.mode}-gap{args.gap}.rows.json").write_text(json.dumps(results), encoding="utf-8")
    name = f"{args.mode}-gap{args.gap}"
    (scratch / f"{name}.summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log(f"job exit 0 {name}")
    print(json.dumps(summary["pooled"], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("child", "compare"):
        command = sub.add_parser(name)
        command.add_argument("--scratch", required=True)
        command.add_argument("--per-street", type=int, default=16)
        command.add_argument("--mode", choices=("hand", "alternatives"), default="hand")
        command.add_argument("--gap", type=float, default=1.0)
        command.add_argument("--seed", type=int, default=1208)
    sub.choices["child"].add_argument("--out", required=True)
    sub.choices["child"].add_argument("--workers", type=int, required=True)
    sub.choices["child"].add_argument("--ids", help="comma-separated reference hand ids (default: the sample)")
    sub.choices["compare"].add_argument("--chunk", type=int, default=12, help="hands per fresh server process")
    sub.choices["compare"].add_argument("--passes", type=int, default=2)
    args = parser.parse_args()
    child(args) if args.command == "child" else compare(args)


if __name__ == "__main__":
    main()
