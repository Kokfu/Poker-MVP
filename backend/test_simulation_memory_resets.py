"""The night-9 session resets: each flag forgets exactly one side's read of the other."""

import pytest

from simulation import agent_cli, duplicate_evaluation
from simulation.actions import Action
from simulation.agent_profiles import restore_profiles
from simulation.bots import PokerBot
from simulation.carryover import CarryoverResearch
from simulation.duplicate_evaluation import DuplicateConfig, play_duplicate_pair
from solver.showdown import ShowdownModel

# Development offsets outside every study and test range used so far (night 9 study: 250,000+).
CONFIG = DuplicateConfig(pairs=3, session_hands=4, seed_offset=246_000)
CAPPED = CarryoverResearch(weights="capped")


class FakePlayer(PokerBot):
    """A cheap player whose choices depend on its read, and which logs that read at session start."""

    def __init__(self, role, start, log):
        super().__init__(start)
        self.role, self.start, self.log = role, start, log
        self.showdown_model = ShowdownModel()
        self.logged = False

    def observe_completed_hand(self, history, seat):
        self.showdown_model.observe(history, "b" if seat == "a" else "a")

    def decide(self, observation):  # pragma: no cover - the engine calls decide_decision
        return self._passive(observation)

    def decide_decision(self, observation):
        profile = observation.opponent_profile
        read = (profile.hands_observed if profile is not None else None, self.showdown_model.hands)
        if not self.logged:
            # Every bot acts preflop in hand 1 (the small blind always completes), before any hand ends.
            self.log.append((self.role, self.start, *read))
            self.logged = True
        state = observation.decision_state
        legal = state.legal_actions
        if state.street == "preflop":
            return Action("check") if "check" in legal else Action("call")
        signal = (sum(read) + len(state.board_cards)) % 3
        if "bet" in legal and signal == 0 and state.minimum_legal_target is not None:
            return Action("bet", state.minimum_legal_target)
        if "check" in legal:
            return Action("check")
        return Action("fold") if signal == 1 else Action("call")


def _fake(monkeypatch):
    log = []
    monkeypatch.setattr(duplicate_evaluation, "_bot", lambda name, start, role, iterations: FakePlayer(role, start, log))
    return log


def _run(monkeypatch, tmp_path, name, research, persistent=True):
    log = _fake(monkeypatch)
    report = agent_cli.run_sessions(tmp_path / name, name, "expert", CONFIG, resume=False,
                                    profile_dir=tmp_path / name / "profiles" if persistent else None,
                                    research=research, opening_weights="capped")
    return report, log


def _reads(log, role):
    """Per session start: the hands in the read of the other player and in the bot's showdown model."""
    return [entry[2:] for entry in log if entry[0] == role]


def test_flags_are_off_by_default_and_keep_earlier_checkpoint_headers():
    assert CarryoverResearch().agent_reset is False and CarryoverResearch().opponent_reset is False
    assert not CarryoverResearch()
    assert CarryoverResearch(agent_reset=True) and CarryoverResearch(opponent_reset=True)
    assert CAPPED.checkpoint_settings() == {"decay": False, "cap": False, "disable_opponent_read": False,
                                            "weights": "capped"}
    both = CarryoverResearch(weights="capped", agent_reset=True, opponent_reset=True).checkpoint_settings()
    assert both["agent_reset"] is True and both["opponent_reset"] is True
    for invalid in ({"window": 60}, {"decay": True}):
        with pytest.raises(ValueError, match="session resets cannot be combined"):
            CarryoverResearch(agent_reset=True, **invalid)
        with pytest.raises(ValueError, match="session resets cannot be combined"):
            CarryoverResearch(opponent_reset=True, **invalid)


def test_resets_require_a_profile_directory(tmp_path):
    for research in (CarryoverResearch(agent_reset=True), CarryoverResearch(opponent_reset=True)):
        with pytest.raises(ValueError, match="require a profile directory"):
            agent_cli.run_sessions(tmp_path, "fresh", "expert", CONFIG, resume=False, research=research)


def test_each_flag_resets_exactly_one_side(monkeypatch, tmp_path):
    arms = {
        "capped_all": CAPPED,
        "agent_reset": CarryoverResearch(weights="capped", agent_reset=True),
        "opponent_reset": CarryoverResearch(weights="capped", opponent_reset=True),
    }
    reads = {}
    for name, research in arms.items():
        report, log = _run(monkeypatch, tmp_path, name, research)
        # Both orientations log a strategy and an opponent read in each of three sessions.
        reads[name] = {role: _reads(log, role) for role in ("strategy", "opponent")}
        assert len(reads[name]["strategy"]) == len(reads[name]["opponent"]) == 6
        agent_hands = CONFIG.session_hands if name == "agent_reset" else CONFIG.pairs * CONFIG.session_hands
        assert report["profile_hands"]["final"] == {"a": agent_hands, "b": agent_hands}
    carried = [(4 * session, 4 * session) for session in range(3) for _ in "ab"]
    empty = [(0, 0)] * 6
    assert reads["capped_all"] == {"strategy": carried, "opponent": carried}
    assert reads["agent_reset"] == {"strategy": empty, "opponent": carried}
    assert reads["opponent_reset"] == {"strategy": carried, "opponent": empty}


