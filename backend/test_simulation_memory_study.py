import pytest

from simulation import agent_cli, cap_gate, memory_study
from simulation.cap_gate_plan import OPPONENTS, schedule
from simulation.duplicate_evaluation import DuplicatePair
from simulation.memory_study_analysis import NAMES, analyze


def test_memory_schedule_has_disjoint_ranges():
    blocks = schedule("development", memory_study.OFFSETS, memory_study.BLOCKS)
    ranges = [set(block.config("development").seeds()[0] + i for i in range(480)) for block in blocks]
    assert len(set.union(*ranges)) == 8 * 480
    with pytest.raises(ValueError, match="overlapping development seed"):
        schedule("development", {"expert": 230_000, "range_expert": 231_000}, 4)


def test_six_arm_runner_and_checkpoint(monkeypatch, tmp_path):
    from simulation.history import HISTORY_SCHEMA_VERSION, HandHistory

    baseline, resumed = tmp_path / "baseline", tmp_path / "resumed"
    block = schedule("development", memory_study.OFFSETS, 1)[0]
    config = block.config("development")
    interrupted = True

    def pair(config, strategy, opponent, seed, *, learning=None, diagnostics, research):
        nonlocal interrupted
        if interrupted and seed == config.seeds()[1]:
            interrupted = False
            raise KeyboardInterrupt
        diagnostics["solver_fallback_actions"] = 0
        if learning is not None:
            history = HandHistory(HISTORY_SCHEMA_VERSION, str(seed), None, 1, None, None,
                                  "a", "a", "b", 50, 100, 10_000, 10_000)
            for orientation, profile in learning.items():
                for _ in range(config.session_hands):
                    if research.window:
                        profile.observe_window(history, (), lambda *_: None, research.window, orientation)
                    else:
                        for model in profile.models.values():
                            model.update(history)
        points = {"capped": 0, "confidence": 1, "low": 2}
        return DuplicatePair(seed, points[research.weights], 0, 0, 0, True, config.session_hands)

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", pair)
    with pytest.raises(KeyboardInterrupt):
        cap_gate._run_block(resumed, block, "development", None, memory_study.ARMS)
    for root in (resumed, baseline):
        cap_gate._run_block(root, block, "development", None, memory_study.ARMS)
    evidence = cap_gate.block_evidence(resumed, block, "development", None, memory_study.ARMS)
    expected = cap_gate.block_evidence(baseline, block, "development", None, memory_study.ARMS)
    for arm in NAMES:
        assert evidence[arm]["by_session"] == expected[arm]["by_session"]
        assert evidence[arm]["by_session"][0] == evidence["capped_all"]["by_session"][0]


def test_workers_finish_each_opponent_pair_before_starting_the_next(monkeypatch, tmp_path):
    from types import SimpleNamespace

    launched = []
    events = []

    class Process:
        def __init__(self, *, target, args):
            self.block = args[1]
            self.sentinel = len(launched)
            self.exitcode = 0

        def start(self):
            launched.append((self.block.index, self.block.opponent))
            events.append(("start", self.block.index))

        def join(self):
            events.append(("finish", self.block.index))

        def close(self):
            pass

    monkeypatch.setattr(cap_gate, "get_context", lambda _: SimpleNamespace(Process=Process))
    monkeypatch.setattr(cap_gate, "wait", lambda sentinels, timeout: sentinels[:1])
    blocks = schedule("development", memory_study.OFFSETS, 2)
    cap_gate._supervise(tmp_path, blocks, "development", None, None, 2, 0, tmp_path / "study.log",
                        memory_study.ARMS, "study", paired_rounds=True)
    assert launched == [(index, opponent) for index in (1, 2) for opponent in OPPONENTS]
    assert events == [(kind, index) for index in (1, 2) for kind in ("start", "start", "finish", "finish")]


def test_paired_selection_and_session_splits():
    def block(opponent):
        scores = {"capped_all": 0, "fresh_capped": 10, "fresh_confidence": -5,
                  "window_120": 25, "window_240": 20,
                  "low_all": 200 if opponent == "expert" else -31}
        return {arm: {"by_session": [{"bb_per_100": 10_000}] +
                      [{"bb_per_100": rate}] * 3 + [{"bb_per_100": rate + 7}] * 4}
                for arm, rate in scores.items()}

    samples = {opponent: [block(opponent)] * 4 for opponent in OPPONENTS}
    status = {"complete_blocks": 8, "planned_blocks": 8}
    report = analyze(samples, status)
    assert report["selection"] == "window_120"
    assert report["comparisons"]["fresh_capped"]["window_120"]["2–4"]["pooled"] == {
        "bb_per_100": 15, "interval": {"confidence_level": .95, "lower": 15, "upper": 15},
    }
    assert report["comparisons"]["capped_all"]["low_all"]["5–8"]["range_expert"]["bb_per_100"] == -31
    assert analyze(samples, {**status, "complete_blocks": 7})["comparisons"] == {}
