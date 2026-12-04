"""Run the December 4 development-only memory study and resume its checkpoints."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import re
import subprocess

from .cap_gate import GateArm, _say, run_gate, run_manifest
from .cap_gate_plan import HANDS, SESSIONS, _git, schedule
from .carryover import CarryoverResearch


PLAN = "autopilot/memory-study-plan-2026-12-04.md"
BLOCKS = 4
OFFSETS = {"expert": 234_000, "range_expert": 236_000}
ARMS = (
    GateArm("capped_all", True, CarryoverResearch(weights="capped"), opening_weights="capped"),
    GateArm("fresh_capped", False, CarryoverResearch(weights="capped"), opening_weights="capped"),
    GateArm("fresh_confidence", False, CarryoverResearch(weights="confidence"), opening_weights="capped"),
    GateArm("window_120", True, CarryoverResearch(window=120, weights="capped"), opening_weights="capped"),
    GateArm("window_240", True, CarryoverResearch(window=240, weights="capped"), opening_weights="capped"),
    GateArm("low_all", True, CarryoverResearch(weights="low"), opening_weights="capped"),
)


def load_plan():
    root = Path(__file__).resolve().parents[2]
    try:
        head = _git(root, "rev-parse", "HEAD")
        git_dir = _git(root, "rev-parse", "--absolute-git-dir")
        common_dir = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if git_dir == common_dir or "onedrive" in str(root).casefold():
            raise ValueError("the study requires a separate worktree outside OneDrive")
        if _git(root, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError("the study worktree must be clean")
        if _git(root, "log", "-1", "--format=%H", "--", PLAN) != head:
            raise ValueError("HEAD must be the committed study plan")
        committed = _git(root, "show", f"{head}:{PLAN}")
    except subprocess.CalledProcessError as error:
        raise ValueError("cannot verify the committed study plan") from error
    matches = re.findall(r"(?ms)^\x60\x60\x60json\s*\n(.*?)^\x60\x60\x60\s*$", committed)
    expected = {"seed_set": "development", "blocks": BLOCKS, "sessions": SESSIONS, "hands": HANDS,
                "offsets": OFFSETS, "arms": [spec.name for spec in ARMS], "opening_weights": "capped"}
    if len(matches) != 1 or json.loads(matches[0]) != expected:
        raise ValueError("the manifest must match the frozen development schedule")
    return head, schedule("development", OFFSETS, BLOCKS)


def study_manifest(commit, blocks):
    return run_manifest(blocks, "development", None, ARMS, commit)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    log = scratch / "study.log"
    try:
        if os.environ.get("OPENBLAS_NUM_THREADS") != "1":
            raise ValueError("set OPENBLAS_NUM_THREADS=1 before starting the study")
        commit, blocks = load_plan()
        status = run_gate(scratch, blocks, "development", None, None, args.workers,
                          arms=ARMS, label="study", plan_commit=commit, paired_rounds=True)
    except Exception as error:
        _say(f"study exit 1: {type(error).__name__}: {error}", log)
        return 1
    code = int(status["complete_blocks"] != len(blocks))
    _say(f"study exit {code}: {status['complete_blocks']}/{len(blocks)} matched blocks", log)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
