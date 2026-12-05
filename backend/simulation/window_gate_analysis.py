"""Apply the registered December 5 window-gate verdict after the frozen run has finished."""

from argparse import ArgumentParser
from pathlib import Path

from .agent_cli import _save_summary
from .cap_gate import DIAGNOSTICS, _read, block_evidence
from .cap_gate_plan import OPPONENTS
from .memory_study_analysis import PERIODS, _compare
from .window_gate import ARMS, PARITY, gate_manifest, load_registration

PRIMARY = ("window_120", "capped_all")
CONTRASTS = (PRIMARY, ("window_120", "fresh_capped"), ("capped_all", "fresh_capped"))
LABELS = {
    "window_120_minus_capped_all": "`window_120` minus `capped_all` (primary)",
    "window_120_minus_fresh_capped": "`window_120` minus `fresh_capped` (descriptive)",
    "capped_all_minus_fresh_capped": "`capped_all` minus `fresh_capped` (descriptive)",
}


def analyze(samples, status):
    """Block means within each opponent, equal opponent weights, 2,000 paired block draws, seed 91002."""
    complete = (status["complete_blocks"] == status["planned_blocks"]
                and all(len(samples[opponent]) == status["planned_blocks"] // len(OPPONENTS) for opponent in OPPONENTS))
    effects = {}
    if complete:
        effects = {f"{candidate}_minus_{control}": {period: _compare(samples, candidate, control, sessions)
                                                    for period, sessions in PERIODS.items()}
                   for candidate, control in CONTRASTS}
    diagnostics_clean = not status["integrity_errors"] and all(
        row[field] == 0 for arms in status["opponents"].values() for row in arms.values()
        for field in (*DIAGNOSTICS, "failed"))
    primary = effects.get("window_120_minus_capped_all", {}).get("2–8")
    passed = (complete and diagnostics_clean and primary is not None
              and primary["pooled"]["interval"]["lower"] > 0
              and all(primary[opponent]["interval"]["lower"] > -60 for opponent in OPPONENTS))
    return {**status, "verdict": "PASS" if passed else "FAIL", "diagnostics_clean": diagnostics_clean,
            "contrasts": effects}


def _interval(result):
    interval = result["interval"]
    return f"{result['bb_per_100']:+.2f} [{interval['lower']:+.2f}, {interval['upper']:+.2f}]"


def render(report):
    lines = ["# December 5 window-120 strength gate", "",
             f"**{report['verdict']}** by the registered rule.", "",
             f"Registration commit `{report['registration_commit']}`. "
             f"Verified {report['complete_blocks']} of {report['planned_blocks']} matched blocks.", ""]
    if report["contrasts"]:
        lines += ["Values are bb/100 with 95% paired block-bootstrap intervals (2,000 draws, seed 91002). "
                  "The pass rule uses only the primary contrast over sessions 2–8.", "",
                  "| Contrast | Sessions | Expert | Range expert | Pooled |",
                  "| --- | --- | ---: | ---: | ---: |"]
        for name, periods in report["contrasts"].items():
            for period, result in periods.items():
                cells = " | ".join(_interval(result[scope]) for scope in (*OPPONENTS, "pooled"))
                lines.append(f"| {LABELS[name]} | {period} | {cells} |")
    else:
        lines.append("The full schedule did not produce enough verified evidence for the registered intervals.")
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
              "Every verified block had identical session-1 records across all three arms and identical "
              "session-2 records for `window_120` and `capped_all`."]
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
    if (status["seed_set"] != "holdout" or status["registration_commit"] != commit or not status["finished"]
            or _read(args.scratch / "plan.json") != gate_manifest(commit, blocks)):
        parser.error("analysis requires the finished status from this registration")
    samples = {opponent: [] for opponent in OPPONENTS}
    for block in blocks:
        try:
            evidence = block_evidence(args.scratch, block, "holdout", commit, ARMS, PARITY)
        except (OSError, ValueError, KeyError, IndexError, StopIteration):
            continue  # The runner has already recorded the integrity error.
        if evidence is not None:
            samples[block.opponent].append(evidence)
    if sum(map(len, samples.values())) != status["complete_blocks"]:
        parser.error("saved evidence no longer matches the verified block count")
    report = analyze(samples, status)
    _save_summary(args.scratch / "result.summary.json", report)
    args.output.write_text(render(report), encoding="utf-8")
    print(report["verdict"])


if __name__ == "__main__":
    main()
