import json

import pytest

from simulation import agent_cli, cap_gate, cap_gate_plan, window_gate
from simulation.cap_gate_plan import OPPONENTS, schedule
from simulation.duplicate_evaluation import DuplicateConfig, DuplicatePair
from simulation.window_gate_analysis import analyze

DEV_STARTS = {"expert": 240_000, "range_expert": 242_000}


def test_offsets_avoid_every_earlier_holdout_and_are_reserved_for_later_gates():
    blocks = window_gate.gate_schedule()
    assert len(blocks) == 16
    seeds = [set(range(block.offset, block.offset + 480)) for block in blocks]
    assert len(set.union(*seeds)) == 16 * 480
    assert min(block.offset for block in blocks) == 9_040_000
    assert max(block.offset for block in blocks) + 480 == 9_063_840
    # Night 6's deals are now reserved in code for every later schedule.
    for starts in ({"expert": 9_000_000, "range_expert": 9_050_000},
                   {"expert": 9_030_000, "range_expert": 9_022_000}):
        with pytest.raises(ValueError, match="overlapping holdout seed"):
            schedule("holdout", starts, 1, window_gate.PRIOR_RESERVED)
    # Tonight's ranges are reserved for later gates too.
    with pytest.raises(ValueError, match="overlapping holdout seed"):
        schedule("holdout", window_gate.OFFSETS, 1)


def _commands(manifest, registration=window_gate.REGISTRATION):
    return {
        ("rev-parse", "HEAD"): "registration",
        ("rev-parse", "--absolute-git-dir"): "/git/worktrees/holdout",
        ("rev-parse", "--path-format=absolute", "--git-common-dir"): "/git",
        ("status", "--porcelain", "--untracked-files=all"): "",
        ("log", "-1", "--format=%H", "--", registration): "registration",
        ("show", f"registration:{registration}"): f"Text.\n\n```json\n{json.dumps(manifest)}\n```\n",
        ("rev-parse", "HEAD^"): "source",
        ("diff", "--name-only", "source", "registration"): registration,
    }


def test_registration_binds_clean_worktree_offsets_and_arms(monkeypatch, tmp_path):
    registration = tmp_path / window_gate.REGISTRATION
    monkeypatch.setattr(cap_gate_plan, "__file__", str(tmp_path / "backend/simulation/cap_gate_plan.py"))
    commands = _commands(window_gate.manifest_template("source"))
    monkeypatch.setattr(cap_gate_plan, "_git", lambda root, *args: commands[args])
    commit, blocks = window_gate.load_registration(registration)
    assert commit == "registration" and blocks == window_gate.gate_schedule()
    for change in ({"offsets": {"expert": 9_000_000, "range_expert": 9_060_000}}, {"blocks": 9},
                   {"arms": ["window_120", "capped_all"]}, {"window": 240}, {"source_revision": "other"}):
        commands.update(_commands({**window_gate.manifest_template("source"), **change}))
        with pytest.raises(ValueError, match="manifest must match"):
            window_gate.load_registration(registration)
    commands.update(_commands(window_gate.manifest_template("source")))
    commands[("status", "--porcelain", "--untracked-files=all")] = "?? local.py"
    with pytest.raises(ValueError, match="worktree must be clean"):
        window_gate.load_registration(registration)
    commands[("status", "--porcelain", "--untracked-files=all")] = ""
    commands[("diff", "--name-only", "source", "registration")] = "backend/simulation/agent_cli.py"
    with pytest.raises(ValueError, match="may only add the registration"):
        window_gate.load_registration(registration)
    with pytest.raises(ValueError, match="canonical path"):
        window_gate.load_registration(tmp_path / "prereg-window-120.md")


