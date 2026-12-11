"""Authoritative betting and public accounting for one multiway hand."""

from dataclasses import dataclass
from random import Random
from typing import Literal, Sequence

from poker_analyzer import EVALUATOR, FULL_DECK
from simulation.actions import Action, ActionType

from .settlement import PotLayer, Settlement, award_layers, layers_for

Street = Literal["preflop", "flop", "turn", "river"]
Status = Literal["active", "folded", "all_in"]
End = Literal["fold", "showdown"]
BOARD_CARDS: dict[Street, int] = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}
NEXT_STREET: dict[Street, Street] = {"preflop": "flop", "flop": "turn", "turn": "river"}


def clockwise(after: int, seat_count: int) -> tuple[int, ...]:
    """Seat order starting immediately clockwise of the supplied seat."""
    return tuple((after + step) % seat_count for step in range(1, seat_count + 1))


def next_button(button: int, seat_count: int) -> int:
    if type(seat_count) is not int or not 3 <= seat_count <= 6:
        raise ValueError("a multiway table needs three to six seats")
    if type(button) is not int or not 0 <= button < seat_count:
        raise ValueError("invalid button seat")
    return (button + 1) % seat_count


@dataclass(frozen=True, slots=True)
class SeatState:
    starting_stack: int
    stack: int
    street_commitment: int = 0
    contribution: int = 0
    status: Status = "active"


@dataclass(frozen=True, slots=True)
class PublicState:
    seats: tuple[SeatState, ...]
    button: int
    small_blind_seat: int
    big_blind_seat: int
    small_blind: int
    big_blind: int
    street: Street
    board: tuple[str, ...]
    actor: int | None
    pending: tuple[int, ...]
    wager: int
    last_full_raise: int
    revision: int
    end: End | None

    @property
    def pot(self) -> int:
        return sum(seat.contribution for seat in self.seats)


@dataclass(frozen=True, slots=True)
class LegalActions:
    actions: tuple[ActionType, ...] = ()
    call_price: int = 0
    min_target: int | None = None
    max_target: int | None = None
    all_in_target: int | None = None


Reveals = tuple[tuple[int, tuple[str, str]], ...]
EventKind = Literal[
    "hand_started", "blind_posted", "turn", "action", "street_started", "runout",
    "fold_end", "showdown", "settlement",
]


@dataclass(frozen=True, slots=True)
class Observation:
    seat: int
    cards: tuple[str, str]
    state: PublicState
    legal: LegalActions
    layers: tuple[PotLayer, ...]
    revealed: Reveals


@dataclass(frozen=True, slots=True)
class Transition:
    kind: EventKind
    before: PublicState
    after: PublicState
    seat: int | None = None
    action: Action | None = None
    revealed: Reveals = ()
    result: Settlement | None = None


