"""Apply the December 6 follow-up's frozen paired-block analysis and decision rule.

Procedure as on nights 7 and 8: session differences averaged within each paired block,
block means within each opponent, equal opponent weights, 2,000 paired block-bootstrap
resamples with statistics seed 91002, for sessions 2-8 and the halves 2-4 and 5-8.
"""

from argparse import ArgumentParser
from pathlib import Path
from statistics import mean

from .agent_cli import _save_summary
from .cap_gate import DIAGNOSTICS, _read, block_evidence
from .cap_gate_analysis import _estimate
from .cap_gate_plan import OPPONENTS, SESSIONS
from .memory_followup import ARMS, BLOCKS, NAMES, PARITY, load_plan, study_manifest


PERIODS = {"2–8": slice(1, 8), "2–4": slice(1, 4), "5–8": slice(4, 8)}
BASELINE = "capped_all"
# Each contrast is a weighted sum of arms, applied to every session of a paired block.
CONTRASTS = {
    **{f"{arm}_minus_{BASELINE}": {arm: 1, BASELINE: -1} for arm in NAMES if arm != BASELINE},
    # 2 x 2 main effects: the mean of the two simple effects of resetting one side.
    "agent_side": {"agent_reset": .5, BASELINE: -.5, "fresh_capped": .5, "opponent_reset": -.5},
    "opponent_side": {"opponent_reset": .5, BASELINE: -.5, "fresh_capped": .5, "agent_reset": -.5},
    # Interaction: the agent-side effect when the opponent also resets, minus when it carries over,
    # (fresh_capped - opponent_reset) - (agent_reset - capped_all).
    "interaction": {"fresh_capped": 1, "opponent_reset": -1, "agent_reset": -1, BASELINE: 1},
}
LABELS = {
    **{f"{arm}_minus_{BASELINE}": f"`{arm}` minus `{BASELINE}`" for arm in NAMES if arm != BASELINE},
    "agent_side": "Agent side (2 × 2 main effect)",
    "opponent_side": "Opponent side (2 × 2 main effect)",
    "interaction": "Interaction (2 × 2)",
}
# Decision rule, fixed before launch: recommend a registered holdout gate only if the agent-side
# effect over sessions 2-8 has a pooled lower bound above 0, a pooled point estimate of at least
# 30 bb/100, and no opponent point estimate below -30 bb/100. Any illegal action, fallback,
# deal mismatch, failed block or integrity error also means STOP.
RULE_LOWER = 0
RULE_POINT = 30
RULE_OPPONENT_FLOOR = -30
GATE = "recommend a registered holdout gate of agent-side forgetting"
STOP = "stop tuning opponent memory; keep capped_all"


def _contrast(samples, weights, period):
    groups = {
        opponent: [mean(sum(weight * block[arm]["by_session"][index]["bb_per_100"] for arm, weight in weights.items())
                        for index in range(SESSIONS)[period])
                   for block in samples[opponent]]
        for opponent in OPPONENTS
    }
    return {**{opponent: _estimate([values]) for opponent, values in groups.items()},
            "pooled": _estimate(list(groups.values()))}


def decide(agent_side, status):
    primary = agent_side["2–8"]
    clean = not status["integrity_errors"] and all(
        counts[key] == 0 for arms in status["opponents"].values() for counts in arms.values()
        for key in (*DIAGNOSTICS, "failed"))
    passed = (clean and primary["pooled"]["interval"]["lower"] > RULE_LOWER
              and primary["pooled"]["bb_per_100"] >= RULE_POINT
              and all(primary[opponent]["bb_per_100"] >= RULE_OPPONENT_FLOOR for opponent in OPPONENTS))
    return GATE if passed else STOP


def analyze(samples, status):
    complete = (status["complete_blocks"] == status["planned_blocks"]
                and all(len(samples[opponent]) == BLOCKS for opponent in OPPONENTS))
    contrasts = {}
    decision = None
    if complete:
        contrasts = {name: {period: _contrast(samples, weights, sessions) for period, sessions in PERIODS.items()}
                     for name, weights in CONTRASTS.items()}
        decision = decide(contrasts["agent_side"], status)
    return {**status, "contrasts": contrasts, "decision": decision}


def _interval(result):
    interval = result["interval"]
    return f"{result['bb_per_100']:+.2f} [{interval['lower']:+.2f}, {interval['upper']:+.2f}]"


def render(report):
    lines = ["# December 6 opponent-memory follow-up (development)", "",
             f"Frozen plan `{report['plan_commit']}`. Verified {report['complete_blocks']} of "
             f"{report['planned_blocks']} matched blocks.", "",
             "Development deals only. Intervals from four blocks per opponent are wide, and nothing here "
             "is a strength claim.", ""]
    if report["decision"] is None:
        lines.append("The complete matched schedule is required for estimates and the decision.")
    else:
        lines.append(f"Decision under the predeclared rule: **{report['decision']}**.")
    if report["contrasts"]:
        lines += ["", "## Estimates", "",
                  "Values are bb/100 with 95% paired block-bootstrap intervals (2,000 draws, seed 91002).", "",
                  "| Contrast | Sessions | Expert | Range expert | Pooled |",
                  "| --- | --- | ---: | ---: | ---: |"]
        for name, periods in report["contrasts"].items():
            for period, result in periods.items():
                cells = " | ".join(_interval(result[scope]) for scope in (*OPPONENTS, "pooled"))
                lines.append(f"| {LABELS[name]} | {period} | {cells} |")
    lines += ["", "## Diagnostics", "",
              "| Opponent | Arm | Blocks | Hands | Illegal actions | Engine fallbacks | Solver fallbacks | Deal mismatches | Failed blocks |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    hands = 0
    for opponent, arms in report["opponents"].items():
        for arm, counts in arms.items():
            hands += counts["hands"]
            cells = " | ".join(str(counts[key]) for key in ("blocks", "hands", *DIAGNOSTICS, "failed"))
            lines.append(f"| {opponent} | `{arm}` | {cells} |")
    lines += ["", f"Completed arms played {hands:,} hands across both seat orientations."]
    if report["complete_blocks"]:
        lines.append(f"Every verified block had identical session-1 records across all {len(ARMS)} arms.")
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
            evidence = block_evidence(args.scratch, block, "development", None, ARMS, PARITY)
        except (OSError, ValueError, KeyError, IndexError, StopIteration):
            continue  # The runner recorded the integrity error.
        if evidence is not None:
            samples[block.opponent].append(evidence)
    if sum(map(len, samples.values())) != status["complete_blocks"]:
        parser.error("saved evidence does not match the verified block count")
    report = analyze(samples, {**status, "plan_commit": commit})
    _save_summary(args.scratch / "result.summary.json", report)
    args.output.write_text(render(report), encoding="utf-8")
    print(report["decision"] or "No decision available")


if __name__ == "__main__":
    main()
