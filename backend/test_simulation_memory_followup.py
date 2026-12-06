"""The December 6 follow-up: frozen schedule, five-arm runner, and the predeclared analysis."""

import json

import pytest

from simulation import cap_gate, cap_gate_plan, duplicate_evaluation, memory_followup
from simulation.cap_gate_plan import OPPONENTS, schedule
from simulation.memory_followup_analysis import GATE, STOP, analyze, render
from test_simulation_memory_resets import FakePlayer


def test_schedule_is_disjoint_and_avoids_every_earlier_development_range():
    blocks = memory_followup.study_schedule()
    assert [(block.opponent, block.index) for block in blocks] == [
        (opponent, index) for opponent in OPPONENTS for index in range(1, 5)]
    seeds = [set(range(block.offset, block.offset + 480)) for block in blocks]
    assert len(set.union(*seeds)) == 8 * 480
    assert min(block.offset for block in blocks) == 250_000 and max(block.offset for block in blocks) == 253_440
    # Night 7's study and the earlier test offsets are refused.
    for starts in ({"expert": 234_000, "range_expert": 252_000}, {"expert": 250_000, "range_expert": 246_000}):
        with pytest.raises(ValueError, match="overlapping development seed"):
            schedule("development", starts, 4, (*cap_gate_plan.RESERVED["development"],
                                                *memory_followup.PRIOR_DEVELOPMENT))
    # The development seed space stays below the holdout seeds.
    assert all(block.config("development").seed_set == "development" for block in blocks)
    assert memory_followup.NAMES == ("capped_all", "fresh_capped", "agent_reset", "opponent_reset", "window_60")
    specs = {spec.name: spec for spec in memory_followup.ARMS}
    assert not specs["fresh_capped"].persistent and all(
        spec.persistent for name, spec in specs.items() if name != "fresh_capped")
    assert all(spec.research.weights == "capped" and spec.opening_weights is None for spec in specs.values())


def _commands(manifest, plan=memory_followup.PLAN):
    return {
        ("rev-parse", "HEAD"): "plan",
        ("rev-parse", "--absolute-git-dir"): "/git/worktrees/study",
        ("rev-parse", "--path-format=absolute", "--git-common-dir"): "/git",
        ("status", "--porcelain", "--untracked-files=all"): "",
        ("log", "-1", "--format=%H", "--", plan): "plan",
        ("show", f"plan:{plan}"): f"Text.\n\n```json\n{json.dumps(manifest)}\n```\n",
    }


def test_plan_must_be_committed_at_head_of_a_clean_separate_worktree(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_followup, "__file__", str(tmp_path / "backend/simulation/memory_followup.py"))
    commands = _commands(memory_followup.manifest())
    monkeypatch.setattr(memory_followup, "_git", lambda root, *args: commands[args])
    assert memory_followup.load_plan() == ("plan", memory_followup.study_schedule())
    for change in ({"offsets": {"expert": 234_000, "range_expert": 252_000}}, {"blocks": 5},
                   {"arms": ["capped_all", "fresh_capped"]}, {"window": 120}, {"seed_set": "holdout"}):
        commands.update(_commands({**memory_followup.manifest(), **change}))
        with pytest.raises(ValueError, match="manifest must match"):
            memory_followup.load_plan()
    commands.update(_commands(memory_followup.manifest()))
    commands[("status", "--porcelain", "--untracked-files=all")] = "?? local.py"
    with pytest.raises(ValueError, match="worktree must be clean"):
        memory_followup.load_plan()
    commands[("status", "--porcelain", "--untracked-files=all")] = ""
    commands[("log", "-1", "--format=%H", "--", memory_followup.PLAN)] = "older"
    with pytest.raises(ValueError, match="HEAD must be the committed study plan"):
        memory_followup.load_plan()
    commands[("log", "-1", "--format=%H", "--", memory_followup.PLAN)] = "plan"
    commands[("rev-parse", "--absolute-git-dir")] = "/git"
    with pytest.raises(ValueError, match="separate worktree"):
        memory_followup.load_plan()


