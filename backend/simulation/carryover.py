"""Opt-in controls for paired development experiments on profile carryover."""

from dataclasses import asdict, dataclass

from .opponent_model import OpponentModel


DECAY_HALF_LIFE_HANDS = 300
_RETENTION = 0.5 ** (1 / DECAY_HALF_LIFE_HANDS)
_RESETS = ("agent_reset", "opponent_reset")


class DecayedActionModel(OpponentModel):
    """Age the action counts before adding each newly completed hand."""

    def update(self, history):
        for stats in (self.stats, *self.street_stats.values()):
            for count in stats.values():
                count.opportunities *= _RETENTION
                count.occurrences *= _RETENTION
        super().update(history)


@dataclass(frozen=True)
class CarryoverResearch:
    decay: bool = False
    cap: bool = False
    disable_opponent_read: bool = False
    window: int | None = None
    weights: str | None = None
    # Session resets for carryover arms (both off by default). `agent_reset` clears only the
    # solver agent's read of the opponent at each session start; `opponent_reset` clears only
    # the opposing bot's read of the agent. The other side keeps carrying over.
    agent_reset: bool = False
    opponent_reset: bool = False

    def __post_init__(self):
        if self.window is not None and (type(self.window) is not int or self.window < 1):
            raise ValueError("window must be a positive number of hands")
        if self.weights not in (None, "confidence", "capped", "low"):
            raise ValueError("weights must be confidence, capped or low")
        if self.cap and self.weights is not None:
            raise ValueError("choose either cap or weights")
        if self.decay and self.window is not None:
            raise ValueError("decay and window cannot be combined")
        if (self.agent_reset or self.opponent_reset) and (self.decay or self.window is not None):
            raise ValueError("session resets cannot be combined with decay or window")

    def __bool__(self):
        return (self.decay or self.cap or self.disable_opponent_read or self.window is not None
                or self.weights is not None or self.agent_reset or self.opponent_reset)

    def checkpoint_settings(self):
        # The reset flags are recorded only when set, so earlier checkpoints keep their headers.
        return {key: value for key, value in asdict(self).items()
                if value is not None and not (key in _RESETS and value is False)}
