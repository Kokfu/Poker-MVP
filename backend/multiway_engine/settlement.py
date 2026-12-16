"""Build contribution layers and award them in clockwise seat order."""

from dataclasses import dataclass
from typing import Mapping, Sequence


@dataclass(frozen=True, slots=True)
class PotLayer:
    cap: int
    amount: int
    contributors: tuple[int, ...]
    eligible: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class LayerAward:
    layer: PotLayer
    awards: tuple[tuple[int, int], ...]
    refund_to: int | None = None


@dataclass(frozen=True, slots=True)
class Settlement:
    layers: tuple[LayerAward, ...]
    contributions: tuple[int, ...]
    final_stacks: tuple[int, ...]
    net: tuple[int, ...]


def layers_for(contributions: Sequence[int], contenders: set[int]) -> tuple[PotLayer, ...]:
    """One pot per group of contenders, plus any unmatched top layer.

    A folded seat's smaller contribution adds chips to a pot but never starts a
    new one, so odd chips are split once per pot."""
    layers: list[PotLayer] = []
    previous = 0
    for cap in sorted(set(contributions) - {0}):
        contributors = tuple(seat for seat, amount in enumerate(contributions) if amount >= cap)
        eligible = tuple(seat for seat in contributors if seat in contenders)
        amount = (cap - previous) * len(contributors)
        if layers and len(contributors) > 1 and layers[-1].eligible == eligible:
            below = layers.pop()
            amount += below.amount
            contributors = below.contributors
        layers.append(PotLayer(cap, amount, contributors, eligible))
        previous = cap
    return tuple(layers)


def award_layers(
    layers: Sequence[PotLayer], scores: Mapping[int, int], odd_order: Sequence[int],
) -> tuple[LayerAward, ...]:
    result = []
    for layer in layers:
        if len(layer.contributors) == 1:
            seat = layer.contributors[0]
            result.append(LayerAward(layer, ((seat, layer.amount),), refund_to=seat))
            continue
        if not layer.eligible:
            raise RuntimeError("multiway pot has no eligible contender")
        best = min(scores[seat] for seat in layer.eligible)
        winners = [seat for seat in odd_order if seat in layer.eligible and scores[seat] == best]
        share, odd = divmod(layer.amount, len(winners))
        awards = tuple((seat, share + (index < odd)) for index, seat in enumerate(winners))
        result.append(LayerAward(layer, awards))
    return tuple(result)
