"""Frozen schedule and authorization for the capped-lock holdout."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

from .carryover import CarryoverResearch
from .duplicate_evaluation import DuplicateConfig, SEED_SETS

OPPONENTS = ("expert", "range_expert")
ARMS = ("cap", "saved", "fresh")
SESSIONS = 8
HANDS = 60
BLOCKS = 8
SPAN = SESSIONS * HANDS
REGISTRATION = "autopilot/prereg-cap-locks.md"

# Reserve the historical development and holdout regions, plus the expert-family test.
RESERVED = {"development": ((0, 200_000),), "holdout": ((0, 9_000_000), (9_010_000, 9_012_880))}


@dataclass(frozen=True)
class Block:
    opponent: str
    index: int
    offset: int

    def config(self, seed_set):
        return DuplicateConfig(pairs=SESSIONS, session_hands=HANDS, seed_set=seed_set, seed_offset=self.offset)


def schedule(seed_set, starts, blocks):
    if set(starts) != set(OPPONENTS) or type(blocks) is not int or blocks < 1:
        raise ValueError("the schedule requires both opponents and at least one block each")
    ranges = list(RESERVED[seed_set])
    result = []
    for opponent in OPPONENTS:
        start = starts[opponent]
        if type(start) is not int or start < 0:
            raise ValueError("block offsets must be nonnegative integers")
        for index in range(1, blocks + 1):
            offset = start + (index - 1) * SPAN
            if any(offset < end and begin < offset + SPAN for begin, end in ranges):
                raise ValueError(f"overlapping {seed_set} seed range at offset {offset}")
            if seed_set == "development" and offset + SPAN > SEED_SETS["holdout"] - SEED_SETS["development"]:
                raise ValueError("development offsets extend into holdout seeds")
            result.append(Block(opponent, index, offset))
            ranges.append((offset, offset + SPAN))
    return result


def _git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], check=True, encoding="utf-8", capture_output=True)
    return result.stdout.strip()


def load_registration(path):
    """Require the committed registration as HEAD of the separate, clean worktree."""
    if path is None:
        raise ValueError("the holdout requires a committed --registration")
    root = Path(__file__).resolve().parents[2]
    if path.resolve() != (root / REGISTRATION).resolve():
        raise ValueError("the registration must be at its canonical path in the running worktree")
    try:
        head = _git(root, "rev-parse", "HEAD")
        git_dir = _git(root, "rev-parse", "--absolute-git-dir")
        common_dir = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if git_dir == common_dir or "onedrive" in str(root).casefold():
            raise ValueError("the holdout requires a separate worktree outside OneDrive")
        if _git(root, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError("the holdout worktree must be clean")
        if _git(root, "log", "-1", "--format=%H", "--", REGISTRATION) != head:
            raise ValueError("HEAD must be the registration commit")
        committed = _git(root, "show", f"{head}:{REGISTRATION}")
        source = _git(root, "rev-parse", "HEAD^")
    except subprocess.CalledProcessError as error:
        raise ValueError("cannot verify the committed registration") from error
    matches = re.findall(r"(?ms)^\x60\x60\x60json\s*\n(.*?)^\x60\x60\x60\s*$", committed)
    if len(matches) != 1:
        raise ValueError("the registration must contain one JSON seed manifest")
    manifest = json.loads(matches[0])
    expected = {"source_revision": source, "seed_set": "holdout", "blocks": BLOCKS,
                "sessions": SESSIONS, "hands": HANDS}
    if any(manifest.get(key) != value for key, value in expected.items()):
        raise ValueError("the manifest must match the frozen source and holdout protocol")
    if _git(root, "diff", "--name-only", source, head) != REGISTRATION:
        raise ValueError("the registration commit may only add the registration")
    return head, schedule("holdout", manifest["offsets"], BLOCKS)


def authorize_arm(path, config, opponent, name, profile_dir, research):
    commit, blocks = load_registration(path)
    if (name not in ARMS or bool(profile_dir) != (name != "fresh")
            or research != CarryoverResearch(cap=name == "cap")
            or not any(block.opponent == opponent and block.config("holdout") == config for block in blocks)):
        raise ValueError("the requested arm does not match the committed holdout schedule")
    return commit