def test_arm_authorization_matches_the_frozen_specs(monkeypatch, tmp_path):
    blocks = window_gate.gate_schedule()
    monkeypatch.setattr(window_gate, "load_registration", lambda path: ("commit", blocks))
    config = blocks[0].config("holdout")
    specs = {spec.name: spec for spec in window_gate.ARMS}
    for name, spec in specs.items():
        profile_dir = tmp_path if spec.persistent else None
        assert window_gate.authorize_arm("r", config, "expert", name, profile_dir, spec.research) == "commit"
    with pytest.raises(ValueError, match="does not match"):
        window_gate.authorize_arm("r", config, "expert", "window_120", tmp_path, specs["capped_all"].research)
    with pytest.raises(ValueError, match="does not match"):
        window_gate.authorize_arm("r", config, "expert", "fresh_capped", tmp_path, specs["fresh_capped"].research)
    with pytest.raises(ValueError, match="does not match"):
        window_gate.authorize_arm("r", config, "range_expert", "capped_all", tmp_path, specs["capped_all"].research)
    other = DuplicateConfig(pairs=8, session_hands=60, seed_set="holdout", seed_offset=9_000_000)
    with pytest.raises(ValueError, match="does not match"):
        window_gate.authorize_arm("r", other, "expert", "capped_all", tmp_path, specs["capped_all"].research)
    with pytest.raises(ValueError, match="does not match"):
        window_gate.authorize_arm("r", config, "expert", "cap", tmp_path, specs["capped_all"].research)


def test_holdout_runs_dispatch_on_the_registration(monkeypatch, tmp_path):
    block = window_gate.gate_schedule()[0]
    calls = []

    def refuse(*args):
        calls.append(args[3])
        raise ValueError("window gate refused")

    monkeypatch.setattr(window_gate, "authorize_arm", refuse)
    with pytest.raises(ValueError, match="window gate refused"):
        agent_cli.run_sessions(tmp_path / "out", "capped_all", "expert", block.config("holdout"), resume=False,
                               profile_dir=tmp_path / "p", registration=tmp_path / "prereg-window-120.md",
                               research=window_gate.ARMS[1].research)
    assert calls == ["capped_all"] and not (tmp_path / "out").exists()
    with pytest.raises(ValueError, match="committed --registration"):
        agent_cli.run_sessions(tmp_path / "out", "fresh", "expert", block.config("holdout"), resume=False)
    with pytest.raises(ValueError, match="canonical path"):
        agent_cli.run_sessions(tmp_path / "out", "fresh", "expert", block.config("holdout"), resume=False,
                               registration=tmp_path / "prereg-cap-locks.md")
    assert calls == ["capped_all"] and not (tmp_path / "out").exists()


def _fake_play(diverge, interrupt=False):
    from simulation.history import HISTORY_SCHEMA_VERSION, HandHistory

    interrupted = [interrupt]

    def pair(config, strategy, opponent, seed, *, learning=None, diagnostics, research):
        session = config.seeds().index(seed) + 1
        if interrupted[0] and session == 3:
            interrupted[0] = False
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
        payoff = 0
        if research.window and session >= diverge:
            payoff = 7
        elif learning is None and session >= 2:
            payoff = 3
        return DuplicatePair(seed, payoff, 0, 0, 0, True, config.session_hands)

    return pair


def test_runner_resumes_and_checks_session_one_and_two_parity(monkeypatch, tmp_path):
    block = schedule("development", DEV_STARTS, 1)[0]
    monkeypatch.setattr(agent_cli, "play_duplicate_pair", _fake_play(diverge=3, interrupt=True))
    with pytest.raises(KeyboardInterrupt):
        cap_gate._run_block(tmp_path / "resumed", block, "development", None, window_gate.ARMS)
    cap_gate._run_block(tmp_path / "resumed", block, "development", None, window_gate.ARMS)
    evidence = cap_gate.block_evidence(tmp_path / "resumed", block, "development", None, window_gate.ARMS,
                                       window_gate.PARITY)
    rates = {arm: [row["bb_per_100"] for row in report["by_session"]] for arm, report in evidence.items()}
    assert rates["window_120"][:2] == rates["capped_all"][:2]
    assert rates["window_120"][0] == rates["fresh_capped"][0] != rates["fresh_capped"][1]
    assert rates["window_120"][2] != rates["capped_all"][2]
    assert evidence["window_120"]["profile_hands"]["final"] == {"a": 120, "b": 120}
    assert evidence["capped_all"]["profile_hands"]["final"] == {"a": 480, "b": 480}

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", _fake_play(diverge=2))
    cap_gate._run_block(tmp_path / "early", block, "development", None, window_gate.ARMS)
    # The December 4 checks alone accept it; the registered session-2 parity does not.
    assert cap_gate.block_evidence(tmp_path / "early", block, "development", None, window_gate.ARMS)
    with pytest.raises(ValueError, match="session-2 outcomes differ"):
        cap_gate.block_evidence(tmp_path / "early", block, "development", None, window_gate.ARMS,
                                window_gate.PARITY)
    status = cap_gate._status(tmp_path / "early", [block], "development", None, False, 0, window_gate.ARMS,
                              window_gate.PARITY)
    assert status["complete_blocks"] == 0 and "session-2" in status["integrity_errors"][0]


