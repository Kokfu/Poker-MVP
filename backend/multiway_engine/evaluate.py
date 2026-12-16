"""Independent duplicate-deal evaluation for the multiway study baselines."""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile
from typing import Callable

import numpy as np

from poker_analyzer import FULL_DECK

from .bots import BASELINES, choose, passive
from .engine import MultiwayHand

REPORT_TYPE = "multiway-rotation-report 1.0"
CHECKPOINT_TYPE = "multiway-rotation-checkpoint 1.0"
POSITIONS = {
    3: ("BTN", "SB", "BB"),
    4: ("BTN", "SB", "BB", "CO"),
    5: ("BTN", "SB", "BB", "UTG", "CO"),
    6: ("BTN", "SB", "BB", "UTG", "HJ", "CO"),
}


@dataclass(frozen=True, slots=True)
class Configuration:
    seats: int
    candidate: str
    minimum_hands: int
    seed: int
    roster: tuple[str, ...]
    starting_stack: int = 100
    small_blind: int = 1
    big_blind: int = 2

    def __post_init__(self):
        if self.seats not in POSITIONS or len(self.roster) != self.seats - 1:
            raise ValueError("provide one opponent per non-candidate seat at a 3–6 seat table")
        if self.candidate not in BASELINES or any(name not in BASELINES for name in self.roster):
            raise ValueError("unknown baseline")
        if not 0 <= self.seed < 200_000 or self.minimum_hands <= 0:
            raise ValueError("use a development seed from 0 through 199999 and a positive hand count")
        if not 0 < self.small_blind < self.big_blind <= self.starting_stack:
            raise ValueError("invalid betting configuration")

    @property
    def groups(self) -> int:
        return (self.minimum_hands + self.seats - 1) // self.seats


@dataclass(frozen=True, slots=True)
class Group:
    net: tuple[int, ...]
    actions: int
    illegal: int
    fallbacks: int
    conserved: int
    deals_verified: int


def _stream(seed: int, domain: str, *keys: int) -> int:
    token = "/".join(map(str, (seed, domain, *keys))).encode("ascii")
    return int.from_bytes(hashlib.blake2b(token, digest_size=8).digest(), "big")


def default_configuration(seats: int, candidate: str, hands: int, seed: int) -> Configuration:
    roster = (BASELINES * 2)[:seats - 1]
    return Configuration(seats, candidate, hands, seed, roster)


def _expected_deal(seed: int, count: int) -> tuple[tuple[tuple[str, str], ...], tuple[str, ...]]:
    pack = list(FULL_DECK)
    Random(seed).shuffle(pack)
    order = pack[::-1]
    holes = tuple((order[(seat - 1) % count], order[count + (seat - 1) % count]) for seat in range(count))
    board_start = 2 * count
    board = tuple(order[board_start + offset] for offset in (1, 2, 3, 5, 7))
    return holes, board


def play_group(config: Configuration, group: int) -> Group:
    count = config.seats
    deck_seed = _stream(config.seed, "deck", count, group)
    holes, board = _expected_deal(deck_seed, count)
    net: list[int] = []
    actions = illegal = fallbacks = conserved = deals_verified = 0
    roles = (config.candidate, *config.roster)
    for position in range(count):
        hand = MultiwayHand(
            [config.starting_stack] * count, config.small_blind, config.big_blind,
            0, deck_seed=deck_seed, record_history=False,
        )
        # Rotate the fixed roster with the candidate. Each role gets its own
        # stream and reuses it in the other orientations of this same deal.
        policies = [Random(_stream(config.seed, "policy", count, group, role)) for role in range(count)]
        valid_deal = True
        for seat in range(count):
            valid_deal &= hand.observe(seat).cards == holes[seat]
        state = hand.state
        while state.end is None:
            role = (state.actor - position) % count
            obs = hand.observe(state.actor)
            action = choose(roles[role], obs, policies[role])
            actions += 1
            try:
                state = hand.apply(state.actor, action, state.revision)
            except ValueError:
                illegal += 1
                state = hand.apply(state.actor, passive(obs, continue_hand=False), state.revision)
                fallbacks += 1
            valid_deal &= state.board == board[:len(state.board)]
        settled = hand.settle()
        conserved += sum(settled.final_stacks) == count * config.starting_stack and sum(settled.net) == 0
        deals_verified += valid_deal
        net.append(settled.net[position])
    return Group(tuple(net), actions, illegal, fallbacks, conserved, deals_verified)


