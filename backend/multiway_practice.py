"""Timed local practice for one human seat and two to five baseline bots."""

from collections import deque
from contextlib import closing
from dataclasses import asdict
from logging import getLogger
from math import ceil
from os import environ
from pathlib import Path
from random import Random
import re
from secrets import randbits, token_urlsafe
import sqlite3
from threading import Lock, Timer
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from coach.store import DEFAULT_PATH, default_path
from multiway_engine import MultiwayHand, next_button
from multiway_engine.bots import choose, passive
from multiway_engine.history import HandHistory
from simulation.actions import Action, ActionType

_HUMAN = 0
_STACK = 5_000
_SMALL, _BIG = 25, 50
_IDLE_SECONDS = 3_600
_TABLE_LIMIT = 16
_CREATE_CLIENT_LIMIT = 256
_RATE_WINDOW = 60
_KEY = re.compile(r"[A-Za-z0-9_-]{43}")
_LOG = getLogger(__name__)
_TABLES: dict[str, "Practice"] = {}
_CREATES: dict[str, deque[float]] = {}
_REGISTRY = Lock()
_CREATING = 0

Bot = Literal["legal-random", "tight", "equity"]
Capability = Annotated[str | None, Header()]


def _no_cache(response: Response):
    response.headers["Cache-Control"] = "no-store"


class PracticeRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def bounded(request):
            key = request.headers.get("authorization", "").removeprefix("Bearer ")
            with _REGISTRY:
                table = _TABLES.get(key)
                # A table that stores hands answers only to the host or device that opened it.
                if table and table.client not in (None, request.scope["coach_client"]):
                    raise HTTPException(404, "Table unavailable.")
            if request.method == "POST":
                length = request.headers.get("content-length")
                if request.headers.get("transfer-encoding") is not None:
                    raise HTTPException(411, "Send practice requests with Content-Length.")
                if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 10):
                    raise HTTPException(400, "Invalid practice request length.")
                if length is not None and int(length) > 2_048:
                    raise HTTPException(413, "Practice request is too large.")
            return await handle(request)

        return bounded


router = APIRouter(
    prefix="/api/practice/multiway", dependencies=[Depends(_no_cache)], route_class=PracticeRoute,
)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seats: StrictInt = Field(default=6, ge=3, le=6)
    bots: list[Bot] | None = Field(default=None, min_length=2, max_length=5)
    turn_seconds: StrictInt = Field(default=20, ge=1, le=120)

    @model_validator(mode="after")
    def check_roster(self):
        if self.bots is not None and len(self.bots) != self.seats - 1:
            raise ValueError("Choose one bot for each seat besides your own.")
        return self


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: StrictInt = Field(ge=1, le=2_147_483_647)


class Submission(Revision):
    action: ActionType
    amount: StrictInt | None = Field(default=None, ge=1, le=_STACK)


def _rate_limit(times: deque[float], maximum: int, now: float):
    while times and now - times[0] >= _RATE_WINDOW:
        times.popleft()
    if len(times) >= maximum:
        wait = max(1, ceil(_RATE_WINDOW - (now - times[0])))
        raise HTTPException(429, "Too many practice requests.", headers={"Retry-After": str(wait)})
    times.append(now)


def _history_path() -> Path:
    coach_path = default_path()
    practice_path = Path(environ.get(
        "MULTIWAY_HISTORY_DB_PATH",
        coach_path.with_name(f"{coach_path.stem}.multiway.sqlite"),
    )).resolve()
    if practice_path in (coach_path.resolve(), DEFAULT_PATH.resolve()):
        raise ValueError("Multiway history requires a separate database.")
    return practice_path


