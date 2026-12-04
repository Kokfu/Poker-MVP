"""Run or resume the registered December 5 holdout gate: `window_120` against `capped_all`.

The arms play exactly as in the December 4 development study (`simulation.memory_study`),
through the same paired-round block runner. The holdout protections are those of the
December 2 gate: a registration committed alone at HEAD of a separate, clean worktree
outside OneDrive, frozen offsets checked against every earlier holdout range, and refusal
to rerun or extend a finished holdout. No performance result is printed while it runs.
"""

from argparse import ArgumentParser
import os
from pathlib import Path

from .cap_gate import GateArm, _say, run_gate, run_manifest
from .cap_gate_plan import (CAP_GATE_RANGES, CAP_GATE_RESERVED, HANDS, SESSIONS, WINDOW_GATE_RANGES,
                            committed_manifest, schedule)
from .carryover import CarryoverResearch

REGISTRATION = "autopilot/prereg-window-120.md"
BLOCKS = 8
OFFSETS = {"expert": 9_040_000, "range_expert": 9_060_000}
# Every holdout range used before this gate. The gate's own ranges are reserved for later gates.
PRIOR_RESERVED = (*CAP_GATE_RESERVED, *CAP_GATE_RANGES)
WINDOW = 120
# All arms use capped weights in every session, including session 1. This equals the December 4
# study's capped opening: there, session 1 replaced the arm's weights with "capped".
ARMS = (
    GateArm("window_120", True, CarryoverResearch(window=WINDOW, weights="capped")),
    GateArm("capped_all", True, CarryoverResearch(weights="capped")),
    GateArm("fresh_capped", False, CarryoverResearch(weights="capped")),
)
NAMES = tuple(arm.name for arm in ARMS)
# Session 1 must match across all arms (checked by block_evidence). The window drops nothing
# until 120 hands per orientation are stored, so sessions 1 and 2 must also match between
# the candidate and the baseline.
PARITY = ((2, ("window_120", "capped_all")),)


def manifest_template(source_revision):
    """The JSON manifest the registration must contain, exactly."""
    return {"source_revision": source_revision, "seed_set": "holdout", "blocks": BLOCKS,
            "sessions": SESSIONS, "hands": HANDS, "offsets": OFFSETS, "arms": list(NAMES),
            "window": WINDOW, "weights": "capped"}


def gate_schedule():
    blocks = schedule("holdout", OFFSETS, BLOCKS, PRIOR_RESERVED)
    own = sorted((block.offset, block.offset + SESSIONS * HANDS) for block in blocks)
    # The frozen offsets must be exactly the ranges reserved in code for this gate.
    if (own[0][0], own[BLOCKS - 1][1]) != WINDOW_GATE_RANGES[0] or (own[BLOCKS][0], own[-1][1]) != WINDOW_GATE_RANGES[1]:
        raise ValueError("the frozen offsets do not match the ranges reserved for this gate")
    return blocks


def load_registration(path):
    """Require the committed registration at HEAD of the separate, clean worktree."""
    head, manifest = committed_manifest(path, REGISTRATION)
    if manifest != manifest_template(manifest.get("source_revision")):
        raise ValueError("the manifest must match the frozen holdout protocol")
    return head, gate_schedule()


def authorize_arm(path, config, opponent, name, profile_dir, research):
    commit, blocks = load_registration(path)
    specs = {spec.name: spec for spec in ARMS}
    spec = specs.get(name)
    if (spec is None or bool(profile_dir) != spec.persistent or research != spec.research
            or not any(block.opponent == opponent and block.config("holdout") == config for block in blocks)):
        raise ValueError("the requested arm does not match the committed holdout schedule")
    return commit


def gate_manifest(commit, blocks):
    return run_manifest(blocks, "holdout", commit, ARMS, commit)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--registration", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    log = scratch / "gate.log"
    try:
        if os.environ.get("OPENBLAS_NUM_THREADS") != "1":
            raise ValueError("set OPENBLAS_NUM_THREADS=1 before starting the gate")
        commit, blocks = load_registration(args.registration)
        status = run_gate(scratch, blocks, "holdout", args.registration, commit, args.workers,
                          arms=ARMS, label="gate", plan_commit=commit, paired_rounds=True, parity=PARITY)
    except Exception as error:
        _say(f"gate exit 1: {type(error).__name__}: {error}", log)
        return 1
    code = int(status["complete_blocks"] != len(blocks))
    _say(f"gate exit {code}: {status['complete_blocks']}/{len(blocks)} matched blocks, "
         f"{len(status['integrity_errors'])} integrity errors", log)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

