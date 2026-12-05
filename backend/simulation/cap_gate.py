"""Run or resume registered capped-lock blocks without printing performance results."""

from argparse import ArgumentParser
from dataclasses import asdict, dataclass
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


@dataclass(frozen=True)
class GateArm:
    name: str
    persistent: bool
    research: CarryoverResearch = CarryoverResearch()
    common_opening: bool = False
    opening_weights: str | None = None


CAP_ARMS = tuple(GateArm(name, name != "fresh", CarryoverResearch(cap=name == "cap"),
                         common_opening=name == "cap") for name in ARMS)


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
    return _block_path(root, block) / arm


def _run_arm(directory, block, spec, seed_set, registration):
    arm = spec.name
    directory.mkdir(parents=True, exist_ok=True)
    summary = directory / f"{arm}.summary.json"
    failures = directory / "failures.json"
    if summary.exists():
        return
    profile_dir = directory / "profiles" if spec.persistent else None
    checkpoint = (profile_dir / f"{block.opponent}.profile.json" if profile_dir
                  else directory / f"{arm}.jsonl")
    previous = _read(failures) if failures.exists() else []
    for attempt in range(len(previous) + 1, 3):
        name = f"{block.opponent} block {block.index:02d} {arm} attempt {attempt}"
        _say(f"{name} start")
        try:
            run_sessions(directory, arm, block.opponent, block.config(seed_set),
                         resume=checkpoint.exists(), progress=True, profile_dir=profile_dir,
                         research=spec.research, registration=registration,
                         common_opening=spec.common_opening, opening_weights=spec.opening_weights)
        except Exception as error:
            previous.append(f"{type(error).__name__}: {error}")
            _save_summary(failures, previous)
            _say(f"{name} exit error: {previous[-1]}")
        else:
            _say(f"{name} exit 0")
            break


def _block_path(root, block):
    return root / block.opponent / f"block-{block.index:02d}"


def _run_block(root, block, seed_set, registration, arms=CAP_ARMS):
    directory = _block_path(root, block)
    directory.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            with _exclusive_run(directory / "block.lock"):
                for spec in arms:
                    _run_arm(_arm_path(root, block, spec.name), block, spec, seed_set, registration)
            return
        except RunAlreadyOpen:
            # A worker may outlive a terminated supervisor on Windows.
            sleep(2)


def _session_record(directory, block, spec, index=0):
    """Return the saved record of the zero-based session `index` for one arm."""
    if not spec.persistent:
        with (directory / f"{spec.name}.jsonl").open(encoding="utf-8") as ledger:
            next(ledger)
            for _ in range(index):
                next(ledger)
            pair = json.loads(next(ledger))
        pair.pop("session")
        return pair
    return _read(directory / "profiles" / f"{block.opponent}.profile.json")["runs"][spec.name]["sessions"][index]


def _first_pair(directory, block, spec):
    return _session_record(directory, block, spec)


def block_evidence(root, block, seed_set, commit, arms=CAP_ARMS, parity=()):
    """Verify arm metadata and return its completed matched rows, if available.

    `parity` lists extra (sessions, arm names) requirements: those arms must have
    identical records in each of the first `sessions` sessions."""
    reports = {}
    first = []
    config = block.config(seed_set)
    for spec in arms:
        arm = spec.name
        directory = _arm_path(root, block, arm)
        summary = directory / f"{arm}.summary.json"
        if not summary.exists():
            return None
        report = _read(summary)
        if (report["configuration"] != config.as_dict() or report.get("registration_commit") != commit
                or report["opponent"] != block.opponent or report["agent"] != "solver_adaptive"
                or bool(report.get("persistent_learning")) != spec.persistent
                or bool(report.get("common_opening")) != spec.common_opening
                or report.get("opening_weights") != spec.opening_weights
                or report.get("research") != (spec.research.checkpoint_settings() if spec.research else None)):
            raise ValueError("arm evidence does not match the frozen plan")
        if spec.persistent and report["profile_hands"]["initial"] != {"a": 0, "b": 0}:
            raise ValueError("each block must start with empty profiles")
        if (report["sessions"] != config.pairs or report["hands"] != 2 * config.pairs * config.session_hands
                or report["solver_fallback_coverage_sessions"] != config.pairs
                or [(row["session"], row["hands"]) for row in report["by_session"]]
                != [(i, 2 * config.session_hands) for i in range(1, config.pairs + 1)]):
            raise ValueError("arm evidence does not cover the full schedule")
        if spec.persistent:
            retained = min(config.pairs * config.session_hands, spec.research.window or config.pairs * config.session_hands)
            if spec.research.agent_reset:
                retained = config.session_hands
            if report["profile_hands"]["final"] != dict.fromkeys(("a", "b"), retained):
                raise ValueError("final counts do not match the arm's profile history")
        first.append(_first_pair(directory, block, spec))
        reports[arm] = report
    if any(record != first[0] for record in first[1:]):
        raise ValueError("first-session outcomes differ across arms")
    specs = {spec.name: spec for spec in arms}
    for sessions, names in parity:
        for index in range(sessions):
            records = [_session_record(_arm_path(root, block, name), block, specs[name], index) for name in names]
            if any(record != records[0] for record in records[1:]):
                raise ValueError(f"session-{index + 1} outcomes differ across {', '.join(names)}")
    return reports


