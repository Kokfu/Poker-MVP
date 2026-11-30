"""Opt-in controls for paired development experiments on profile carryover."""

from dataclasses import dataclass

from .opponent_model import OpponentModel


DECAY_HALF_LIFE_HANDS = 300
_RETENTION = 0.5 ** (1 / DECAY_HALF_LIFE_HANDS)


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

    def __bool__(self):
        return self.decay or self.cap or self.disable_opponent_read
