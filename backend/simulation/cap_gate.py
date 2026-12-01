"""Run or resume registered capped-lock blocks without printing performance results."""

from argparse import ArgumentParser
from dataclasses import asdict
from datetime import datetime
import json
from multiprocessing import get_context
from multiprocessing.connection import wait
import os
from pathlib import Path
from time import sleep, time

from .agent_cli import RunAlreadyOpen, _exclusive_run, _save_summary, run_sessions
from .cap_gate_plan import ARMS, OPPONENTS, Block, load_registration, schedule
from .carryover import CarryoverResearch

DIAGNOSTICS = ("illegal_actions", "fallback_actions", "solver_fallback_actions", "deal_mismatches")


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _say(message, log_path=None):
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    line = f"{stamp} {message}"
    if log_path is not None:
        with log_path.open("a", encoding="utf-8") as log:
            print(line, file=log)
    print(line, flush=True)


def _arm_path(root, block, arm):
    return root / block.opponent / f"block-{block.index:02d}" / arm


def _run_arm(directory, block, arm, seed_set, registration):
    directory.mkdir(parents=True, exist_ok=True)
    summary = directory / f"{arm}.summary.json"
    failures = directory / "failures.json"
    if summary.exists():
        return
    profile_dir = None if arm == "fresh" else directory / "profiles"
    checkpoint = (profile_dir / f"{block.opponent}.profile.json" if profile_dir
                  else directory / f"{arm}.jsonl")
    previous = _read(failures) if failures.exists() else []
    for attempt in range(len(previous) + 1, 3):
        name = f"{block.opponent} block {block.index:02d} {arm} attempt {attempt}"
        _say(f"{name} start")
        try:
            run_sessions(directory, arm, block.opponent, block.config(seed_set),
                         resume=checkpoint.exists(), progress=True, profile_dir=profile_dir,
                         research=CarryoverResearch(cap=arm == "cap"), registration=registration,
                         common_opening=arm == "cap")
        except Exception as error:
            previous.append(f"{type(error).__name__}: {error}")
            _save_summary(failures, previous)
            _say(f"{name} exit error: {previous[-1]}")
        else:
            _say(f"{name} exit 0")
            break


def _block_path(root, block):
    return _arm_path(root, block, ARMS[0]).parent


def _run_block(root, block, seed_set, registration):
    directory = _block_path(root, block)
    directory.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            with _exclusive_run(directory / "block.lock"):
                for arm in ARMS:
                    _run_arm(_arm_path(root, block, arm), block, arm, seed_set, registration)
            return
        except RunAlreadyOpen:
            # A worker may outlive a terminated supervisor on Windows.
            sleep(2)


def _first_pair(directory, block, arm):
    if arm == "fresh":
        with (directory / "fresh.jsonl").open(encoding="utf-8") as ledger:
            next(ledger)
            pair = json.loads(next(ledger))
        pair.pop("session")
        return pair
    return _read(directory / "profiles" / f"{block.opponent}.profile.json")["runs"][arm]["sessions"][0]


def block_evidence(root, block, seed_set, commit):
    """Verify arm metadata and return its completed matched rows, if available."""
    reports = {}
    first = []
    config = block.config(seed_set)
    for arm in ARMS:
        directory = _arm_path(root, block, arm)
        summary = directory / f"{arm}.summary.json"
        if not summary.exists():
            return None
        report = _read(summary)
        if (report["configuration"] != config.as_dict() or report.get("registration_commit") != commit
                or report["opponent"] != block.opponent or report["agent"] != "solver_adaptive"
                or bool(report.get("persistent_learning")) != (arm != "fresh")
                or bool(report.get("common_opening")) != (arm == "cap")
                or bool(report.get("research")) != (arm == "cap")):
            raise ValueError("arm evidence does not match the frozen plan")
        if arm != "fresh" and report["profile_hands"]["initial"] != {"a": 0, "b": 0}:
            raise ValueError("each block must start with empty profiles")
        if (report["sessions"] != config.pairs or report["hands"] != 2 * config.pairs * config.session_hands
                or report["solver_fallback_coverage_sessions"] != config.pairs
                or [(row["session"], row["hands"]) for row in report["by_session"]]
                != [(i, 2 * config.session_hands) for i in range(1, config.pairs + 1)]):
            raise ValueError("arm evidence does not cover the full schedule")
        first.append(_first_pair(directory, block, arm))
        reports[arm] = report
    if first[0] != first[1] or first[0] != first[2]:
        raise ValueError("first-session outcomes differ across arms")
    return reports