def _save(path: Path, source: str, number: int, document: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS multiway_hand_history (
                table_id TEXT NOT NULL,
                hand_number INTEGER NOT NULL,
                history TEXT NOT NULL,
                PRIMARY KEY (table_id, hand_number)
            )"""
        )
        connection.execute(
            """INSERT INTO multiway_hand_history (table_id, hand_number, history)
               VALUES (?, ?, ?) ON CONFLICT (table_id, hand_number) DO NOTHING""",
            (source, number, document),
        )


class Practice:
    def __init__(self, settings: Settings, client: str | None = "host"):
        self.client = client  # "host", a paired device ID, or None for a guest
        self.lock = Lock()
        self.rate_lock = Lock()
        self.rates = {"read": deque(), "write": deque()}
        self.closed = False
        self.last_used = monotonic()
        self.history_path = _history_path()
        self.source = token_urlsafe(24)
        self.turn_seconds = settings.turn_seconds
        self.bots = tuple(settings.bots or (["tight", "equity", "legal-random"] * 2)[:settings.seats - 1])
        self.deck_rng = Random(randbits(128))
        self.bot_rng = tuple(Random(randbits(128)) for _ in self.bots)
        self.revision = 1
        self.hand_number = 1
        self.saved_hand = 0
        self.timed_out = False
        self.deadline: float | None = None
        self.timer: Timer | None = None
        self._new_hand(button=0)

    def _new_hand(self, button: int):
        self.hand = MultiwayHand(
            [_STACK] * (len(self.bots) + 1), _SMALL, _BIG, button, deck_seed=self.deck_rng.getrandbits(64),
        )
        self._advance_bots()
        self._arm_timer()

    def _advance_bots(self):
        state = self.hand.state
        while state.actor is not None and state.actor != _HUMAN:
            seat = state.actor
            obs = self.hand.observe(seat)
            action = choose(self.bots[seat - 1], obs, self.bot_rng[seat - 1])
            state = self.hand.apply(seat, action, state.revision)

    def _schedule(self, delay: float):
        self.timer = Timer(delay, self._on_timeout, args=(self.revision,))
        self.timer.daemon = True
        self.timer.start()

    def _arm_timer(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        self.deadline = None
        if self.hand.state.actor == _HUMAN:
            self.deadline = monotonic() + self.turn_seconds
            self._schedule(self.turn_seconds)

    def _on_timeout(self, revision: int):
        with self.lock:
            if self.closed or self.revision != revision or self.deadline is None:
                return
            remaining = self.deadline - monotonic()
            if remaining > 0:
                self._schedule(remaining)
                return
            self.expire()
            try:
                self.persist()
            except HTTPException:
                _LOG.exception("Multiway practice history could not be stored after a timeout")

    def expire(self):
        if self.deadline is not None and monotonic() >= self.deadline:
            obs = self.hand.observe(_HUMAN)
            self.play(passive(obs, continue_hand=False), timed_out=True)

    def persist(self):
        if self.client is None or self.hand.result is None or self.saved_hand == self.hand_number:
            return  # guest hands last only for the table
        try:
            _save(self.history_path, self.source, self.hand_number, HandHistory.from_hand(self.hand).to_json())
        except (OSError, sqlite3.Error) as error:
            raise HTTPException(503, "Practice history could not be saved. Try again shortly.") from error
        self.saved_hand = self.hand_number

    def play(self, action: Action, *, timed_out: bool = False):
        state = self.hand.state
        try:
            self.hand.apply(_HUMAN, action, state.revision)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        self.revision += 1
        self.timed_out = timed_out
        self._advance_bots()
        self._arm_timer()

    def next_hand(self):
        if self.hand.result is None:
            raise HTTPException(409, "Finish this hand first.")
        self.persist()
        self.revision += 1
        self.hand_number += 1
        self.timed_out = False
        self._new_hand(next_button(self.hand.state.button, len(self.bots) + 1))

    def close(self):
        self.closed = True
        self.deadline = None
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def snapshot(self):
        obs = self.hand.observe(_HUMAN)
        remaining = None if self.deadline is None else max(0, ceil(1_000 * (self.deadline - monotonic())))
        return {
            "hand": self.hand_number, "revision": self.revision, "state": asdict(obs.state),
            "pot": obs.state.pot, "your_cards": obs.cards, "revealed": obs.revealed,
            "legal": asdict(obs.legal), "layers": [asdict(layer) for layer in obs.layers],
            "result": asdict(self.hand.result) if self.hand.result is not None else None,
            "bots": self.bots, "remaining_ms": remaining, "turn_seconds": self.turn_seconds,
            "last_action_timed_out": self.timed_out,
        }


def _lookup(authorization: str | None, operation: str) -> Practice:
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Table key required.")
    key = authorization[7:]
    if _KEY.fullmatch(key) is None:
        raise HTTPException(404, "Table unavailable.")
    with _REGISTRY:
        table = _TABLES.get(key)
        now = monotonic()
        if table is None or table.closed or now - table.last_used >= _IDLE_SECONDS:
            raise HTTPException(404, "Table unavailable.")
        with table.rate_lock:
            _rate_limit(table.rates[operation], 60 if operation == "read" else 30, now)
        table.last_used = now
    return table


def _refresh(table: Practice, revision: int | None = None):
    if table.closed:
        raise HTTPException(404, "Table unavailable.")
    table.expire()
    table.persist()
    if revision is not None and revision != table.revision:
        raise HTTPException(409, "Table changed. Refresh your turn.")


@router.post("/table", status_code=201)
def open_table(request: Request, settings: Settings | None = None):
    global _CREATING
    now = monotonic()
    host = request.client.host if request.client else ""
    expired = []
    with _REGISTRY:
        for address, times in tuple(_CREATES.items()):
            if now - times[-1] >= _RATE_WINDOW:
                del _CREATES[address]
        if host not in _CREATES and len(_CREATES) >= _CREATE_CLIENT_LIMIT:
            raise HTTPException(429, "Too many practice clients.")
        _rate_limit(_CREATES.setdefault(host, deque()), 8, now)
        for key, table in tuple(_TABLES.items()):
            if now - table.last_used >= _IDLE_SECONDS:
                expired.append(_TABLES.pop(key))
        if len(_TABLES) + _CREATING >= _TABLE_LIMIT:
            raise HTTPException(503, "Practice tables are full.")
        _CREATING += 1

    table = None
    key = token_urlsafe(32)
    try:
        for stale in expired:
            with stale.lock:
                stale.close()
        table = Practice(settings or Settings(), request.scope["coach_client"])
        with table.lock:
            table.persist()
            snapshot = table.snapshot()
    except Exception:
        if table is not None:
            with table.lock:
                table.close()
        raise
    finally:
        with _REGISTRY:
            _CREATING -= 1
            if table is not None and not table.closed:
                _TABLES[key] = table
    return {"key": key, "table": snapshot}


@router.get("/table")
def get_table(authorization: Capability = None):
    table = _lookup(authorization, "read")
    with table.lock:
        _refresh(table)
        return table.snapshot()


@router.post("/table/action")
def submit_action(request: Submission, authorization: Capability = None):
    table = _lookup(authorization, "write")
    with table.lock:
        _refresh(table, request.revision)
        table.play(Action(request.action, request.amount))
        table.persist()
        return table.snapshot()


@router.post("/table/next")
def start_next(request: Revision, authorization: Capability = None):
    table = _lookup(authorization, "write")
    with table.lock:
        _refresh(table, request.revision)
        table.next_hand()
        table.persist()
        return table.snapshot()


def close_device_tables(client: str):
    """Close the tables a removed device had open. Hands it finished stay stored."""
    with _REGISTRY:
        tables = [(key, table) for key, table in _TABLES.items() if table.client == client]
    for key, table in tables:
        with table.lock:
            table.close()
            with _REGISTRY:
                _TABLES.pop(key, None)


@router.delete("/table", status_code=204)
def close_table(authorization: Capability = None):
    table = _lookup(authorization, "write")
    with table.lock:
        _refresh(table)
        table.close()
        with _REGISTRY:
            _TABLES.pop(authorization[7:], None)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