def _status(root, blocks, seed_set, commit, pending, elapsed, arms=CAP_ARMS, parity=()):
    opponents = {opponent: {arm: {"blocks": 0, "hands": 0, "failed": 0,
                                **dict.fromkeys(DIAGNOSTICS, 0)} for arm in (spec.name for spec in arms)}
                 for opponent in OPPONENTS}
    errors = []
    complete = 0
    for block in blocks:
        crashes = _block_path(root, block) / "worker-crashes.json"
        block_failed = crashes.exists() and len(_read(crashes)) >= 2
        if block_failed:
            errors.append(f"{block.opponent} block {block.index}: worker exited twice")
        for spec in arms:
            arm = spec.name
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
            complete += block_evidence(root, block, seed_set, commit, arms, parity) is not None
        except (OSError, ValueError, KeyError, IndexError, StopIteration) as error:
            errors.append(f"{block.opponent} block {block.index}: {error}")
    report = {"registration_commit": commit, "seed_set": seed_set, "complete_blocks": complete,
              "planned_blocks": len(blocks), "opponents": opponents, "integrity_errors": errors,
              "finished": not pending, "elapsed_seconds": round(elapsed, 2)}
    _save_summary(root / "status.json", report)
    return report


def run_manifest(blocks, seed_set, commit, arms, plan_commit):
    plan = {"registration_commit": commit, "seed_set": seed_set, "blocks": [asdict(block) for block in blocks]}
    if plan_commit is not None:
        plan.update(plan_commit=plan_commit, arms=[asdict(spec) for spec in arms])
    return plan


def run_gate(root, blocks, seed_set, registration, commit, workers, *, arms=CAP_ARMS, label="gate",
             plan_commit=None, paired_rounds=False, parity=()):
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "plan.json"
    plan = run_manifest(blocks, seed_set, commit, arms, plan_commit)
    with _exclusive_run(root / f"{label}.lock"):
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
        log = root / f"{label}.log"
        _say(f"{label} start PID {os.getpid()} seed set {seed_set} revision {plan_commit or commit} workers {workers}", log)
        return _supervise(root, blocks, seed_set, registration, commit, workers, started, log, arms, label,
                          paired_rounds, parity)


def _supervise(root, blocks, seed_set, registration, commit, workers, started, log, arms=CAP_ARMS,
               label="gate", paired_rounds=False, parity=()):
    context = get_context("spawn")
    # Interleave opponents for comparable observation windows in progress updates.
    pending = sorted(blocks, key=lambda block: (block.index, block.opponent))
    active = {}
    last_arms = -1
    while pending or active:
        while pending and len(active) < workers:
            if paired_rounds and any(block.index < pending[0].index for _, block, _ in active.values()):
                break
            block = pending.pop(0)
            directory = _block_path(root, block)
            directory.mkdir(parents=True, exist_ok=True)
            crashes = directory / "worker-crashes.json"
            if crashes.exists() and len(_read(crashes)) >= 2:
                continue
            process = context.Process(target=_run_block, args=(root, block, seed_set, registration, arms))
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
        status = _status(root, blocks, seed_set, commit, active or pending, time() - started, arms, parity)
        done = sum(row["blocks"] for group in status["opponents"].values() for row in group.values())
        if completed or done != last_arms:
            last_arms = done
            _say(f"{label} progress {status['complete_blocks']}/{len(blocks)} matched blocks, "
                 f"{done}/{len(blocks) * len(arms)} arms and {len(status['integrity_errors'])} integrity errors", log)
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
