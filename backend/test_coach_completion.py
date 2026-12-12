"""Manual heads-up completion, learning and save retries."""
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
import pytest

from coach.service import Spot, SpotAction, profile_for, spot_to_dict
from coach.store import HandStore
from main import app
from solver.bot import AdaptiveSolverBot
from solver.showdown import hand_percentile


def showdown(cards=None):
    return spot_to_dict(Spot(
        hero_cards=["As", "Kd"], hero_position="big_blind", villain_cards=cards,
        board=["2c", "7d", "9h", "Js", "3c"],
        actions=[SpotAction("villain", "raise", 250), SpotAction("hero", "call")]
                + [SpotAction("hero", "check"), SpotAction("villain", "check")] * 3,
    ))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("COACH_DB_PATH", str(tmp_path / "hands.sqlite"))
    return TestClient(app)


@pytest.mark.parametrize("cached", [False, True])
def test_only_entered_cards_teach_showdown_strength(tmp_path, cached):
    store = HandStore(tmp_path / "profile.sqlite")

    def learn():
        observer = AdaptiveSolverBot(seed=0)
        observer.cache_solves = cached
        model = profile_for(store, "A/B", observer)
        assert model.hands_observed == observer.showdown_model.hands
        return observer.showdown_model

    store.add("A/B", showdown())
    unknown = learn()
    assert unknown.opportunities == {"decisions": 4, "aggressive": 1, "call": 0}
    assert unknown.percentiles == {"aggressive": [], "call": []}
    if cached:
        assert learn() is unknown

    # Even the exact same pair as the replay placeholder counts if explicitly entered.
    store.add("A/B", showdown(["Ac", "Ad"]))
    mixed = learn()
    assert mixed.opportunities == {"decisions": 8, "aggressive": 2, "call": 0}
    assert mixed.percentiles == {"aggressive": [hand_percentile(("Ac", "Ad"), ())], "call": []}
    if cached:
        assert learn() is mixed


def test_showdown_net_tracks_only_the_current_cards(client):
    for cards, net in [(None, None), (["Ac", "Ad"], -250), (["Qc", "Td"], 250),
                       (["Ah", "Kh"], 0), (None, None)]:
        result = client.post("/api/coach/advise", json=showdown(cards)).json()
        assert result["status"] == "hand_complete"
        assert result["summary"].get("hero_net") == net
    assert HandStore().opponents() == []


def test_retry_after_lost_response_cannot_duplicate_a_hand(client):
    payload = {**showdown(), "opponent": "A/B", "save_id": "a" * 32}

    def submit(_):
        return client.post("/api/coach/hands", json=payload).raise_for_status().json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, range(2)))
    assert all(r["opponent_profile"]["hands_observed"] == 1 for r in responses)
    assert submit(None)["logged"]
    for changed in ({"opponent": "Other"}, {"villain_cards": ["Ac", "Ad"]}):
        assert client.post("/api/coach/hands", json={**payload, **changed}).status_code == 422
    payload["save_id"] = "b" * 32
    assert submit(None)["opponent_profile"]["hands_observed"] == 2
    del payload["save_id"]
    assert submit(None)["opponent_profile"]["hands_observed"] == 3
    assert HandStore().opponents() == [("A/B", 3)]


@pytest.mark.parametrize("name", ["A/B", "../hands", "A ?&+#%/雪"])
def test_query_name_is_exact_and_deletion_is_scoped(client, name):
    for opponent in ("A", name):
        client.post("/api/coach/hands", json={**showdown(), "opponent": opponent}).raise_for_status()
    query = {"name": name}
    profile = client.get("/api/coach/opponent", params=query).json()
    assert profile["name"] == name and profile["profile"]["hands_observed"] == 1
    hands = client.get("/api/coach/opponent/hands", params=query).json()
    assert len(hands) == 1 and hands[0]["spot"] == showdown()
    assert client.delete("/api/coach/opponent", params=query).json() == {"deleted": 1}
    assert client.get("/api/coach/opponent/hands", params=query).json() == []
    assert client.get("/api/coach/opponents/A").json()["profile"]["hands_observed"] == 1
    assert len(client.get("/api/coach/opponents/A/hands").json()) == 1
