"""Versioned public history and prefix-scoped replay."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import TypeAdapter

from poker_analyzer import FULL_DECK

from .engine import BOARD_CARDS, NEXT_STREET, MultiwayHand, PublicState, Reveals, Transition, clockwise
from .settlement import layers_for

SCHEMA = "multiway-history 1.0"


@dataclass(frozen=True, slots=True)
class ReplayFrame:
    state: PublicState
    revealed: Reveals


@dataclass(frozen=True, slots=True)
class HandHistory:
    schema: str
    events: tuple[Transition, ...]

    @classmethod
    def from_hand(cls, hand: MultiwayHand) -> "HandHistory":
        history = cls(SCHEMA, hand.transitions)
        history.validate()
        return history

    def frame(self, index: int) -> ReplayFrame:
        if not 0 <= index < len(self.events):
            raise IndexError("history event index out of range")
        shown = next((event.revealed for event in self.events[:index + 1] if event.revealed), ())
        return ReplayFrame(self.events[index].after, shown)

    def validate(self) -> None:
        if self.schema != SCHEMA or len(self.events) < 5:
            raise ValueError("unsupported or incomplete multiway history")
        first, last = self.events[0], self.events[-1]
        if (first.kind != "hand_started" or first.before != first.after
                or first.before.street != "preflop" or first.before.pot
                or first.before.end is not None or last.kind != "settlement"):
            raise ValueError("invalid history endpoints")
        initial = first.before
        starts = tuple(seat.starting_stack for seat in initial.seats)
        count = len(starts)
        if not 3 <= count <= 6 or any(stack <= 0 for stack in starts):
            raise ValueError("invalid starting stacks")
        if not 0 <= initial.button < count or (
            initial.small_blind_seat, initial.big_blind_seat
        ) != clockwise(initial.button, count)[:2] or not 0 < initial.small_blind < initial.big_blind:
            raise ValueError("invalid blind and button settings")

        prev = initial
        for event in self.events:
            if event.before != prev:
                raise ValueError("disconnected history accounting")
            state = event.after
            if (
                state.button, state.small_blind_seat, state.big_blind_seat,
                state.small_blind, state.big_blind,
            ) != (
                initial.button, initial.small_blind_seat, initial.big_blind_seat,
                initial.small_blind, initial.big_blind,
            ):
                raise ValueError("fixed table settings changed")
            if (
                tuple(seat.starting_stack for seat in state.seats) != starts
                or state.pot + sum(seat.stack for seat in state.seats) != sum(starts)
                or any(seat.stack < 0 or not 0 <= seat.street_commitment <= seat.contribution for seat in state.seats)
            ):
                raise ValueError("invalid chip accounting")
            if event.kind == "street_started":
                if state.street != NEXT_STREET.get(prev.street) or state.board[:len(prev.board)] != prev.board:
                    raise ValueError("invalid board progression")
            elif state.street != prev.street or state.board != prev.board:
                raise ValueError("board changed outside its street reveal")
            if (
                len(state.board) != BOARD_CARDS[state.street]
                or len(set(state.board)) != len(state.board)
                or any(card not in FULL_DECK for card in state.board)
            ):
                raise ValueError("invalid board cards")
            if state.revision != prev.revision + (event.kind == "action"):
                raise ValueError("invalid transition revision")
            if event.kind == "action" and (
                event.seat is None or event.seat != prev.actor or event.action is None
            ):
                raise ValueError("invalid action event")
            if event.kind != "action" and event.action is not None:
                raise ValueError("unexpected action")
            if event.kind not in ("showdown", "fold_end") and state.end != prev.end:
                raise ValueError("unexpected hand end")
            if event.kind == "showdown":
                _validate_showdown(event)
            elif event.revealed:
                raise ValueError("private cards outside showdown")
            if event.kind == "fold_end" and (prev.end is not None or state.end != "fold"):
                raise ValueError("invalid fold ending")
            if event.kind != "settlement" and event.result is not None:
                raise ValueError("unexpected result")
            prev = state

        kinds = [event.kind for event in self.events]
        if (
            kinds.count("hand_started") != 1 or kinds.count("settlement") != 1
            or kinds.count("showdown") + kinds.count("fold_end") != 1
            or kinds[-2] not in ("showdown", "fold_end")
            or kinds[1:3] != ["blind_posted", "blind_posted"]
            or kinds.count("blind_posted") != 2
        ):
            raise ValueError("invalid event order")
        _validate_settlement(last, starts)

    def to_json(self) -> str:
        self.validate()
        return json.dumps(asdict(self), ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_json(cls, document: str) -> "HandHistory":
        history = _ADAPTER.validate_json(document, strict=True)
        # Reject any unknown keys, including inside accounting or award records.
        if json.loads(document) != json.loads(json.dumps(asdict(history))):
            raise ValueError("unknown or missing multiway history fields")
        history.validate()
        return history

    def write(self, path: Path) -> None:
        document = self.to_json()
        with Path(path).open("x", encoding="utf-8") as output:
            output.write(document + "\n")

    @classmethod
    def read(cls, path: Path) -> "HandHistory":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))


def _validate_showdown(event: Transition) -> None:
    state = event.after
    active = tuple(seat for seat, player in enumerate(state.seats) if player.status != "folded")
    cards = state.board + tuple(card for _, hole in event.revealed for card in hole)
    if (
        state.end != "showdown" or event.before.end is not None or state.street != "river"
        or len(active) < 2 or tuple(seat for seat, _ in event.revealed) != active
        or len(cards) != len(set(cards)) or any(card not in FULL_DECK for card in cards)
    ):
        raise ValueError("invalid showdown reveal")


def _validate_settlement(event: Transition, starts: tuple[int, ...]) -> None:
    state, before, result = event.after, event.before, event.result
    contenders = {i for i, seat in enumerate(before.seats) if seat.status != "folded"}
    paid = tuple(seat.contribution for seat in before.seats)
    if (
        result is None or result.contributions != paid or state.pot or state.wager
        or state.actor is not None or state.pending or state.end is None
        or (state.end == "fold" and len(contenders) != 1)
        or tuple(layer.layer for layer in result.layers) != layers_for(paid, contenders)
    ):
        raise ValueError("invalid settlement accounting")
    stacks = [seat.stack for seat in before.seats]
    for award in result.layers:
        owners = award.layer.contributors
        seats = tuple(seat for seat, _ in award.awards)
        if (
            not seats or len(set(seats)) != len(seats)
            or any(amount <= 0 for _, amount in award.awards)
            or sum(amount for _, amount in award.awards) != award.layer.amount
            or (len(owners) == 1 and (award.refund_to != owners[0] or seats != owners))
            or (len(owners) > 1 and (award.refund_to is not None or not set(seats) <= set(award.layer.eligible)))
        ):
            raise ValueError("invalid pot award or refund")
        for seat, amount in award.awards:
            stacks[seat] += amount
    if (
        tuple(stacks) != result.final_stacks or tuple(seat.stack for seat in state.seats) != result.final_stacks
        or result.net != tuple(stack - start for stack, start in zip(stacks, starts, strict=True))
    ):
        raise ValueError("invalid net result")


_ADAPTER = TypeAdapter(HandHistory)
