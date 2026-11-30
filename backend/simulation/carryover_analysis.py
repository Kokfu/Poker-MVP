"""Compare completed duplicate-agent development summaries on matched schedules."""

import argparse
import json
from pathlib import Path
from random import Random
from statistics import mean

from .duplicate_evaluation import DuplicateConfig
from .evaluation import _percentile_interval, bootstrap_interval


def _session_rates(summary, config):
    rows = summary["by_session"]
    if (summary["sessions"] != config.pairs or len(rows) != config.pairs
            or summary["hands"] != 2 * config.session_hands * config.pairs
            or summary["solver_fallback_coverage_sessions"] != config.pairs):
        raise ValueError("the arm does not cover the full schedule")
    for field in ("deal_mismatches", "illegal_actions", "fallback_actions", "solver_fallback_actions"):
        if summary[field] != 0:
            raise ValueError(f"the arm has nonzero {field}")
    if any(row["session"] != index or row["hands"] != 2 * config.session_hands
           for index, row in enumerate(rows, start=1)):
        raise ValueError("session indices or hand counts differ from the schedule")
    return [row["bb_per_100"] for row in rows]


def _paired_deltas(candidate, control):
    for name in ("agent", "opponent", "configuration"):
        if candidate[name] != control[name]:
            raise ValueError(f"the arms have different {name}")
    config = DuplicateConfig(**candidate["configuration"])
    if config.seed_set != "development" or config.pairs < 4 or config.pairs % 2:
        raise ValueError("expected an even development schedule with at least four sessions")
    if any(any(arm.get("profile_hands", {}).get("initial", {}).values()) for arm in (candidate, control)):
        raise ValueError("both arms must begin with empty profiles")
    cases = _session_rates(candidate, config)
    baseline = _session_rates(control, config)
    if candidate.get("research") == control.get("research") and cases[0] != baseline[0]:
        raise ValueError("the empty-profile first session differs between arms")
    return [a - b for a, b in zip(cases, baseline, strict=True)], config


def _interval(schedules, config):
    if len(schedules) == 1:
        interval = bootstrap_interval(schedules[0], resamples=config.bootstrap_resamples,
                                      statistics_seed=config.statistics_seed,
                                      confidence_level=config.confidence_level)
    else:
        rng = Random(config.statistics_seed)
        draws = [
            mean(value for schedule in schedules for value in rng.choices(schedule, k=len(schedule)))
            for _ in range(config.bootstrap_resamples)
        ]
        interval = _percentile_interval(draws, config.confidence_level)
    return {"pairs": sum(map(len, schedules)),
            "bb_per_100": mean(value for schedule in schedules for value in schedule),
            "interval": interval}


def _sections(schedules, config):
    midpoint = [len(schedule) // 2 for schedule in schedules]
    return {
        "all": _interval(schedules, config),
        "early": _interval([schedule[:half] for schedule, half in zip(schedules, midpoint, strict=True)], config),
        "late": _interval([schedule[half:] for schedule, half in zip(schedules, midpoint, strict=True)], config),
    }


def compare(candidate, control, original=None):
    """Return paired intervals, optionally pooling a disjoint original schedule."""
    differences, config = _paired_deltas(candidate, control)
    results = {"schedule": _sections([differences], config)}
    if original is not None:
        for arm, prior_arm in zip((candidate, control), original, strict=True):
            if any(arm.get(key) != prior_arm.get(key)
                   for key in ("agent", "opponent", "research", "persistent_learning")):
                raise ValueError("the schedules have different arms")
        first, prior = _paired_deltas(*original)
        prior_configuration = prior.as_dict()
        if any(value != prior_configuration[key] for key, value in config.as_dict().items() if key != "seed_offset"):
            raise ValueError("pooled schedules differ in more than the development offset")
        if abs(config.seed_offset - prior.seed_offset) < config.pairs * config.session_hands:
            raise ValueError("pooled schedules share deal seeds")
        results["pooled"] = _sections([first, differences], config)
    return results


def compare_public_read(enabled, disabled):
    """Pair the difference in carryover effects across expert read settings."""
    for arms, read_disabled in ((enabled, False), (disabled, True)):
        for arm, saved in zip(arms, (True, False), strict=True):
            research = arm.get("research", {})
            if (arm["opponent"] != "expert" or research.get("disable_opponent_read", False) != read_disabled
                    or research.get("decay") or research.get("cap")
                    or arm.get("persistent_learning", False) != saved):
                raise ValueError("expected the saved and fresh expert arms for each public-read setting")
    on, on_config = _paired_deltas(*enabled)
    off, off_config = _paired_deltas(*disabled)
    if on_config != off_config:
        raise ValueError("public-read settings must use exactly the same development schedule")
    interaction = [with_read - without_read for with_read, without_read in zip(on, off, strict=True)]
    return {
        "enabled": _sections([on], on_config),
        "disabled": _sections([off], off_config),
        "enabled_minus_disabled": _sections([interaction], on_config),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("control", type=Path)
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--original", nargs=2, type=Path, metavar=("CANDIDATE", "CONTROL"))
    comparison.add_argument("--read-off", nargs=2, type=Path, metavar=("SAVED", "FRESH"))
    args = parser.parse_args()

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    arms = (read(args.candidate), read(args.control))
    if args.read_off:
        result = compare_public_read(arms, tuple(map(read, args.read_off)))
    else:
        original = tuple(map(read, args.original)) if args.original else None
        result = compare(*arms, original=original)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