def _sessions(tmp_path, name, report, persistent=True):
    import json

    if persistent:
        data = json.loads((tmp_path / name / "profiles" / "expert.profile.json").read_text(encoding="utf-8"))
        return data["runs"][name]["sessions"]
    lines = (tmp_path / name / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()[1:]
    return [{key: value for key, value in json.loads(line).items() if key != "session"} for line in lines]


def test_both_flags_play_like_fresh_profiles_and_neither_like_carryover(monkeypatch, tmp_path):
    both, both_log = _run(monkeypatch, tmp_path, "both_reset",
                          CarryoverResearch(weights="capped", agent_reset=True, opponent_reset=True))
    fresh, fresh_log = _run(monkeypatch, tmp_path, "fresh_capped", CAPPED, persistent=False)
    off, off_log = _run(monkeypatch, tmp_path, "flags_off",
                        CarryoverResearch(weights="capped", agent_reset=False, opponent_reset=False))
    carried, carried_log = _run(monkeypatch, tmp_path, "capped_all", CAPPED)
    assert both_log == fresh_log
    assert _sessions(tmp_path, "both_reset", both) == _sessions(tmp_path, "fresh_capped", fresh, persistent=False)
    assert both["by_session"] == fresh["by_session"]
    assert off_log == carried_log
    assert _sessions(tmp_path, "flags_off", off) == _sessions(tmp_path, "capped_all", carried)
    assert off["research"] == carried["research"]
    # The fake player's choices depend on its read, so the carried arm must differ after session 1.
    assert carried_log != fresh_log
    assert carried["by_session"][0] == fresh["by_session"][0]


def test_checkpoint_header_binds_the_flags_so_a_resume_cannot_mix_arms(monkeypatch, tmp_path):
    log = _fake(monkeypatch)
    real = duplicate_evaluation._play_sessions
    calls = []

    def interrupt(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return real(*args, **kwargs)

    monkeypatch.setattr(duplicate_evaluation, "_play_sessions", interrupt)
    profiles = tmp_path / "profiles"
    agent = CarryoverResearch(weights="capped", agent_reset=True)
    with pytest.raises(KeyboardInterrupt):
        agent_cli.run_sessions(tmp_path, "arm", "expert", CONFIG, resume=False, profile_dir=profiles,
                               research=agent, opening_weights="capped")
    for other in (CarryoverResearch(weights="capped", opponent_reset=True), CAPPED,
                  CarryoverResearch(weights="capped", agent_reset=True, opponent_reset=True)):
        # The ledger's identity records the research settings, so a different arm is refused.
        with pytest.raises(ValueError, match="does not match"):
            agent_cli.run_sessions(tmp_path, "arm", "expert", CONFIG, resume=True, profile_dir=profiles,
                                   research=other, opening_weights="capped")
    resumed = agent_cli.run_sessions(tmp_path, "arm", "expert", CONFIG, resume=True, profile_dir=profiles,
                                     research=agent, opening_weights="capped")
    assert resumed["research"]["agent_reset"] is True and "opponent_reset" not in resumed["research"]
    monkeypatch.setattr(duplicate_evaluation, "_play_sessions", real)
    baseline, _ = _run(monkeypatch, tmp_path, "baseline", agent)
    assert resumed["by_session"] == baseline["by_session"]
    assert log  # the fake player was used throughout


def test_real_bots_with_both_resets_match_fresh_profiles():
    """Without fakes: solver_adaptive against expert, with a reset learning profile, plays as fresh."""
    config = DuplicateConfig(pairs=2, session_hands=3, seed_offset=246_100)
    both = CarryoverResearch(weights="capped", agent_reset=True, opponent_reset=True)
    profiles = restore_profiles(None)
    for seed in config.seeds():
        reset = play_duplicate_pair(config, "solver_adaptive", "expert", seed, learning=profiles,
                                    diagnostics={}, research=both)
        fresh = play_duplicate_pair(config, "solver_adaptive", "expert", seed, diagnostics={}, research=CAPPED)
        assert reset == fresh
    assert profiles["a"].models["b"].hands_observed == config.session_hands