class MultiwayHand:
    def __init__(
        self, stacks: Sequence[int], small_blind: int, big_blind: int,
        button: int, *, deck_seed: int, record_history: bool = True,
    ):
        stacks = tuple(stacks)
        self._count = len(stacks)
        self._button = button
        self._small_seat = next_button(button, self._count)
        self._big_seat = next_button(self._small_seat, self._count)
        if any(type(stack) is not int or stack <= 0 for stack in stacks):
            raise ValueError("starting stacks must be positive integers")
        if not (
            type(small_blind) is int and type(big_blind) is int
            and 0 < small_blind < big_blind
        ):
            raise ValueError("blinds must be positive integers with small < big")
        if type(deck_seed) is not int:
            raise ValueError("deck_seed must be an integer")
        self._small_blind = small_blind
        self._big_blind = big_blind
        self._chip_total = sum(stacks)
        self._seats = [SeatState(stack, stack) for stack in stacks]
        self._street: Street = "preflop"
        self._end: End | None = None
        self._result: Settlement | None = None
        self._actor: int | None = None
        self._pending: set[int] = set()
        self._last_acted: dict[int, int] = {}
        self._wager = big_blind
        self._last_full_raise = big_blind
        self._revision = 1
        self._board: tuple[str, ...] = ()
        self._deck = list(FULL_DECK)
        Random(deck_seed).shuffle(self._deck)
        first = self._deal_round()
        second = self._deal_round()
        self._holes = tuple(zip(first, second, strict=True))
        self._events: list[Transition] | None = [] if record_history else None
        self._record("hand_started")
        self._commit(self._small_seat, small_blind)
        self._record("blind_posted", seat=self._small_seat)
        self._commit(self._big_seat, big_blind)
        self._record("blind_posted", seat=self._big_seat)
        self._pending = set(self._active())
        self._advance(self._big_seat)
        self._check_chips()

    def _deal_round(self) -> list[str]:
        cards = [""] * self._count
        for seat in clockwise(self._button, self._count):
            cards[seat] = self._deck.pop()
        return cards

    @property
    def state(self) -> PublicState:
        return PublicState(
            tuple(self._seats), self._button, self._small_seat, self._big_seat,
            self._small_blind, self._big_blind, self._street, self._board,
            self._actor, tuple(sorted(self._pending)), self._wager,
            self._last_full_raise, self._revision, self._end,
        )

    def _record(
        self, kind: EventKind, *, seat: int | None = None, action: Action | None = None,
        revealed: Reveals = (), result: Settlement | None = None,
    ) -> None:
        if self._events is None:
            return
        after = self.state
        before = self._events[-1].after if self._events else after
        self._events.append(Transition(kind, before, after, seat, action, revealed, result))

    @property
    def transitions(self) -> tuple[Transition, ...]:
        return tuple(self._events or ())

    def _revealed(self) -> Reveals:
        if self._end != "showdown":
            return ()
        return tuple(
            (i, self._holes[i]) for i, seat in enumerate(self._seats)
            if seat.status != "folded"
        )

    def observe(self, seat: int) -> Observation:
        if type(seat) is not int or not 0 <= seat < self._count:
            raise ValueError("invalid observation seat")
        return Observation(
            seat, self._holes[seat], self.state, self.legal_actions(seat),
            self.pot_layers(), self._revealed(),
        )

    @property
    def result(self) -> Settlement | None:
        return self._result

    def pot_layers(self) -> tuple[PotLayer, ...]:
        return layers_for(
            [seat.contribution for seat in self._seats],
            {i for i, seat in enumerate(self._seats) if seat.status != "folded"},
        )

    def _active(self) -> list[int]:
        return [i for i, seat in enumerate(self._seats) if seat.status == "active"]

    def _commit(self, seat: int, requested: int) -> None:
        player = self._seats[seat]
        amount = min(requested, player.stack)
        remaining = player.stack - amount
        self._seats[seat] = SeatState(
            player.starting_stack, remaining, player.street_commitment + amount,
            player.contribution + amount, "active" if remaining else "all_in",
        )

    def _call_target(self, seat: int) -> int:
        if len(self._active()) > 1:
            return self._wager
        # A lone active player only has to match chips committed by a live rival.
        return max(
            (other.street_commitment for index, other in enumerate(self._seats)
             if index != seat and other.status != "folded"),
            default=0,
        )

    def _can_raise(self, seat: int) -> bool:
        last = self._last_acted.get(seat)
        reopened = last is None or self._wager - last >= self._last_full_raise
        return len(self._active()) > 1 and reopened

    def legal_actions(self, seat: int) -> LegalActions:
        if self._actor is None or type(seat) is not int or seat != self._actor:
            return LegalActions()
        player = self._seats[seat]
        owed = max(0, self._call_target(seat) - player.street_commitment)
        maximum = player.street_commitment + player.stack
        if owed >= player.stack:
            return LegalActions(("fold", "all_in"), player.stack, all_in_target=maximum)
        choices: tuple[ActionType, ...] = ("fold", "call") if owed else ("check",)
        if not self._can_raise(seat):
            return LegalActions(choices, owed)
        minimum = self._wager + self._last_full_raise
        if maximum >= minimum:
            sized: ActionType = "raise" if self._wager else "bet"
            return LegalActions((*choices, sized, "all_in"), owed, minimum, maximum, maximum)
        if maximum > self._wager:
            return LegalActions((*choices, "all_in"), owed, all_in_target=maximum)
        return LegalActions(choices, owed)

    def apply(self, seat: int, action: Action, revision: int) -> PublicState:
        if type(revision) is not int or revision != self._revision:
            raise ValueError("stale hand revision")
        legal = self.legal_actions(seat)
        if not isinstance(action, Action) or action.type not in legal.actions:
            raise ValueError("action is unavailable for this seat")
        player = self._seats[seat]
        if action.type in ("bet", "raise"):
            target = action.amount
            if type(target) is not int or not legal.min_target <= target <= legal.max_target:
                raise ValueError("target is outside the legal interval")
        elif action.type == "all_in":
            target = legal.all_in_target
            if action.amount is not None and (
                type(action.amount) is not int or action.amount != target
            ):
                raise ValueError("all-in target must equal the remaining stack plus commitment")
        else:
            if action.amount is not None:
                raise ValueError("only bet, raise and all-in accept a target")
            target = player.street_commitment + (legal.call_price if action.type == "call" else 0)

        self._pending.remove(seat)
        if action.type == "fold":
            self._seats[seat] = SeatState(
                player.starting_stack, player.stack, player.street_commitment,
                player.contribution, "folded",
            )
        else:
            self._commit(seat, target - player.street_commitment)
            if target > self._wager:
                increment = target - self._wager
                if increment >= self._last_full_raise:
                    self._last_full_raise = increment
                self._wager = target
                self._pending.update(
                    index for index in self._active()
                    if self._seats[index].street_commitment < target
                )
        self._last_acted[seat] = self._wager
        self._revision += 1
        self._check_chips()
        self._actor = None
        self._record("action", seat=seat, action=action)
        self._advance(seat)
        return self.state

    def _advance(self, after: int) -> None:
        active = self._active()
        if sum(seat.status != "folded" for seat in self._seats) == 1:
            self._finish("fold")
            return
        if len(active) < 2:
            self._pending = {
                seat for seat in active
                if self._seats[seat].street_commitment < self._call_target(seat)
            }
            if not self._pending:
                self._record("runout")
                while self._street != "river":
                    self._start_street()
                self._finish("showdown")
                return
        if not self._pending:
            if self._street == "river":
                self._finish("showdown")
                return
            self._start_street()
            self._pending = set(active)
            after = self._button
        self._actor = next(seat for seat in clockwise(after, self._count) if seat in self._pending)
        self._record("turn")

    def _start_street(self) -> None:
        self._street = NEXT_STREET[self._street]
        self._deck.pop()  # Burn privately.
        count = BOARD_CARDS[self._street] - len(self._board)
        self._board += tuple(self._deck.pop() for _ in range(count))
        self._seats = [
            SeatState(seat.starting_stack, seat.stack, 0, seat.contribution, seat.status)
            for seat in self._seats
        ]
        self._last_acted.clear()
        self._wager = 0
        self._last_full_raise = self._big_blind
        self._check_chips()
        self._record("street_started")

    def _finish(self, end: End) -> None:
        self._end = end
        self._actor = None
        self._pending.clear()
        self._record("showdown" if end == "showdown" else "fold_end", revealed=self._revealed())
        self.settle()

    def settle(self) -> Settlement:
        if self._result is not None:
            return self._result
        if self._end is None:
            raise ValueError("betting is still in progress")

        board = list(self._board)
        scores = {
            i: EVALUATOR.score(list(self._holes[i]), board) if self._end == "showdown" else 0
            for i, seat in enumerate(self._seats) if seat.status != "folded"
        }
        layers = award_layers(self.pot_layers(), scores, clockwise(self._button, self._count))
        contributions = tuple(seat.contribution for seat in self._seats)
        final_stacks = [seat.stack for seat in self._seats]
        for layer in layers:
            for seat, amount in layer.awards:
                final_stacks[seat] += amount
        net = tuple(stack - seat.starting_stack for stack, seat in zip(final_stacks, self._seats, strict=True))
        if sum(net) != 0:
            raise RuntimeError("multiway settlement is not zero sum")

        self._seats = [
            SeatState(seat.starting_stack, stack, status=seat.status)
            for stack, seat in zip(final_stacks, self._seats, strict=True)
        ]
        self._wager = 0
        self._result = Settlement(layers, contributions, tuple(final_stacks), net)
        self._check_chips()
        self._record("settlement", result=self._result)
        return self._result

    def _check_chips(self) -> None:
        if sum(seat.stack + seat.contribution for seat in self._seats) != self._chip_total:
            raise RuntimeError("multiway chips were lost or created")