def test_five_arm_runner_resumes_and_verifies_session_one_parity(monkeypatch, tmp_path):
    # A real paired session runner with fake players and 4 hands per orientation (32 per arm).
    monkeypatch.setattr(cap_gate_plan, "HANDS", 4)
    log = []
    monkeypatch.setattr(duplicate_evaluation, "_bot", lambda name, start, role, iterations: FakePlayer(role, start, log))
    real = duplicate_evaluation._play_sessions
    calls = []

    def interrupt(*args, **kwargs):
        calls.append(1)
        if len(calls) == 11:  # inside the second arm
            raise KeyboardInterrupt
        return real(*args, **kwargs)

    block = memory_followup.study_schedule()[0]
    monkeypatch.setattr(duplicate_evaluation, "_play_sessions", interrupt)
    with pytest.raises(KeyboardInterrupt):
        cap_gate._run_block(tmp_path / "resumed", block, "development", None, memory_followup.ARMS)
    cap_gate._run_block(tmp_path / "resumed", block, "development", None, memory_followup.ARMS)
    monkeypatch.setattr(duplicate_evaluation, "_play_sessions", real)
    cap_gate._run_block(tmp_path / "baseline", block, "development", None, memory_followup.ARMS)
    evidence = cap_gate.block_evidence(tmp_path / "resumed", block, "development", None, memory_followup.ARMS,
                                       memory_followup.PARITY)
    expected = cap_gate.block_evidence(tmp_path / "baseline", block, "development", None, memory_followup.ARMS,
                                       memory_followup.PARITY)
    for arm in memory_followup.NAMES:
        assert evidence[arm]["by_session"] == expected[arm]["by_session"]
        assert evidence[arm]["by_session"][0] == evidence["capped_all"]["by_session"][0]
    final = {arm: evidence[arm]["profile_hands"]["final"] for arm in memory_followup.NAMES if arm != "fresh_capped"}
    assert final == {"capped_all": {"a": 32, "b": 32}, "agent_reset": {"a": 4, "b": 4},
                     "opponent_reset": {"a": 32, "b": 32}, "window_60": {"a": 32, "b": 32}}
    assert evidence["agent_reset"]["research"] == {"decay": False, "cap": False, "disable_opponent_read": False,
                                                   "weights": "capped", "agent_reset": True}
    # A changed session-1 record in one arm is an integrity error.
    ledger = tmp_path / "baseline" / "expert" / "block-01" / "opponent_reset" / "profiles" / "expert.profile.json"
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data["runs"]["opponent_reset"]["sessions"][0]["net_seat_a"] += 1
    ledger.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="first-session outcomes differ"):
        cap_gate.block_evidence(tmp_path / "baseline", block, "development", None, memory_followup.ARMS,
                                memory_followup.PARITY)


def _status(complete=8):
    return {"complete_blocks": complete, "planned_blocks": 8, "integrity_errors": [],
            "opponents": {opponent: {arm: {"blocks": 4, "hands": 3840, "failed": 0,
                                           **dict.fromkeys(cap_gate.DIAGNOSTICS, 0)}
                                     for arm in memory_followup.NAMES} for opponent in OPPONENTS}}


def _samples(rates, late=0):
    """Constant per-arm rates for sessions 2-8 (session 1 is excluded); `late` adds to agent_reset in 5-8."""
    def block(opponent):
        arms = {}
        for arm in memory_followup.NAMES:
            rate = rates[opponent][arm] if isinstance(rates.get(opponent), dict) else rates[arm]
            arms[arm] = {"by_session": [{"bb_per_100": 10_000}] + [{"bb_per_100": rate}] * 3
                         + [{"bb_per_100": rate + (late if arm == "agent_reset" else 0)}] * 4}
        return arms

    return {opponent: [block(opponent)] * 4 for opponent in OPPONENTS}


RATES = {"capped_all": 0, "fresh_capped": 40, "agent_reset": 30, "opponent_reset": 10, "window_60": 5}


