"""Paired test: does the Coach's opponent-reading strategy win more than plain ``solver``?

Arm ``solver`` plays without reads. Arm ``coach`` is ``solver_adaptive`` with the capped lock
weights the Coach uses. Both play the same opponent on the same seeds, cards and seats. One
session is 200 hands in each seat orientation and starts with an empty profile.

Every finished arm of every session is one file, written atomically, so a stopped run resumes
where it left off. ``run`` never prints results. ``report`` reads them once all are present.

    python -m simulation.gain_over_gto run --root DIR --setting development --sessions 1 --workers 4
    python -m simulation.gain_over_gto run --root DIR --setting holdout --registration FILE --workers 8
    python -m simulation.gain_over_gto report --root DIR
"""
from __future__ import annotations

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
from time import perf_counter

from .agent_cli import _exclusive_run, _save_summary
from .carryover import CarryoverResearch
from .duplicate_evaluation import SEED_SETS, DuplicateConfig, _play_sessions, _same_deal
from .evaluation import _percentile_interval
from .leak_bots import LEAK_BOTS, LEAK_RATES, leak_bot_name

LEAKS = tuple(LEAK_BOTS)
CONTROLS = ("expert", "range_expert")
OPPONENTS = LEAKS + CONTROLS
# Arm name -> (registered bot, research settings of the strategy side).
ARMS = {"solver": ("solver", CarryoverResearch()), "coach": ("solver_adaptive", CarryoverResearch(cap=True))}
HANDS = 200  # per seat orientation
SEED_STARTS = {"development": 4_000_000, "holdout": 20_000_000}  # offsets inside the seed set
OPPONENT_SPAN = 100_000  # each opponent has its own seed range
HAND_RANGES = ((1, 50), (51, 100), (101, 200))
RESAMPLES, STATISTICS_SEED, CONFIDENCE = 2_000, 91_002, 0.95
SAFETY_MARGIN = -25.0
DIAGNOSTICS = ("illegal_actions", "fallback_actions", "solver_fallback_actions", "deal_mismatches")
BACKEND = Path(__file__).resolve().parents[1]
REPOSITORY = BACKEND.parent


def session_config(opponent: str, index: int, setting: str, hands: int = HANDS) -> DuplicateConfig:
    """The deals of one zero-based session. They depend on the opponent, never on the arm."""
    if not 0 <= index < OPPONENT_SPAN // HANDS or not 0 < hands <= HANDS:
        raise ValueError("session index or hands outside the opponent's seed range")
    offset = SEED_STARTS[setting] + OPPONENTS.index(opponent) * OPPONENT_SPAN + index * HANDS
    if setting == "development" and SEED_SETS["development"] + offset + HANDS > SEED_SETS["holdout"]:
        raise ValueError("development seeds would reach the holdout seeds")
    return DuplicateConfig(pairs=1, session_hands=hands, seed_set=setting, seed_offset=offset)


def play_arm(opponent: str, index: int, arm: str, setting: str, hands: int = HANDS) -> dict:
    """Play one arm of one session in both seat orientations."""
    from solver import bot as solver_bot

    # Simulator preflop solves are cached under rounded keys. Starting each arm empty makes the
    # result independent of whatever this process played before.
    with solver_bot._PREFLOP_CACHE_LOCK:
        solver_bot._PREFLOP_CACHE.clear()
    config = session_config(opponent, index, setting, hands)
    strategy, research = ARMS[arm]
    foe = leak_bot_name(opponent, setting) if opponent in LEAK_BOTS else opponent
    started = perf_counter()
    sides = _play_sessions(config, strategy, foe, config.seeds()[0], research=research)
    agents = [side["seats"][0 if seat == "a" else 1] for seat, side in zip("ab", sides)]
    trace = [item.get("instrumentation") or {} for agent in agents for item in agent.decision_trace]
    return {
        "opponent": opponent, "opponent_bot": foe, "session": index, "arm": arm, "strategy": strategy,
        "setting": setting, "hands_per_seat": hands, "first_seed": config.seeds()[0],
        "nets": [side["nets"] for side in sides],
        "deals": [[[*map("".join, holes), "".join(board)] for holes, board in side["deals"]] for side in sides],
        "illegal_actions": sum(side["illegal"] for side in sides),
        "fallback_actions": sum(side["fallback"] for side in sides),
        "solver_fallback_actions": sum(agent.fallback_count for agent in agents),
        "fallback_reasons": sorted({item["reason"] for agent in agents for item in agent.decision_trace if item.get("reason")}),
        "deal_mismatches": sum(not _same_deal(x, y) for x, y in zip(sides[0]["deals"], sides[1]["deals"])),
        "reads_opponent": [agent.exploit for agent in agents],
        "lock_weighting": [agent.lock_weighting for agent in agents],
        "locked_decisions": sum(bool(item.get("locks_applied")) for item in trace),
        "decisions": len(trace),
        "seconds": round(perf_counter() - started, 1),
    }


