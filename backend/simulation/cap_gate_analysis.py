"""Apply the registered capped-lock verdict after the frozen run has finished."""

from argparse import ArgumentParser
import json
from pathlib import Path
from random import Random
from statistics import mean

from .agent_cli import _save_summary
from .cap_gate import DIAGNOSTICS, _read, block_evidence
from .cap_gate_plan import OPPONENTS, load_registration
from .evaluation import _percentile_interval

CONTRASTS = (("cap", "saved"), ("cap", "fresh"), ("saved", "fresh"))


def _estimate(groups):
    rng = Random(91_002)
    draws = [
        mean(mean(rng.choices(values, k=len(values))) for values in groups)
        for _ in range(2_000)
    ]
    return {"bb_per_100": mean(map(mean, groups)), "interval": _percentile_interval(draws, 0.95)}


def analyze(samples, status):
    """Take one paired block difference per opponent and contrast."""
    effects = {}
    for candidate, control in CONTRASTS:
        groups = {}
        for opponent in OPPONENTS:
            groups[opponent] = [
                mean(left["bb_per_100"] - right["bb_per_100"] for left, right in zip(
                    arms[candidate]["by_session"][1:], arms[control]["by_session"][1:], strict=True,
                ))
                for arms in samples[opponent]
            ]
        if all(groups.values()) and status["complete_blocks"] == status["planned_blocks"]:
            effects[f"{candidate}_minus_{control}"] = {
                **{opponent: _estimate([values]) for opponent, values in groups.items()},
                "pooled": _estimate(list(groups.values())),
            }

    primary = effects.get("cap_minus_saved")
    diagnostics_clean = not status["integrity_errors"] and all(
        row[field] == 0
        for arms in status["opponents"].values() for row in arms.values()
        for field in (*DIAGNOSTICS, "failed")
    )
    passed = (primary is not None and diagnostics_clean
              and primary["pooled"]["interval"]["lower"] > 0
              and all(primary[opponent]["interval"]["lower"] > -60 for opponent in OPPONENTS))
    return {**status, "verdict": "PASS" if passed else "FAIL", "contrasts": effects}


def render(report):
    lines = ["# December 2 capped-lock strength gate", "",
             f"**{report['verdict']}** by the registered rule.", "",
             f"Registration commit `{report['registration_commit']}`. "
             f"Verified {report['complete_blocks']} of {report['planned_blocks']} matched blocks.", ""]
    labels = {"cap_minus_saved": "Capped minus cumulative",
              "cap_minus_fresh": "Capped minus fresh (secondary)",
              "saved_minus_fresh": "Cumulative minus fresh (secondary)"}
    if report["contrasts"]:
        lines += ["Each estimate uses sessions 2–8 and is in bb/100 with a 95% paired block interval.",
                  "", "| Contrast | Expert | Range expert | Pooled |",
                  "| --- | ---: | ---: | ---: |"]
        for name, groups in report["contrasts"].items():
            estimates = []
            for scope in (*OPPONENTS, "pooled"):
                result = groups[scope]
                interval = result["interval"]
                estimates.append(f"{result['bb_per_100']:+.2f} [{interval['lower']:+.2f}, {interval['upper']:+.2f}]")
            lines.append(f"| {labels[name]} | {' | '.join(estimates)} |")
    else:
        lines.append("The full schedule did not produce enough verified evidence for the registered intervals.")
    lines += ["", "The fresh comparisons are descriptive. A separate test would be needed before turning off profiles.",
              "", "| Opponent | Arm | Complete blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    total_hands = 0
    for opponent, arms in report["opponents"].items():
        for arm, row in arms.items():
            total_hands += row["hands"]
            counts = [str(row[key]) for key in ("blocks", "hands", *DIAGNOSTICS, "failed")]
            lines.append(f"| {opponent} | {arm} | {' | '.join(counts)} |")
    lines += ["", f"Total hands in completed arms {total_hands:,}."]
    if report["integrity_errors"]:
        lines += ["", "## Integrity errors", "", *(f"- {error}" for error in report["integrity_errors"])]
    return "\n".join(lines) + "\n"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--registration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    commit, blocks = load_registration(args.registration)
    status = _read(args.scratch / "status.json")
    if status["seed_set"] != "holdout" or status["registration_commit"] != commit or not status["finished"]:
        parser.error("analysis requires the finished status from this registration")
    samples = {opponent: [] for opponent in OPPONENTS}
    for block in blocks:
        try:
            arms = block_evidence(args.scratch, block, "holdout", commit)
        except (OSError, ValueError, KeyError, IndexError, StopIteration):
            continue  # The runner has already recorded the integrity failure.
        if arms is not None:
            samples[block.opponent].append(arms)
    if sum(map(len, samples.values())) != status["complete_blocks"]:
        parser.error("saved evidence no longer matches the completed block count")
    report = analyze(samples, status)
    _save_summary(args.scratch / "result.summary.json", report)
    args.output.write_text(render(report), encoding="utf-8")
    print(report["verdict"])


if __name__ == "__main__":
    main()
