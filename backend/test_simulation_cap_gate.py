import json

import pytest

from simulation import agent_cli, cap_gate
from simulation.cap_gate_analysis import analyze
from simulation.cap_gate_plan import ARMS, OPPONENTS, Block, schedule
from simulation.duplicate_evaluation import DuplicatePair

DEV_STARTS = dict(zip(OPPONENTS, (204_000, 206_000)))


def test_holdout_requires_registration_before_play(tmp_path):
    block = Block("expert", 1, 9_000_000)
    with pytest.raises(ValueError, match="committed --registration"):
        agent_cli.run_sessions(tmp_path, "fresh", block.opponent, block.config("holdout"), resume=False)
    assert list(tmp_path.iterdir()) == []


def test_schedule_rejects_reserved_and_overlapping_deals():
    with pytest.raises(ValueError, match="overlapping holdout seed"):
        schedule("holdout", {"expert": 9_009_800, "range_expert": 9_020_000}, 1)
    with pytest.raises(ValueError, match="overlapping development seed"):
        schedule("development", {"expert": 204_000, "range_expert": 204_100}, 1)


def test_block_resets_profiles_and_resumes_with_first_session_parity(monkeypatch, tmp_path):
    blocks = schedule("development", DEV_STARTS, 1)
    interrupted, uninterrupted = tmp_path / "interrupted", tmp_path / "uninterrupted"
    first_seed = blocks[0].config("development").seeds()[0]
    seen = []
    interrupt = True

    def play(config, strategy, opponent, seed, *, learning=None, diagnostics, research=None):
        nonlocal interrupt
        phase = seed - config.seeds()[0]
        if interrupt and seed == first_seed + config.session_hands:
            interrupt = False
            raise KeyboardInterrupt
        seen.append((seed, bool(research and research.cap)))
        diagnostics["solver_fallback_actions"] = 0
        if learning is not None:
            for orientation in ("a", "b"):
                for model in learning[orientation].models.values():
                    if phase == 0:
                        assert model.hands_observed == 0
                    model.hands_observed += config.session_hands
        payoff = 100 if research and research.cap else 10
        return DuplicatePair(seed, payoff, -5, 0, 0, True, config.session_hands)

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", play)
    with pytest.raises(KeyboardInterrupt):
        cap_gate._run_block(interrupted, blocks[0], "development", None)
    assert seen == [(first_seed, False)]
    cap_gate._run_block(interrupted, blocks[0], "development", None)
    assert seen.count((first_seed, False)) == 3  # Once per arm, including the already durable capped opener.
    assert (first_seed + 60, True) in seen
    cap_gate._run_block(uninterrupted, blocks[0], "development", None)
    cap_gate._run_block(interrupted, blocks[1], "development", None)
    for arm in ARMS:
        relative = f"expert/block-01/{arm}/{arm}.summary.json"
        assert json.loads((interrupted / relative).read_text()) == json.loads((uninterrupted / relative).read_text())
    for block in blocks:
        arms = cap_gate.block_evidence(interrupted, block, "development", None)
        assert all(arms[arm]["by_session"][0] == arms["fresh"]["by_session"][0] for arm in ARMS)
        assert arms["cap"]["profile_hands"]["initial"] == {"a": 0, "b": 0}


def test_predeclared_rule_ignores_fresh_and_requires_both_margins():
    def evidence(deltas):
        samples = {
            opponent: [{
                arm: {"by_session": [{"bb_per_100": rate}] * 8}
                for arm, rate in zip(ARMS, (delta, 0, 100), strict=True)
            }] * 2
            for opponent, delta in zip(OPPONENTS, deltas, strict=True)
        }
        return samples

    status = {"complete_blocks": 4, "planned_blocks": 4, "integrity_errors": [],
              "opponents": {opponent: {arm: dict.fromkeys((*cap_gate.DIAGNOSTICS, "failed"), 0) for arm in ARMS}
                            for opponent in OPPONENTS}}
    result = analyze(evidence((40, 20)), status)
    assert result["verdict"] == "PASS"
    assert result["contrasts"]["cap_minus_saved"]["pooled"]["interval"]["lower"] == 30
    assert result["contrasts"]["cap_minus_fresh"]["pooled"]["interval"]["upper"] == -70
    assert analyze(evidence((60, -60)), status)["verdict"] == "FAIL"
    assert analyze(evidence((110, -60)), status)["verdict"] == "FAIL"
    status["opponents"]["expert"]["fresh"]["solver_fallback_actions"] = 1
    assert analyze(evidence((40, 20)), status)["verdict"] == "FAIL"