def test_contrasts_two_by_two_effects_and_the_predeclared_rule():
    report = analyze(_samples(RATES), _status())
    contrasts = report["contrasts"]
    point = {name: periods["2–8"]["pooled"]["bb_per_100"] for name, periods in contrasts.items()}
    assert point == {"fresh_capped_minus_capped_all": 40, "agent_reset_minus_capped_all": 30,
                     "opponent_reset_minus_capped_all": 10, "window_60_minus_capped_all": 5,
                     "agent_side": 30, "opponent_side": 10, "interaction": 0}
    assert contrasts["agent_side"]["2–8"]["pooled"]["interval"] == {"confidence_level": .95, "lower": 30, "upper": 30}
    assert report["decision"] == GATE
    split = analyze(_samples(RATES, late=14), _status())["contrasts"]
    assert split["agent_side"]["2–4"]["pooled"]["bb_per_100"] == 30
    assert split["agent_side"]["5–8"]["pooled"]["bb_per_100"] == 37
    assert split["interaction"]["5–8"]["pooled"]["bb_per_100"] == -14
    # The bar: pooled point >= 30, pooled lower > 0, and no opponent below -30.
    assert analyze(_samples({**RATES, "agent_reset": 29.9}), _status())["decision"] == STOP
    uneven = {"expert": {**RATES, "agent_reset": 92, "fresh_capped": 102},
              "range_expert": {**RATES, "agent_reset": -31, "fresh_capped": -21}}
    assert analyze(_samples(uneven), _status())["contrasts"]["agent_side"]["2–8"]["pooled"]["bb_per_100"] == 30.5
    assert analyze(_samples(uneven), _status())["decision"] == STOP
    # The opponent side carrying the gain does not count.
    assert analyze(_samples({**RATES, "agent_reset": 0, "fresh_capped": 10, "opponent_reset": 60}),
                   _status())["decision"] == STOP
    # Incomplete or unclean evidence gives no estimate or a STOP.
    incomplete = analyze(_samples(RATES), _status(7))
    assert incomplete["decision"] is None and incomplete["contrasts"] == {}
    dirty = _status()
    dirty["opponents"]["range_expert"]["window_60"]["illegal_actions"] = 1
    assert analyze(_samples(RATES), dirty)["decision"] == STOP
    assert analyze(_samples(RATES), {**_status(), "integrity_errors": ["expert block 2: x"]})["decision"] == STOP


def test_bootstrap_matches_the_night_seven_procedure():
    import random
    from statistics import mean

    from simulation.cap_gate_analysis import _estimate

    rng = random.Random(9)
    samples = {opponent: [{arm: {"by_session": [{"bb_per_100": rng.uniform(-200, 200)} for _ in range(8)]}
                           for arm in memory_followup.NAMES} for _ in range(4)] for opponent in OPPONENTS}
    report = analyze(samples, _status())
    groups = [[mean(a["bb_per_100"] - c["bb_per_100"] for a, c in zip(
        block["agent_reset"]["by_session"][1:], block["capped_all"]["by_session"][1:])) for block in samples[o]]
        for o in OPPONENTS]
    assert report["contrasts"]["agent_reset_minus_capped_all"]["2–8"]["pooled"] == _estimate(groups)
    side = [[mean(.5 * (s["agent_reset"]["bb_per_100"] - s["capped_all"]["bb_per_100"])
                  + .5 * (s["fresh_capped"]["bb_per_100"] - s["opponent_reset"]["bb_per_100"])
                  for s in ({arm: block[arm]["by_session"][i] for arm in block} for i in range(1, 8)))
             for block in samples[o]] for o in OPPONENTS]
    assert report["contrasts"]["agent_side"]["2–8"]["pooled"]["bb_per_100"] == pytest.approx(_estimate(side)["bb_per_100"])
    assert report["contrasts"]["agent_side"]["2–8"]["expert"]["interval"]["lower"] == pytest.approx(
        _estimate([side[0]])["interval"]["lower"])


def test_render_reports_counts_without_estimates_until_complete():
    text = render({**analyze(_samples(RATES), _status(3)), "plan_commit": "abc"})
    assert "Verified 3 of 8" in text and "required for estimates" in text and "bb/100 with" not in text
    full = render({**analyze(_samples(RATES), _status()), "plan_commit": "abc"})
    assert "Agent side (2 × 2 main effect) | 2–8" in full and GATE in full
    assert "38,400 hands" in full
