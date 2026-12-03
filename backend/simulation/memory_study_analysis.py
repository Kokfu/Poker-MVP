"""Apply the December 4 development study's frozen paired-block analysis."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import mean

from .agent_cli import _save_summary
from .cap_gate import DIAGNOSTICS, _read, block_evidence
from .cap_gate_analysis import _estimate
from .cap_gate_plan import OPPONENTS
from .memory_study import ARMS, load_plan, study_manifest


CONTROLS = ("capped_all", "fresh_capped")
PERIODS = {"2–8": slice(1, 8), "2–4": slice(1, 4), "5–8": slice(4, 8)}
NAMES = tuple(arm.name for arm in ARMS)


def _compare(samples, candidate, control, period):
    groups = {
        opponent: [mean(left["bb_per_100"] - right["bb_per_100"] for left, right in zip(
            block[candidate]["by_session"][period], block[control]["by_session"][period], strict=True))
            for block in samples[opponent]]
        for opponent in OPPONENTS
    }
    return {**{opponent: _estimate([values]) for opponent, values in groups.items()},
            "pooled": _estimate(list(groups.values()))}


def analyze(samples, status):
    effects = {}
    selection = None
    if status["complete_blocks"] == status["planned_blocks"] and all(samples.values()):
        effects = {
            control: {candidate: {period: _compare(samples, candidate, control, sessions)
                                  for period, sessions in PERIODS.items()}
                      for candidate in NAMES if candidate != control}
            for control in CONTROLS
        }
        qualified = []
        for candidate, comparison in effects["capped_all"].items():
            primary = comparison["2–8"]
            if (primary["pooled"]["interval"]["lower"] > 0
                    and all(primary[opponent]["bb_per_100"] >= -30 for opponent in OPPONENTS)):
                qualified.append((candidate, primary["pooled"]["bb_per_100"]))
        selection = max(qualified, key=lambda item: item[1])[0] if qualified else "keep capped_all"
    return {**status, "comparisons": effects, "selection": selection}


def _interval(result):
    interval = result["interval"]
    return f"{result['bb_per_100']:+.2f} [{interval['lower']:+.2f}, {interval['upper']:+.2f}]"


def render(report):
    lines = ["# December 4 opponent-memory development study", "",
             f"Frozen plan `{report['plan_commit']}`. Verified {report['complete_blocks']} of "
             f"{report['planned_blocks']} matched blocks.", "",
             "Intervals from four blocks per opponent are wide. Five primary comparisons were made.", ""]
    if report["selection"] is None:
        lines.append("The complete matched schedule is required for intervals and selection.")
    else:
        lines.append(f"Selection under the predeclared rule **{report['selection']}**.")
    for control, comparisons in report["comparisons"].items():
        lines += ["", f"## Estimates relative to `{control}`", "",
                  "Values are bb/100 with 95% paired block-bootstrap intervals.", "",
                  "| Arm | Sessions | Expert | Range expert | Pooled |",
                  "| --- | --- | ---: | ---: | ---: |"]
        for candidate, periods in comparisons.items():
            for period, result in periods.items():
                cells = " | ".join(_interval(result[scope]) for scope in (*OPPONENTS, "pooled"))
                lines.append(f"| `{candidate}` | {period} | {cells} |")
    lines += ["", "## Diagnostics", "",
              "| Opponent | Arm | Blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    hands = 0
    for opponent, arms in report["opponents"].items():
        for arm, counts in arms.items():
            hands += counts["hands"]
            cells = " | ".join(str(counts[key]) for key in ("blocks", "hands", *DIAGNOSTICS, "failed"))
            lines.append(f"| {opponent} | `{arm}` | {cells} |")
    lines += ["", f"Completed arms played {hands:,} hands across both seat orientations.",
              "Every verified block had identical session-1 records across all six arms."]
    if report["integrity_errors"]:
        lines += ["", "### Integrity errors", "", *(f"- {error}" for error in report["integrity_errors"])]
    return "\n".join(lines) + "\n"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    commit, blocks = load_plan()
    status = _read(args.scratch / "status.json")
    if not status["finished"] or _read(args.scratch / "plan.json") != study_manifest(commit, blocks):
        parser.error("analysis requires finished status from the frozen development plan")
    samples = {opponent: [] for opponent in OPPONENTS}
    for block in blocks:
        try:
            evidence = block_evidence(args.scratch, block, "development", None, ARMS)
        except (OSError, ValueError, KeyError, IndexError, StopIteration):
            continue  # The runner recorded the integrity error.
        if evidence is not None:
            samples[block.opponent].append(evidence)
    if sum(map(len, samples.values())) != status["complete_blocks"]:
        parser.error("saved evidence does not match the verified block count")
    report = analyze(samples, {**status, "plan_commit": commit})
    _save_summary(args.scratch / "result.summary.json", report)
    args.output.write_text(render(report), encoding="utf-8")
    print(report["selection"] or "No selection available")


if __name__ == "__main__":
    main()