def _status(complete=16):
    return {"complete_blocks": complete, "planned_blocks": 16, "integrity_errors": [],
            "opponents": {opponent: {arm: dict.fromkeys((*cap_gate.DIAGNOSTICS, "failed"), 0)
                                     for arm in window_gate.NAMES} for opponent in OPPONENTS}}


def _samples(deltas, late=0):
    def block(delta):
        rates = {"window_120": delta, "capped_all": 0, "fresh_capped": 50}
        return {arm: {"by_session": [{"bb_per_100": 999}] + [{"bb_per_100": rate}] * 3
                      + [{"bb_per_100": rate + (late if arm == "window_120" else 0)}] * 4}
                for arm, rate in rates.items()}

    return {opponent: [block(delta)] * 8 for opponent, delta in zip(OPPONENTS, deltas, strict=True)}


def test_registered_rule_and_descriptive_comparisons():
    report = analyze(_samples((40, 20)), _status())
    assert report["verdict"] == "PASS"
    primary = report["contrasts"]["window_120_minus_capped_all"]
    assert primary["2–8"]["pooled"] == {"bb_per_100": 30,
                                         "interval": {"confidence_level": .95, "lower": 30, "upper": 30}}
    assert report["contrasts"]["capped_all_minus_fresh_capped"]["2–8"]["pooled"]["bb_per_100"] == -50
    assert report["contrasts"]["window_120_minus_fresh_capped"]["2–8"]["expert"]["bb_per_100"] == -10
    split = analyze(_samples((40, 20), late=14), _status())["contrasts"]["window_120_minus_capped_all"]
    assert split["2–4"]["pooled"]["bb_per_100"] == 30 and split["5–8"]["pooled"]["bb_per_100"] == 44
    assert split["2–8"]["pooled"]["bb_per_100"] == pytest.approx(38)

    assert analyze(_samples((10, -10)), _status())["verdict"] == "FAIL"  # Pooled lower bound must exceed 0.
    assert analyze(_samples((130, -60)), _status())["verdict"] == "FAIL"  # Each opponent lower bound > -60.
    assert analyze(_samples((130, -59)), _status())["verdict"] == "PASS"
    incomplete = analyze(_samples((40, 20)), _status(15))
    assert incomplete["verdict"] == "FAIL" and incomplete["contrasts"] == {}
    dirty = _status()
    dirty["opponents"]["range_expert"]["fresh_capped"]["deal_mismatches"] = 1
    assert analyze(_samples((40, 20)), dirty)["verdict"] == "FAIL"
    broken = {**_status(), "integrity_errors": ["expert block 3: session-2 outcomes differ"]}
    assert analyze(_samples((40, 20)), broken)["verdict"] == "FAIL"


def test_bootstrap_matches_the_registered_procedure():
    import random
    from statistics import mean

    from simulation.cap_gate_analysis import _estimate

    rng = random.Random(5)
    samples = _samples((0, 0))
    for opponent in OPPONENTS:
        samples[opponent] = [
            {arm: {"by_session": [{"bb_per_100": rng.uniform(-200, 200)} for _ in range(8)]}
             for arm in window_gate.NAMES} for _ in range(8)]
    primary = analyze(samples, _status())["contrasts"]["window_120_minus_capped_all"]["2–8"]
    groups = [[mean(w["bb_per_100"] - c["bb_per_100"] for w, c in zip(
        block["window_120"]["by_session"][1:], block["capped_all"]["by_session"][1:])) for block in samples[o]]
        for o in OPPONENTS]
    assert primary["pooled"] == _estimate(groups)
    assert primary["expert"] == _estimate([groups[0]])
