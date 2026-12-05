"""Run the December 6 development-only memory follow-up and resume its checkpoints.

It separates "fresh every session" into its two parts with a 2 x 2 design (the agent's read
of the opponent and the opponent bot's read of the agent are reset separately) and adds a
60-hand window. Development seeds only; no performance result is printed while it runs.
"""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import re
import subprocess

from .cap_gate import GateArm, _say, run_gate, run_manifest
from .cap_gate_plan import HANDS, RESERVED, SESSIONS, _git, schedule
from .carryover import CarryoverResearch


PLAN = "autopilot/memory-followup-plan-2026-12-06.md"
BLOCKS = 4
OFFSETS = {"expert": 250_000, "range_expert": 252_000}
WINDOW = 60
# Development deals used by earlier studies and tests: the December 4 study (234,000 and
# 236,000), the window and gate tests (230,000, 240,000, 242,000, 244,000) and tonight's
# reset-flag tests (246,000). The schedule must not overlap them.
PRIOR_DEVELOPMENT = ((230_000, 248_000),)
# Every arm uses capped weights in every session, as in the December 5 gate.
ARMS = (
    GateArm("capped_all", True, CarryoverResearch(weights="capped")),
    GateArm("fresh_capped", False, CarryoverResearch(weights="capped")),
    GateArm("agent_reset", True, CarryoverResearch(weights="capped", agent_reset=True)),
    GateArm("opponent_reset", True, CarryoverResearch(weights="capped", opponent_reset=True)),
    GateArm(f"window_{WINDOW}", True, CarryoverResearch(window=WINDOW, weights="capped")),
)
NAMES = tuple(arm.name for arm in ARMS)
# Session 1 must match across all five arms (checked by block_evidence for every block):
# each block starts with empty profiles, a reset of an empty read changes nothing, and 60
# hands per orientation are all kept during session 1. Nothing else follows from the code:
# from session 2 on, every pair of arms differs in at least one side's read, and both the
# solver and the expert-family opponents act on that read.
PARITY = ()


def manifest():
    return {"seed_set": "development", "blocks": BLOCKS, "sessions": SESSIONS, "hands": HANDS,
            "offsets": OFFSETS, "arms": list(NAMES), "window": WINDOW, "weights": "capped"}


def study_schedule():
    return schedule("development", OFFSETS, BLOCKS, (*RESERVED["development"], *PRIOR_DEVELOPMENT))


def load_plan():
    """Require the committed plan at HEAD of a separate, clean worktree outside OneDrive."""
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
    if len(matches) != 1 or json.loads(matches[0]) != manifest():
        raise ValueError("the manifest must match the frozen development schedule")
    return head, study_schedule()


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
        status = run_gate(scratch, blocks, "development", None, None, args.workers, arms=ARMS, label="study",
                          plan_commit=commit, paired_rounds=True, parity=PARITY)
    except Exception as error:
        _say(f"study exit 1: {type(error).__name__}: {error}", log)
        return 1
    code = int(status["complete_blocks"] != len(blocks))
    _say(f"study exit {code}: {status['complete_blocks']}/{len(blocks)} matched blocks, "
         f"{len(status['integrity_errors'])} integrity errors", log)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
