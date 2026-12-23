"""The paired test of the Coach's strategy against plain ``solver``."""
from copy import deepcopy
import json

import pytest

from simulation import gain_over_gto as gain
from simulation.duplicate_evaluation import SEED_SETS


@pytest.fixture(scope="module")
def played():
    """One short session of both arms, long enough for reads to reach a lock weight.

    Also records every lock weight the solver looked up and every request for locks."""
    from solver import bot, exploit

    weights, requests = {}, {}
    weight, locks = exploit._weight, bot.tree_locks
    results = {}
    with pytest.MonkeyPatch.context() as patch:
        for arm in gain.ARMS:
            seen, asked = weights.setdefault(arm, []), requests.setdefault(arm, [])

            def spy_weight(evidence, weighting="confidence"):
                seen.append((weighting, weight(evidence, weighting)))
                return seen[-1][1]

            def spy_locks(*args, **kwargs):
                asked.append(1)
                return locks(*args, **kwargs)

            patch.setattr(exploit, "_weight", spy_weight)
            patch.setattr(bot, "tree_locks", spy_locks)
            results[arm] = gain.play_arm("leak_limper", 0, arm, "development", 12)
    return {**results, "weights": weights, "requests": requests}

def fake(opponent, index, arm, setting="development", hands=200, chips=0):
    config = gain.session_config(opponent, index, setting, hands)
    deals = [[["2c2d", "3c3d", "4c5c6c"]] * hands] * 2
    return {"first_seed": config.seeds()[0], "strategy": gain.ARMS[arm][0], "nets": [[chips] * hands] * 2, "deals": deals,
            **dict.fromkeys(gain.DIAGNOSTICS, 0), "reads_opponent": [arm == "coach"] * 2,
            "lock_weighting": ["capped" if arm == "coach" else "confidence"] * 2,
            "locked_decisions": 5 if arm == "coach" else 0, "decisions": 10, "seconds": 1.0}


def fakes(sessions, coach_chips):
    """Records where the coach arm wins ``coach_chips(opponent, session)`` per hand and solver breaks even."""
    plan = gain.plan_for("development", sessions, 200, "test")
    return plan, {(name, i, arm): fake(name, i, arm, chips=coach_chips(name, i) if arm == "coach" else 0)
                  for name in gain.OPPONENTS for i in range(sessions) for arm in gain.ARMS}


@pytest.mark.slow
def test_both_arms_get_the_same_deals(played):
    solver, coach = played["solver"], played["coach"]
    assert solver["first_seed"] == coach["first_seed"] == 5_500_000
    assert solver["opponent_bot"] == coach["opponent_bot"] == "leak_limper"
    assert gain._between_arm_mismatches(solver, coach) == 0
    assert solver["deal_mismatches"] == coach["deal_mismatches"] == 0
    assert [deal[:2] for deal in solver["deals"][0]] == [deal[:2] for deal in coach["deals"][1]]
    changed = deepcopy(coach)
    changed["deals"][1][3][0] = "AsAh"
    assert gain._between_arm_mismatches(solver, changed) == 1


@pytest.mark.slow
def test_only_the_coach_arm_reads_and_it_uses_capped_locks(played):
    from solver.exploit import CAPPED_CONFIDENCE_WEIGHT

    assert played["solver"]["reads_opponent"] == [False, False] and played["solver"]["locked_decisions"] == 0
    assert not played["requests"]["solver"] and not played["weights"]["solver"]
    assert played["coach"]["reads_opponent"] == [True, True] and played["coach"]["locked_decisions"] > 0
    assert played["coach"]["lock_weighting"] == ["capped", "capped"] and played["requests"]["coach"]
    assert {weighting for weighting, _ in played["weights"]["coach"]} == {"capped"}
    used = {weight for _, weight in played["weights"]["coach"]}
    assert used <= set(CAPPED_CONFIDENCE_WEIGHT.values()) and max(used) > 0

def test_arms_match_the_coach_service():
    import inspect
    from coach import service

    assert 'else "capped"' in inspect.getsource(service.advise)
    assert gain.ARMS["coach"][0] == "solver_adaptive" and gain.ARMS["coach"][1].cap


@pytest.mark.slow
def test_an_arm_does_not_depend_on_earlier_play(played):
    gain.play_arm("leak_limper", 1, "coach", "development", 8)
    again = gain.play_arm("leak_limper", 0, "coach", "development", 12)
    assert {k: v for k, v in again.items() if k != "seconds"} == {k: v for k, v in played["coach"].items() if k != "seconds"}