def _atomic_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(document, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        except BaseException:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def run(
    config: Configuration, checkpoint: Path, *, resume: bool = False,
    stop_after: int | None = None, progress: Callable[[int, int], None] | None = None,
) -> list[Group]:
    settings = json.loads(json.dumps(asdict(config)))
    completed: list[Group] = []
    if resume:
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        if saved["type"] != CHECKPOINT_TYPE or saved["config"] != settings:
            raise ValueError("checkpoint configuration does not match this evaluation")
        completed = [Group(**(entry | {"net": tuple(entry["net"])})) for entry in saved["groups"]]
        if len(completed) > config.groups or any(
            len(group.net) != config.seats or not 0 <= group.conserved <= config.seats
            or not 0 <= group.deals_verified <= config.seats
            or not 0 <= group.fallbacks <= group.illegal <= group.actions
            for group in completed
        ):
            raise ValueError("checkpoint contains invalid duplicate-group results")
    elif checkpoint.exists():
        raise FileExistsError("checkpoint already exists. Use --resume to continue.")
    limit = config.groups if stop_after is None else min(config.groups, len(completed) + stop_after)
    for index in range(len(completed), limit):
        completed.append(play_group(config, index))
        if len(completed) % 200 == 0 or len(completed) == limit:
            _atomic_json(checkpoint, {
                "type": CHECKPOINT_TYPE, "config": settings, "groups": [asdict(group) for group in completed],
            })
            if progress is not None:
                progress(len(completed), config.groups)
    return completed


def _performance(config: Configuration, groups: list[Group]) -> dict:
    matrix = np.asarray([group.net for group in groups], dtype=float) * (100 / config.big_blind)
    # Resample complete deal groups to preserve the covariance between positions.
    matrix = np.column_stack((matrix, matrix.mean(axis=1)))
    rng = np.random.default_rng(_stream(config.seed, "statistics", config.seats))
    bootstrap = np.concatenate([
        matrix[rng.integers(0, len(matrix), size=(25, len(matrix)))].mean(axis=1)
        for _ in range(40)
    ], axis=0)
    low, high = np.percentile(bootstrap, [2.5, 97.5], axis=0)
    positions = (*POSITIONS[config.seats], "overall")
    return {
        label: {"bb_per_100": round(float(mean), 4), "interval_95": [round(float(a), 4), round(float(b), 4)]}
        for label, mean, a, b in zip(positions, matrix.mean(axis=0), low, high, strict=True)
    }


def report(config: Configuration, groups: list[Group]) -> dict:
    hands = len(groups) * config.seats
    diagnostics = {
        "actions": sum(group.actions for group in groups),
        "illegal_actions": sum(group.illegal for group in groups),
        "fallbacks": sum(group.fallbacks for group in groups),
        "chip_conservation": {"passed": sum(group.conserved for group in groups), "total": hands},
        "deal_integrity": {"passed": sum(group.deals_verified for group in groups), "total": hands},
    }
    valid = (
        len(groups) == config.groups and diagnostics["illegal_actions"] == diagnostics["fallbacks"] == 0
        and diagnostics["chip_conservation"]["passed"] == diagnostics["deal_integrity"]["passed"] == hands
    )
    return {
        "type": REPORT_TYPE, "configuration": asdict(config), "hands": hands, "groups": len(groups),
        "diagnostics": diagnostics, "valid": valid,
        "interval_method": "95% percentile bootstrap of complete deal groups, 1000 resamples",
        "performance": _performance(config, groups) if valid else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seats", type=int, required=True, choices=POSITIONS)
    parser.add_argument("--candidate", required=True, choices=BASELINES)
    parser.add_argument("--hands", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=1212)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--resume", action="store_true")
    options = parser.parse_args()
    checkpoint = options.checkpoint or options.output.with_suffix(".checkpoint.json")
    try:
        if checkpoint.resolve() == options.output.resolve():
            raise ValueError("report and checkpoint must use different paths")
        if options.output.exists() and not options.resume:
            raise FileExistsError("report already exists")
        config = default_configuration(options.seats, options.candidate, options.hands, options.seed)
        groups = run(
            config, checkpoint, resume=options.resume,
            progress=lambda done, total: print(f"Completed {done}/{total} duplicate groups", flush=True),
        )
        document = report(config, groups)
        _atomic_json(options.output, document)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    return 0 if document["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