def _status(root, blocks, seed_set, commit, pending, elapsed):
    opponents = {opponent: {arm: {"blocks": 0, "hands": 0, "failed": 0,
                                **dict.fromkeys(DIAGNOSTICS, 0)} for arm in ARMS}
                 for opponent in OPPONENTS}
    errors = []
    complete = 0
    for block in blocks:
        crashes = _block_path(root, block) / "worker-crashes.json"
        block_failed = crashes.exists() and len(_read(crashes)) >= 2
        if block_failed:
            errors.append(f"{block.opponent} block {block.index}: worker exited twice")
        for arm in ARMS:
            directory = _arm_path(root, block, arm)
            summary = directory / f"{arm}.summary.json"
            failures = directory / "failures.json"
            totals = opponents[block.opponent][arm]
            if summary.exists():
                report = _read(summary)
                totals["blocks"] += 1
                totals["hands"] += report["hands"]
                for field in DIAGNOSTICS:
                    totals[field] += report[field]
            elif block_failed or failures.exists() and len(_read(failures)) == 2:
                totals["failed"] += 1
                if failures.exists() and any("deal mismatch" in error for error in _read(failures)):
                    totals["deal_mismatches"] += 1
        try:
            complete += block_evidence(root, block, seed_set, commit) is not None
        except (OSError, ValueError, KeyError, IndexError, StopIteration) as error:
            errors.append(f"{block.opponent} block {block.index}: {error}")
    report = {"registration_commit": commit, "seed_set": seed_set, "complete_blocks": complete,
              "planned_blocks": len(blocks), "opponents": opponents, "integrity_errors": errors,
              "finished": not pending, "elapsed_seconds": round(elapsed, 2)}
    _save_summary(root / "status.json", report)
    return report


def run_gate(root, blocks, seed_set, registration, commit, workers):
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "plan.json"
    plan = {"registration_commit": commit, "seed_set": seed_set, "blocks": [asdict(block) for block in blocks]}
    with _exclusive_run(root / "gate.lock"):
        if manifest.exists() and _read(manifest) != plan:
            raise ValueError("scratch directory already belongs to a different plan")
        if (root / "status.json").exists() and _read(root / "status.json")["finished"]:
            if seed_set == "holdout":
                raise ValueError("the registered holdout already finished")
            return _read(root / "status.json")
        started_path = root / "started.json"
        if not manifest.exists():
            _save_summary(manifest, plan)
        if not started_path.exists():
            _save_summary(started_path, time())
        _save_summary(root / "pid.json", os.getpid())
        started = _read(started_path)
        log = root / "gate.log"
        _say(f"gate start PID {os.getpid()} seed set {seed_set} registration {commit} workers {workers}", log)
        return _supervise(root, blocks, seed_set, registration, commit, workers, started, log)


def _supervise(root, blocks, seed_set, registration, commit, workers, started, log):
    context = get_context("spawn")
    # Interleave opponents for comparable observation windows in progress updates.
    pending = sorted(blocks, key=lambda block: (block.index, block.opponent))
    active = {}
    last_arms = -1
    while pending or active:
        while pending and len(active) < workers:
            block = pending.pop(0)
            directory = _block_path(root, block)
            directory.mkdir(parents=True, exist_ok=True)
            crashes = directory / "worker-crashes.json"
            if crashes.exists() and len(_read(crashes)) >= 2:
                continue
            process = context.Process(target=_run_block, args=(root, block, seed_set, registration))
            process.start()
            active[process.sentinel] = (process, block, crashes)
        completed = wait(list(active), timeout=60) if active else []
        for sentinel in completed:
            process, block, crashes = active.pop(sentinel)
            process.join()
            if process.exitcode != 0:
                attempts = _read(crashes) if crashes.exists() else []
                attempts.append(process.exitcode)
                _save_summary(crashes, attempts)
                _say(f"{block.opponent} block {block.index:02d} worker exit {process.exitcode} "
                     f"on attempt {len(attempts)}", log)
                if len(attempts) < 2:
                    pending.insert(0, block)
            process.close()
        status = _status(root, blocks, seed_set, commit, active or pending, time() - started)
        arms = sum(row["blocks"] for group in status["opponents"].values() for row in group.values())
        if completed or arms != last_arms:
            last_arms = arms
            _say(f"gate progress {status['complete_blocks']}/{len(blocks)} matched blocks, "
                 f"{arms}/{len(blocks) * len(ARMS)} arms and {len(status['integrity_errors'])} integrity errors", log)
    return status


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--seed-set", choices=("development", "holdout"), default="development")
    parser.add_argument("--registration", type=Path)
    parser.add_argument("--development-offsets", nargs=2, type=int, metavar=("EXPERT", "RANGE_EXPERT"))
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    try:
        if os.environ.get("OPENBLAS_NUM_THREADS") != "1":
            raise ValueError("set OPENBLAS_NUM_THREADS=1 before starting the gate")
        if args.seed_set == "holdout":
            if args.development_offsets:
                raise ValueError("the committed registration fixes the holdout offsets")
            commit, blocks = load_registration(args.registration)
        else:
            if args.registration or not args.development_offsets:
                raise ValueError("development timing requires --development-offsets for both opponents")
            commit = None
            blocks = schedule("development", dict(zip(OPPONENTS, args.development_offsets, strict=True)), 1)
        status = run_gate(args.scratch.resolve(), blocks, args.seed_set, args.registration, commit, args.workers)
    except Exception as error:
        log = args.scratch / "gate.log"
        _say(f"gate exit 1: {type(error).__name__}: {error}", log if log.is_file() else None)
        return 1
    code = int(status["complete_blocks"] != len(blocks))
    _say(f"gate exit {code}: {status['complete_blocks']}/{len(blocks)} matched blocks", args.scratch / "gate.log")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