def test_seed_ranges_are_separate_and_inside_their_sets():
    used = {}
    for setting in gain.SEED_STARTS:
        for name in gain.OPPONENTS:
            first = gain.session_config(name, 0, setting).seeds()[0]
            last = gain.session_config(name, gain.OPPONENT_SPAN // gain.HANDS - 1, setting).seeds()[0] + gain.HANDS
            assert last - first == gain.OPPONENT_SPAN
            used[first] = last
    ordered = sorted(used.items())
    assert all(end <= start for (_, end), (start, _) in zip(ordered, ordered[1:]))
    assert ordered[0][0] == 5_000_000 and ordered[7][1] < SEED_SETS["holdout"] < ordered[8][0] == 27_000_000
    with pytest.raises(ValueError):
        gain.session_config("expert", 500, "holdout")


def test_holdout_uses_the_holdout_mistake_rates():
    plan = gain.plan_for("holdout", 12, 200, "x")
    for name in gain.LEAKS:
        assert plan["opponents"][name]["rate"] == gain.LEAK_RATES[name]["holdout"]
    assert plan["opponents"]["expert"]["rate"] is None


def test_run_saves_each_arm_and_resumes(tmp_path, monkeypatch):
    class Inline:
        def __init__(self, max_workers): pass
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def submit(self, function, *args):
            from concurrent.futures import Future
            future = Future()
            try: future.set_result(function(*args))
            except Exception as error: future.set_exception(error)
            return future

    calls = []

    def play(opponent, index, arm, setting, hands):
        calls.append((opponent, index, arm))
        if len(calls) == 5:
            raise RuntimeError("stopped")
        return fake(opponent, index, arm, setting, hands)

    monkeypatch.setattr(gain, "ProcessPoolExecutor", Inline)
    monkeypatch.setattr(gain, "play_arm", play)
    plan = gain.plan_for("development", 2, 200, "development")
    first = gain.run(tmp_path, plan, 1)
    assert first["done"] == 31 and len(first["errors"]) == 1
    with pytest.raises(ValueError, match="not finished"):
        gain.load(tmp_path)
    failed = calls[4]
    calls.clear()
    assert gain.run(tmp_path, plan, 1) == {"done": 32, "planned": 32, "errors": []}
    assert calls == [failed]
    assert gain.analyse(*gain.load(tmp_path))["valid"]
    with pytest.raises(ValueError, match="different plan"):
        gain.run(tmp_path, gain.plan_for("development", 3, 200, "development"), 1)


@pytest.mark.parametrize("leaky,control,primary,safety", [
    (40, 0, "beats GTO-style play", "no meaningful harm"),
    (-40, -40, "worse", "harm"),
    (0, 0, "not proven", "no meaningful harm"),
])
def test_verdict_rules(leaky, control, primary, safety):
    noise = (-3, 1, 2)
    plan, records = fakes(3, lambda name, i: (leaky if name in gain.LEAKS else control) + noise[i])
    result = gain.analyse(plan, records)
    assert (result["primary"]["verdict"], result["safety"]["verdict"]) == (primary, safety)
    # 1 chip per hand is 1 bb/100 at 100 chips per big blind.
    assert result["primary"]["estimate"] == pytest.approx(leaky) and result["safety"]["estimate"] == pytest.approx(control)
    assert result == gain.analyse(plan, records)


def test_a_wide_interval_is_not_proven_and_opponents_weigh_equally():
    plan, records = fakes(3, lambda name, i: (-200, 0, 215)[i])
    result = gain.analyse(plan, records)
    assert result["primary"]["verdict"] == result["safety"]["verdict"] == "not proven"
    plan, records = fakes(3, lambda name, i: 60 if name == "leak_nit" else 0)
    assert gain.analyse(plan, records)["primary"]["estimate"] == pytest.approx(10)


def test_hand_ranges_use_the_right_hands():
    plan, records = fakes(2, lambda name, i: 0)
    for key, record in records.items():
        if key[2] == "coach":
            record["nets"] = [[1] * 50 + [2] * 50 + [3] * 100] * 2
    ranges = gain.analyse(plan, records)["hand_ranges"]
    assert [ranges[key]["leaky"]["estimate"] for key in ("1-50", "51-100", "101-200")] == [1, 2, 3]


@pytest.mark.parametrize("change", [
    lambda r: r["leak_nit", 0, "coach"].update(illegal_actions=1),
    lambda r: r["expert", 1, "solver"].update(solver_fallback_actions=1),
    lambda r: r["leak_nit", 0, "coach"].update(deal_mismatches=1),
    lambda r: r["leak_nit", 0, "coach"].update(lock_weighting=["confidence"] * 2),
    lambda r: r["leak_nit", 0, "solver"].update(locked_decisions=1),
    lambda r: r["leak_nit", 0, "solver"].update(first_seed=1),
    lambda r: r["leak_nit", 0, "coach"].update(deals=[[["2c2d", "3c3h", "4c5c6c"]] * 200] * 2),
])
def test_any_problem_makes_the_test_invalid(change):
    plan, records = fakes(2, lambda name, i: 10)
    assert gain.analyse(plan, records)["valid"]
    change(records)
    assert not gain.analyse(plan, records)["valid"]


def test_the_holdout_needs_a_committed_registration(tmp_path, monkeypatch):
    path = gain.REPOSITORY / "autopilot" / "prereg-gain-over-gto.md"
    plan = gain.plan_for("holdout", 12, 200, "abc")
    text = f"# Plan\n\n```json\n{json.dumps(plan)}\n```\n"
    answers = {"log": "c1", "status": "", "show": text, "diff": ""}
    monkeypatch.setattr(gain, "_git", lambda command, *rest: answers[command])
    assert gain.registered_plan(path) == (plan, "c1")
    for command, value in (("log", ""), ("status", " M backend/x.py"), ("show", "no plan"), ("diff", "backend/x.py")):
        with monkeypatch.context() as patch:
            patch.setitem(answers, command, value)
            with pytest.raises(ValueError):
                gain.registered_plan(path)