def _path(root: Path, opponent: str, index: int, arm: str) -> Path:
    return root / opponent / f"session-{index:03d}-{arm}.json"


def _worker(root: str, job: tuple[str, int, str], setting: str, hands: int) -> float:
    path = _path(Path(root), *job)
    record = play_arm(*job, setting, hands)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_summary(path, record)
    return record["seconds"]


def plan_for(setting: str, sessions: int, hands: int, revision: str) -> dict:
    return {"setting": setting, "sessions": sessions, "hands_per_seat": hands, "arms": list(ARMS), "opponents": {
        opponent: {"first_seed": session_config(opponent, 0, setting, hands).seeds()[0],
                   "rate": LEAK_RATES[opponent][setting] if opponent in LEAK_RATES else None}
        for opponent in OPPONENTS}, "revision": revision}


def _git(*arguments: str) -> str:
    return subprocess.run(["git", "-C", str(REPOSITORY), *arguments], check=True, capture_output=True,
                          encoding="utf-8").stdout.strip()


def registered_plan(path: Path) -> tuple[dict, str]:
    """The committed plan. The registration must be committed and the backend code unchanged since."""
    relative = path.resolve().relative_to(REPOSITORY).as_posix()
    commit = _git("log", "-1", "--format=%H", "--", relative)
    if not commit or _git("status", "--porcelain", "--", relative, "backend"):
        raise ValueError("commit the registration and the backend code before the holdout")
    blocks = re.findall(r"(?ms)^```json\s*\n(.*?)^```\s*$", _git("show", f"{commit}:{relative}"))
    if len(blocks) != 1:
        raise ValueError("the registration must contain one JSON plan")
    plan = json.loads(blocks[0])
    if _git("diff", "--name-only", plan["revision"], "HEAD", "--", "backend"):
        raise ValueError("the backend code differs from the registered revision")
    return plan, commit


def run(root: Path, plan: dict, workers: int, registration: str | None = None) -> dict:
    """Play every missing arm. Reports progress and errors only."""
    root.mkdir(parents=True, exist_ok=True)
    log_path = root / "run.log"

    def say(message):
        line = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {message}"
        print(line, flush=True)
        with log_path.open("a", encoding="utf-8") as log:
            print(line, file=log)

    with _exclusive_run(root / "run.lock"):
        saved = root / "plan.json"
        full_plan = {**plan, "registration_commit": registration}
        if saved.exists() and json.loads(saved.read_text(encoding="utf-8")) != full_plan:
            raise ValueError("this folder already belongs to a different plan")
        _save_summary(saved, full_plan)
        # Sessions first, so an early stop leaves every opponent equally covered.
        jobs = [(opponent, index, arm) for index in range(plan["sessions"]) for opponent in plan["opponents"] for arm in ARMS]
        pending = [job for job in jobs if not _path(root, *job).exists()]
        say(f"start pid {os.getpid()} workers {workers}: {len(jobs) - len(pending)}/{len(jobs)} arms already saved")
        for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[name] = "1"
        errors, done, started = [], len(jobs) - len(pending), perf_counter()
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_worker, str(root), job, plan["setting"], plan["hands_per_seat"]): job for job in pending}
            for future in as_completed(futures):
                label = "{} session {} {}".format(*futures[future])
                try:
                    seconds = future.result()
                except Exception as error:  # keep the other sessions; a rerun retries this one
                    errors.append(f"{label}: {type(error).__name__}: {error}")
                    say(f"ERROR {errors[-1]}")
                else:
                    done += 1
                    say(f"{done}/{len(jobs)} {label} in {seconds:.0f} s; elapsed {(perf_counter() - started) / 60:.1f} min")
        say(f"finished: {done}/{len(jobs)} arms, {len(errors)} errors")
    return {"done": done, "planned": len(jobs), "errors": errors}


# ---------------------------------------------------------------------- analysis
def _bb100(chips: float, hands: int) -> float:
    return chips / hands  # 100 hands / 100 chips per big blind


def _arm_rate(record: dict, first: int = 1, last: int | None = None) -> float:
    parts = [nets[first - 1:last] for nets in record["nets"]]
    return _bb100(sum(map(sum, parts)), sum(map(len, parts)))


def _boot(groups: list[list[float]], stream: int = 0) -> dict:
    """Mean of the group means, resampling sessions inside each opponent."""
    rng = random.Random(STATISTICS_SEED + stream)
    draws = [statistics.fmean(statistics.fmean(rng.choices(group, k=len(group))) for group in groups)
             for _ in range(RESAMPLES)]
    interval = _percentile_interval(draws, CONFIDENCE)
    return {"estimate": statistics.fmean(map(statistics.fmean, groups)), "lower": interval["lower"], "upper": interval["upper"]}


def load(root: Path) -> tuple[dict, dict]:
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    records = {}
    for opponent in plan["opponents"]:
        for index in range(plan["sessions"]):
            for arm in ARMS:
                path = _path(root, opponent, index, arm)
                if not path.exists():
                    raise ValueError(f"not finished: {path.name} for {opponent} is missing")
                records[opponent, index, arm] = json.loads(path.read_text(encoding="utf-8"))
    return plan, records


