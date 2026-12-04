"""Serialization for the offline agent's paired opponent models."""
from dataclasses import asdict, dataclass, field

from solver.showdown import ShowdownModel

from .carryover import DecayedActionModel
from .history import HandHistory
from .history_service import hand_history_from_dict
from .opponent_model import OpponentModel, OpponentStats, SizedStats, SizingProfile


@dataclass
class OrientationProfile:
    models: dict[str, OpponentModel] = field(default_factory=lambda: {seat: OpponentModel(seat) for seat in ("a", "b")})
    showdowns: dict[str, ShowdownModel] = field(default_factory=dict)
    window_hands: list[HandHistory] = field(default_factory=list)
    showdown_counts: list[dict] = field(default_factory=list)

    def observe_window(self, history, seats, notify, limit, strategy_seat):
        """Age the strategy's read while preserving the opposing bot's observations."""
        opponent = "b" if strategy_seat == "a" else "a"
        showdown = self.showdowns.get(strategy_seat)
        before = _showdown_counts(showdown) if showdown is not None else {}
        notify(seats, history)
        self.window_hands.append(history)
        self.showdown_counts.append({key: value - before[key] for key, value in _showdown_counts(showdown).items()}
                                    if showdown is not None else {})
        self.models[strategy_seat].update(history)
        if len(self.window_hands) <= limit:
            self.models[opponent].update(history)
            return

        self.window_hands.pop(0)
        model = self.models[opponent] = OpponentModel(opponent)
        for retained in self.window_hands:
            model.update(retained)
        counts = self.showdown_counts.pop(0)
        if showdown is not None:
            showdown.hands -= counts["hands"]
            for key in showdown.opportunities:
                showdown.opportunities[key] -= counts[key]
            for key, values in showdown.percentiles.items():
                del values[:counts[f"percentiles_{key}"]]


def _showdown_counts(model):
    return {"hands": model.hands, **model.opportunities,
            **{f"percentiles_{key}": len(values) for key, values in model.percentiles.items()}}


def _restore_model(data, model_type):
    return model_type(
        player=data["player"],
        hands_observed=data["hands_observed"],
        decisions_observed=data["decisions_observed"],
        stats={key: OpponentStats(**value) for key, value in data["stats"].items()},
        street_stats={street: {key: OpponentStats(**value) for key, value in stats.items()}
                      for street, stats in data["street_stats"].items()},
        sizing=SizingProfile(**data["sizing"]),
        street_sizing={street: SizingProfile(**value) for street, value in data["street_sizing"].items()},
        sized_stats={key: SizedStats(**value) for key, value in data["sized_stats"].items()},
    )


def restore_profiles(data, *, decay=False) -> dict[str, OrientationProfile]:
    profiles = {}
    for orientation, opponent in (("a", "b"), ("b", "a")):
        model_types = {seat: DecayedActionModel if decay and seat == opponent else OpponentModel
                       for seat in ("a", "b")}
        if data is None:
            profiles[orientation] = OrientationProfile(
                models={seat: model_type(seat) for seat, model_type in model_types.items()}
            )
            continue
        record = data[orientation]
        profiles[orientation] = OrientationProfile(
            models={seat: _restore_model(record["models"][seat], model_type)
                    for seat, model_type in model_types.items()},
            showdowns={seat: ShowdownModel(**value) for seat, value in record["showdowns"].items()},
            window_hands=[hand_history_from_dict(hand) for hand in record.get("window_hands", [])],
            showdown_counts=record.get("showdown_counts", []),
        )
    return profiles


def encode_profiles(profiles) -> dict:
    return {orientation: {key: value for key, value in asdict(profile).items()
                          if key in ("models", "showdowns") or value}
            for orientation, profile in profiles.items()}


def opponent_hands(profiles) -> dict[str, int]:
    if profiles is None:
        return {"a": 0, "b": 0}
    return {seat: profiles[seat]["models"][other]["hands_observed"] for seat, other in (("a", "b"), ("b", "a"))}
