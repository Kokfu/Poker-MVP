from types import SimpleNamespace

import pytest

from simulation import cap_block_pilot
from simulation.agent_cli import _save_summary


def test_arm_retries_from_a_committed_checkpoint(monkeypatch, tmp_path):
    calls = []
    result = {"complete": True}

    def subprocess_run(arguments, **kwargs):
        calls.append(arguments)
        if len(calls) == 1:
            profiles = tmp_path / "profiles"
            profiles.mkdir()
            (profiles / "expert.profile.json").write_text("{}", encoding="utf-8")
            return SimpleNamespace(returncode=1)
        _save_summary(tmp_path / "cap.summary.json", result)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cap_block_pilot.subprocess, "run", subprocess_run)

    assert cap_block_pilot._run_arm(tmp_path, "expert", 187000, "cap") == result
    assert "--cap" in calls[0] and "--resume" not in calls[0]
    assert calls[1] == calls[0] + ["--resume"]
    assert cap_block_pilot._run_arm(tmp_path, "expert", 187000, "cap") == result
    assert len(calls) == 2


def test_pilot_pairs_arms_within_disjoint_blocks_and_respects_pause(monkeypatch, tmp_path):
    calls = []

    def successful_arm(directory, opponent, offset, arm):
        calls.append((offset, arm))
        return {"offset": offset, "arm": arm}

    def paired_block(arms):
        assert {summary["arm"] for summary in arms.values()} == set(cap_block_pilot.ARMS)
        assert len({summary["offset"] for summary in arms.values()}) == 1
        return {"effect": 6}

    monkeypatch.setattr(cap_block_pilot, "_run_arm", successful_arm)
    monkeypatch.setattr(cap_block_pilot, "block_result", paired_block)
    marker = tmp_path / "pause"
    marker.touch()
    assert cap_block_pilot.run_pilot(tmp_path, "expert", 187000, 2)["paused"]
    assert calls == []
    marker.unlink()

    report = cap_block_pilot.run_pilot(tmp_path, "expert", 187000, 2)
    assert calls == [(offset, arm) for offset in (187000, 187480) for arm in cap_block_pilot.ARMS]
    assert len(report["completed_blocks"]) == 2
    assert report["effects"]["effect"]["bb_per_100"] == 6
    assert report["effects"]["effect"]["block_stdev"] == 0
    with pytest.raises(ValueError, match="different block plan"):
        cap_block_pilot.run_pilot(tmp_path, "expert", 187001, 2)


def test_pool_pilots_uses_independent_complete_blocks_and_rejects_shared_seeds():
    def report(offset, effect):
        return {
            "opponent": "expert", "sessions": 8, "session_hands": 60, "arms": ["saved", "fresh", "cap"],
            "first_offset": offset, "blocks": 2,
            "completed_blocks": [{"block": 1, "seed_offset": offset, "effects": {"effect": effect}}],
        }

    first, second = report(187000, 2), report(189000, 8)
    pooled = cap_block_pilot.pool_pilots([second, first])
    assert pooled["blocks"] == 2
    assert pooled["schedule_offsets"] == [187000, 189000]
    assert pooled["effects"]["effect"]["bb_per_100"] == 5
    with pytest.raises(ValueError, match="share development seeds"):
        cap_block_pilot.pool_pilots([first, report(187960 - 1, 8)])
