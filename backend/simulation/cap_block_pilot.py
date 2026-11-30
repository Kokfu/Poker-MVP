"""Run independent development blocks for the capped-lock planning pilot."""

from argparse import ArgumentParser
from datetime import datetime
import json
from pathlib import Path
from statistics import mean, stdev
import subprocess
import sys

from .agent_cli import _exclusive_run, _save_summary
from .carryover_analysis import _paired_deltas
from .duplicate_evaluation import SEED_SETS
from .evaluation import bootstrap_interval


SESSIONS = 8
HANDS = 60
ARMS = ("saved", "fresh", "cap")


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _stamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _run_arm(directory, opponent, offset, arm):
    directory.mkdir(parents=True, exist_ok=True)
    summary = directory / f"{arm}.summary.json"
    failed = directory / "failed"
    if summary.is_file():
        return _read(summary)
    if failed.is_file():
        return None

    command = [sys.executable, "-m", "simulation.agent_cli", "--run", arm, "--opponent", opponent,
               "--seed-offset", str(offset), "--sessions", str(SESSIONS), "--session-hands", str(HANDS),
               "--output-dir", str(directory), "--progress"]
    if arm == "fresh":
        checkpoint = directory / f"{arm}.jsonl"
    else:
        profiles = directory / "profiles"
        command += ["--profile-dir", str(profiles)]
        checkpoint = profiles / f"{opponent}.profile.json"
    if arm == "cap":
        command.append("--cap")

    with (directory / "run.log").open("a", encoding="utf-8") as log:
        for attempt in range(1, 3):
            arguments = command + (["--resume"] if checkpoint.is_file() else [])
            started = f"{_stamp()} {opponent} {offset} {arm} attempt {attempt} start"
            print(started, flush=True)
            print(started, file=log, flush=True)
            result = subprocess.run(arguments, stdout=log, stderr=subprocess.STDOUT, check=False)
            finished = f"{_stamp()} {opponent} {offset} {arm} attempt {attempt} exit {result.returncode}"
            print(finished, file=log, flush=True)
            print(finished, flush=True)
            if result.returncode == 0:
                return _read(summary)
    failed.touch()
    return None


def block_result(arms):
    # Check first-session parity between saved and fresh and verify all diagnostics.
    _paired_deltas(arms["saved"], arms["fresh"])
    against_saved, _ = _paired_deltas(arms["cap"], arms["saved"])
    against_fresh, _ = _paired_deltas(arms["cap"], arms["fresh"])
    return {
        "cap_minus_saved_all": mean(against_saved),
        "cap_minus_fresh_all": mean(against_fresh),
        "cap_minus_saved_after_first": mean(against_saved[1:]),
        "cap_minus_fresh_after_first": mean(against_fresh[1:]),
    }


def summarize_blocks(rows):
    if not rows:
        return {}
    result = {}
    for statistic in rows[0]["effects"]:
        values = [row["effects"][statistic] for row in rows]
        result[statistic] = {
            "bb_per_100": mean(values),
            "block_stdev": stdev(values) if len(values) > 1 else None,
            "interval": bootstrap_interval(values, resamples=2000, statistics_seed=91002) if len(values) > 1 else None,
        }
    return result


def pool_pilots(reports):
    """Pool completed blocks from disjoint development schedules of one opponent."""
    first, *additional = sorted(reports, key=lambda report: report["first_offset"])
    matching = ("opponent", "sessions", "session_hands", "arms")
    span = first["sessions"] * first["session_hands"]
    previous_end = first["first_offset"]
    rows = []
    for report in (first, *additional):
        if any(report[key] != first[key] for key in matching):
            raise ValueError("pilot protocols must match")
        offset = report["first_offset"]
        if offset < previous_end:
            raise ValueError("pilot schedules share development seeds")
        previous_end = offset + report["blocks"] * span
        seen = set()
        for row in report["completed_blocks"]:
            index = row["block"] - 1
            if index in seen or not 0 <= index < report["blocks"] or row["seed_offset"] != offset + index * span:
                raise ValueError("completed block has invalid schedule metadata")
            seen.add(index)
            rows.append(row)
    rows.sort(key=lambda row: row["seed_offset"])
    return {
        "opponent": first["opponent"], "blocks": len(rows),
        "schedule_offsets": [first["first_offset"], *[report["first_offset"] for report in additional]],
        "effects": summarize_blocks(rows),
    }


def run_pilot(root, opponent, first_offset, blocks):
    plan = {"opponent": opponent, "first_offset": first_offset, "blocks": blocks, "sessions": SESSIONS,
            "session_hands": HANDS, "arms": list(ARMS)}
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "plan.json"
    if manifest.exists():
        if _read(manifest) != plan:
            raise ValueError("the scratch directory belongs to a different block plan")
    else:
        _save_summary(manifest, plan)
    results, failures = [], []
    paused = False
    for index in range(blocks):
        offset = first_offset + index * SESSIONS * HANDS
        summaries = {}
        for arm in ARMS:
            if (root / "pause").exists():
                paused = True
                break
            summary = _run_arm(root / f"block-{index + 1:02d}" / arm, opponent, offset, arm)
            if summary is None:
                failures.append({"block": index + 1, "arm": arm})
            else:
                summaries[arm] = summary
        if paused:
            break
        if len(summaries) == len(ARMS):
            results.append({"block": index + 1, "seed_offset": offset, "effects": block_result(summaries)})
    report = {**plan, "paused": paused, "completed_blocks": results, "failed_arms": failures,
              "effects": summarize_blocks(results)}
    _save_summary(root / "pilot.summary.json", report)
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--opponent", choices=("expert", "range_expert"), required=True)
    parser.add_argument("--seed-offset", type=int, required=True)
    parser.add_argument("--blocks", type=int, default=4)
    args = parser.parse_args()
    if args.blocks < 1 or args.seed_offset < 0:
        parser.error("blocks must be positive and seed-offset must be nonnegative")
    limit = SEED_SETS["holdout"] - SEED_SETS["development"]
    if args.seed_offset + args.blocks * SESSIONS * HANDS > limit:
        parser.error("pilot blocks must stay within development seeds")
    args.scratch.mkdir(parents=True, exist_ok=True)
    with _exclusive_run(args.scratch / "pilot.lock"):
        report = run_pilot(args.scratch, args.opponent, args.seed_offset, args.blocks)
    print(f"{_stamp()} {len(report['completed_blocks'])}/{args.blocks} complete paired blocks, "
          f"{len(report['failed_arms'])} failed arms, paused={report['paused']}", flush=True)


if __name__ == "__main__":
    main()