def _between_arm_mismatches(solver: dict, coach: dict) -> int:
    split = lambda deal: ((deal[0], deal[1]), [deal[2][i:i + 2] for i in range(0, len(deal[2]), 2)])
    return sum(not _same_deal(split(x), split(y)) for x_side, y_side in zip(solver["deals"], coach["deals"])
               for x, y in zip(x_side, y_side, strict=True))


def analyse(plan: dict, records: dict) -> dict:
    """Primary and safety verdicts as registered, plus the descriptive tables."""
    sessions = range(plan["sessions"])
    checks = dict.fromkeys(DIAGNOSTICS, 0)
    checks.update(between_arm_deal_mismatches=0, solver_arm_reads=0, coach_arm_wrong_weights=0, wrong_plan=0)
    for (opponent, index, arm), record in records.items():
        for field in DIAGNOSTICS:
            checks[field] += record[field]
        expected = session_config(opponent, index, plan["setting"], plan["hands_per_seat"]).seeds()[0]
        checks["wrong_plan"] += (record["first_seed"] != expected or record["strategy"] != ARMS[arm][0]
                                 or [len(nets) for nets in record["nets"]] != [plan["hands_per_seat"]] * 2)
        if arm == "solver":
            checks["solver_arm_reads"] += any(record["reads_opponent"]) or record["locked_decisions"] > 0
            checks["between_arm_deal_mismatches"] += _between_arm_mismatches(record, records[opponent, index, "coach"])
        else:
            checks["coach_arm_wrong_weights"] += record["lock_weighting"] != ["capped"] * 2 or not all(record["reads_opponent"])

    def differences(opponent, first=1, last=None):
        return [_arm_rate(records[opponent, i, "coach"], first, last) - _arm_rate(records[opponent, i, "solver"], first, last)
                for i in sessions]

    groups = {opponent: differences(opponent) for opponent in plan["opponents"]}
    pools = {"leaky": [name for name in LEAKS if name in groups], "controls": [name for name in CONTROLS if name in groups]}
    primary, safety = (_boot([groups[name] for name in pools[pool]]) for pool in ("leaky", "controls"))
    valid = not any(checks.values())
    primary["verdict"] = "beats GTO-style play" if primary["lower"] > 0 else "worse" if primary["upper"] < 0 else "not proven"
    safety["verdict"] = ("no meaningful harm" if safety["lower"] > SAFETY_MARGIN
                         else "harm" if safety["upper"] < SAFETY_MARGIN else "not proven")
    table = {}
    for stream, opponent in enumerate(plan["opponents"], start=1):
        table[opponent] = {
            **{arm: statistics.fmean(_arm_rate(records[opponent, i, arm]) for i in sessions) for arm in ARMS},
            "difference": _boot([groups[opponent]], stream),
            "session_sd": statistics.stdev(groups[opponent]) if len(sessions) > 1 else None,
            "locked_share": (sum(records[opponent, i, "coach"]["locked_decisions"] for i in sessions)
                             / max(1, sum(records[opponent, i, "coach"]["decisions"] for i in sessions))),
        }
    ranges = {f"{first}-{last}": {
        **{pool: _boot([differences(name, first, last) for name in names], 100 + first) for pool, names in pools.items()},
        "opponents": {name: statistics.fmean(differences(name, first, last)) for name in groups}}
        for first, last in HAND_RANGES if first <= plan["hands_per_seat"]}
    return {"valid": valid, "checks": checks, "primary": primary, "safety": safety, "opponents": table, "hand_ranges": ranges,
            "sessions": plan["sessions"], "hands": sum(len(nets) for record in records.values() for nets in record["nets"]),
            "worker_hours": sum(record["seconds"] for record in records.values()) / 3600}


def main() -> int:
    parser = ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run")
    runner.add_argument("--root", type=Path, required=True)
    runner.add_argument("--setting", choices=tuple(SEED_STARTS), required=True)
    runner.add_argument("--sessions", type=int)
    runner.add_argument("--hands", type=int, default=HANDS)
    runner.add_argument("--registration", type=Path)
    runner.add_argument("--workers", type=int, required=True)
    commands.add_parser("report").add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "report":
        result = analyse(*load(args.root))
        _save_summary(args.root / "analysis.json", result)
        print(json.dumps(result, indent=2))
        return 0
    if args.setting == "holdout":
        if args.registration is None or args.sessions is not None:
            parser.error("the holdout takes its sessions from a committed --registration")
        plan, commit = registered_plan(args.registration)
        if plan != plan_for("holdout", plan["sessions"], HANDS, plan["revision"]):
            parser.error("the registered plan does not match this code")
    else:
        if not args.sessions:
            parser.error("development needs --sessions")
        plan, commit = plan_for("development", args.sessions, args.hands, "development"), None
    status = run(args.root, plan, args.workers, commit)
    return int(status["done"] != status["planned"])


if __name__ == "__main__":
    raise SystemExit(main())
