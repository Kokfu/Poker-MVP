import json
from types import SimpleNamespace

import pytest

from simulation import agent_cli
from simulation.actions import Action
from simulation.agent_profiles import encode_profiles, restore_profiles
from simulation.carryover import CarryoverResearch, DECAY_HALF_LIFE_HANDS, DecayedActionModel
from simulation.carryover_analysis import compare, compare_public_read
from simulation.duplicate_evaluation import DuplicateConfig, DuplicatePair
from solver.showdown import ShowdownModel


def test_action_decay_halves_counts_after_300_hands_and_resumes():
    profiles = restore_profiles(None, decay=True)
    model = profiles["a"].models["b"]
    model.stats["vpip"].observe(True)
    model.street_stats["turn"]["bet"].observe(False)
    empty_hand = SimpleNamespace(events=[])
    for _ in range(DECAY_HALF_LIFE_HANDS // 2):
        model.update(empty_hand)

    restored = restore_profiles(json.loads(json.dumps(encode_profiles(profiles))), decay=True)
    resumed = restored["a"].models["b"]
    assert isinstance(resumed, DecayedActionModel)
    assert not isinstance(restored["a"].models["a"], DecayedActionModel)
    assert isinstance(restored["b"].models["a"], DecayedActionModel)
    for _ in range(DECAY_HALF_LIFE_HANDS // 2):
        resumed.update(empty_hand)

    assert resumed.hands_observed == DECAY_HALF_LIFE_HANDS
    read = resumed.snapshot().statistics["vpip"]
    assert read.opportunities == pytest.approx(0.5)
    assert read.occurrences == pytest.approx(0.5)
    assert resumed.snapshot().street_statistics["turn"]["bet"].opportunities == pytest.approx(0.5)


def test_public_read_switch_only_hides_the_strategy_profile(monkeypatch, tmp_path):
    observations = {"strategy": [], "opponent": []}

    class SpyBot:
        def __init__(self, role):
            self.role = role

        def decide_decision(self, observation):
            observations[self.role].append(observation.opponent_profile)
            legal = observation.decision_state.legal_actions
            return Action("check" if "check" in legal else "fold")

    monkeypatch.setattr("simulation.duplicate_evaluation._bot",
                        lambda name, seed, role, iterations: SpyBot(role))
    config = DuplicateConfig(pairs=2, session_hands=2)
    research = CarryoverResearch(disable_opponent_read=True)
    report = agent_cli.run_sessions(tmp_path, "masked", "expert", config, resume=False, research=research)
    assert report["research"]["disable_opponent_read"] is True
    assert report["deal_mismatches"] == report["illegal_actions"] == 0
    assert observations["strategy"] and all(profile is not None for profile in observations["strategy"])
    assert observations["opponent"] and all(profile is None for profile in observations["opponent"])
    with pytest.raises(ValueError, match="resume parameters"):
        agent_cli.run_sessions(tmp_path, "masked", "expert", config, resume=True)


def test_carryover_analysis_pools_disjoint_schedules_and_rejects_invalid_evidence():
    def arm(offset, rates, saved):
        return {
            "agent": agent_cli.AGENT, "opponent": "expert",
            "configuration": DuplicateConfig(pairs=4, session_hands=3, seed_offset=offset).as_dict(),
            "by_session": [{"session": i, "hands": 6, "bb_per_100": rate}
                           for i, rate in enumerate(rates, start=1)],
            "sessions": 4, "hands": 24, "solver_fallback_coverage_sessions": 4,
            "deal_mismatches": 0, "illegal_actions": 0, "fallback_actions": 0,
            "solver_fallback_actions": 0, **({"persistent_learning": True} if saved else {}),
        }

    saved, fresh = arm(100, (0, 10, -10, -20), True), arm(100, (0, 0, 0, 0), False)
    prior = (arm(10, (0, 0, 10, 20), True), arm(10, (0, 0, 0, 0), False))
    result = compare(saved, fresh, prior)
    assert result["schedule"]["all"]["bb_per_100"] == -5
    assert result["pooled"]["all"]["pairs"] == 8
    assert result["pooled"]["early"]["bb_per_100"] == 2.5
    assert result["pooled"]["late"]["bb_per_100"] == 0
    with pytest.raises(ValueError, match="share deal seeds"):
        compare(saved, fresh, (saved, fresh))
    with pytest.raises(ValueError, match="nonzero illegal_actions"):
        compare({**saved, "illegal_actions": 1}, fresh)
    with pytest.raises(ValueError, match="different configuration"):
        compare(saved, prior[1])
    read_off = {"research": {"disable_opponent_read": True}}
    off_saved = {**arm(100, (0, 4, -2, -6), True), **read_off}
    off_fresh = {**fresh, **read_off}
    interaction = compare_public_read((saved, fresh), (off_saved, off_fresh))
    assert interaction["enabled_minus_disabled"]["all"]["bb_per_100"] == -4
    with pytest.raises(ValueError, match="same development schedule"):
        compare_public_read(prior, (off_saved, off_fresh))


def test_resume_replays_only_an_uncommitted_session(monkeypatch, tmp_path, capsys):
    config = DuplicateConfig(pairs=3, session_hands=5)
    first, second, third = config.seeds()
    played = []
    interrupt = True

    def play(config, strategy, opponent, seed, *, diagnostics):
        assert strategy == "solver_adaptive" and opponent == "tight"
        played.append(seed)
        if seed == second and interrupt:
            raise KeyboardInterrupt
        diagnostics["solver_fallback_actions"] = 0
        return DuplicatePair(seed, seed - first + 100, -50, 0, 0, True, config.session_hands)

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", play)
    with pytest.raises(KeyboardInterrupt):
        agent_cli.run_sessions(tmp_path, "test", "tight", config, resume=False, progress=True)
    assert played == [first, second]
    checkpoint = capsys.readouterr()
    assert not checkpoint.out
    assert checkpoint.err.rstrip().endswith("checkpoint test 1/3 sessions committed")
    ledger_path = tmp_path / "test.jsonl"
    header, legacy_session = ledger_path.read_text().splitlines()
    legacy_record = json.loads(legacy_session)
    del legacy_record["solver_fallback_actions"]
    ledger_path.write_text(f"{header}\n{json.dumps(legacy_record)}\n")
    with ledger_path.open("ab") as ledger:
        ledger.write(b'{"session":2,"partial')
    interrupt = False
    played.clear()
    summary = agent_cli.run_sessions(tmp_path, "test", "tight", config, resume=True, progress=True)
    assert played == [second, third]
    checkpoint = capsys.readouterr()
    assert not checkpoint.out
    assert [line.split(" checkpoint ")[-1] for line in checkpoint.err.splitlines()] == [
        "test 2/3 sessions committed", "test 3/3 sessions committed",
    ]
    assert summary["sessions"] == 3 and summary["hands"] == 30
    assert summary["bb_per_100"] == pytest.approx(5.5)
    assert [row["bb_per_100"] for row in summary["by_session"]] == [5, 5.5, 6]
    assert summary["early_vs_late"]["early_bb_per_100"] == 5
    assert summary["early_vs_late"]["late_bb_per_100"] == 5.75
    assert summary["solver_fallback_coverage_sessions"] == 2
    assert summary["solver_fallback_actions"] is None
    assert summary["confidence_interval"]["lower"] <= summary["bb_per_100"] <= summary["confidence_interval"]["upper"]
    assert json.loads((tmp_path / "test.summary.json").read_text()) == summary
    rows = [json.loads(line) for line in (tmp_path / "test.jsonl").read_text().splitlines()]
    assert [row["session"] for row in rows[1:]] == [1, 2, 3]
    played.clear()
    assert agent_cli.run_sessions(tmp_path, "test", "tight", config, resume=True) == summary
    assert played == []


def test_agent_refuses_to_reuse_an_existing_ledger_with_new_settings(monkeypatch, tmp_path):
    config = DuplicateConfig(pairs=1, session_hands=2)
    def play(config, strategy, opponent, seed, *, diagnostics):
        diagnostics["solver_fallback_actions"] = 0
        return DuplicatePair(seed, 0, 0, 0, 0, True, config.session_hands)

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", play)
    agent_cli.run_sessions(tmp_path, "existing", "tight", config, resume=False)
    with pytest.raises(FileExistsError):
        agent_cli.run_sessions(tmp_path, "existing", "tight", config, resume=False)
    with pytest.raises(ValueError, match="parameters"):
        agent_cli.run_sessions(tmp_path, "existing", "random", config, resume=True)


def test_learning_profile_persists_and_resumes_only_from_committed_session(monkeypatch, tmp_path):
    profile_dir = tmp_path / "profiles"
    config = DuplicateConfig(pairs=2, session_hands=4)
    first, second = config.seeds()
    starts = []
    interrupt = True

    def play(config, strategy, opponent, seed, *, learning, diagnostics):
        modeled = learning["a"].models["b"]
        showdown = learning["a"].showdowns.setdefault("a", ShowdownModel())
        starts.append((seed, modeled.hands_observed, showdown.percentiles["call"].copy()))
        modeled.hands_observed += config.session_hands
        modeled.stats["vpip"].observe(True)
        modeled.sizing.observe(.55)
        showdown.percentiles["call"].append(.25)
        learning["b"].models["a"].hands_observed += config.session_hands
        if seed == second and interrupt:
            raise KeyboardInterrupt
        diagnostics["solver_fallback_actions"] = 0
        return DuplicatePair(seed, 200, 100, 0, 0, True, config.session_hands)

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", play)
    with pytest.raises(KeyboardInterrupt):
        agent_cli.run_sessions(tmp_path, "first", "tight", config, resume=False, profile_dir=profile_dir)
    assert starts == [(first, 0, []), (second, 4, [.25])]
    with pytest.raises(ValueError, match="unfinished"):
        agent_cli.run_sessions(tmp_path, "second", "tight", config, resume=False, profile_dir=profile_dir)

    interrupt = False
    resumed = agent_cli.run_sessions(tmp_path, "first", "tight", config, resume=True, profile_dir=profile_dir)
    assert starts[-1] == (second, 4, [.25])
    assert resumed["profile_hands"] == {"initial": {"a": 0, "b": 0}, "final": {"a": 8, "b": 8}}
    assert resumed["early_vs_late"]["late_bb_per_100"] == 37.5
    assert "confidence_interval" not in resumed
    with pytest.raises(ValueError, match="overlap"):
        agent_cli.run_sessions(tmp_path, "second", "tight", config, resume=False, profile_dir=profile_dir)
    next_config = DuplicateConfig(pairs=2, session_hands=4, seed_offset=200)
    later = agent_cli.run_sessions(tmp_path, "second", "tight", next_config, resume=False, profile_dir=profile_dir)
    assert starts[-2] == (next_config.seeds()[0], 8, [.25, .25])
    assert later["profile_hands"] == {"initial": {"a": 8, "b": 8}, "final": {"a": 16, "b": 16}}
    assert agent_cli.run_sessions(tmp_path, "first", "tight", config, resume=True, profile_dir=profile_dir) == resumed
    with pytest.raises(FileExistsError):
        agent_cli.run_sessions(tmp_path, "first", "tight", config, resume=False)


@pytest.mark.parametrize("session_hands", [1, 3])
def test_agent_counts_solver_fallbacks_separately_from_engine_fallbacks(monkeypatch, tmp_path, session_hands):
    class FakeSolver:
        def __init__(self):
            self.fallback_count = 0

        def decide(self, observation):
            self.fallback_count += 1
            return Action("check" if "check" in observation.legal_actions else "fold")

    monkeypatch.setattr("simulation.duplicate_evaluation._bot", lambda *args: FakeSolver())
    config = DuplicateConfig(pairs=2, session_hands=session_hands)
    report = agent_cli.run_sessions(tmp_path, "fallback", "tight", config, resume=False)
    assert report["solver_fallback_actions"] == 4 * session_hands
    assert report["solver_fallback_coverage_sessions"] == 2
    assert report["fallback_actions"] == report["illegal_actions"] == report["deal_mismatches"] == 0


def test_inspect_reads_complete_sessions_without_repairing_a_partial_line(tmp_path, capsys):
    config = DuplicateConfig(pairs=3, session_hands=5, seed_offset=23)
    seeds = config.seeds()
    ledger = tmp_path / "running.jsonl"
    with ledger.open("wb") as handle:
        agent_cli._append(handle, {"format_version": 1, "agent": agent_cli.AGENT,
                                   "opponent": "tight", "configuration": config.as_dict()})
    assert agent_cli.inspect_ledger(ledger)["bb_per_100"] is None
    with ledger.open("ab") as handle:
        for index, seed in enumerate(seeds[:2], start=1):
            agent_cli._append(handle, {"session": index, "seed": seed, "net_seat_a": 100 * index,
                                       "net_seat_b": 0, "illegal_actions": 0, "fallback_actions": 0,
                                       "deal_verified": True, "hands_per_seat": 5, "solver_fallback_actions": 1})
        handle.write(b'{"session":3')
    before = ledger.read_bytes()
    assert agent_cli.main(["--inspect", str(ledger)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sessions"] == 2 and report["planned_sessions"] == 3 and not report["complete"]
    assert report["hands"] == 20 and report["bb_per_100"] == 15.0
    assert report["confidence_interval"]["lower"] <= 15 <= report["confidence_interval"]["upper"]
    assert report["solver_fallback_coverage_sessions"] == 2 and report["solver_fallback_actions"] == 2
    assert ledger.read_bytes() == before
    assert tuple(tmp_path.iterdir()) == (ledger,)


def test_independent_run_cannot_take_the_name_of_an_unfinished_learning_run(monkeypatch, tmp_path):
    config = DuplicateConfig(pairs=1, session_hands=4)

    def crash(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(agent_cli, "play_duplicate_pair", crash)
    with pytest.raises(KeyboardInterrupt):
        agent_cli.run_sessions(tmp_path / "out", "x", "tight", config, resume=False, profile_dir=tmp_path / "profiles")
    with pytest.raises(ValueError, match="learning run"):
        agent_cli.run_sessions(tmp_path / "out", "x", "tight", config, resume=False)
    assert not (tmp_path / "out" / "x.jsonl").exists()
