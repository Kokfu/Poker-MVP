from typing import Literal
from coach.access import GUEST, AccessBoundary
from coach.pairing import router as pairing_router
from coach.recovery import router as recovery_router
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StrictInt, field_validator, model_validator
from starlette.concurrency import run_in_threadpool
from coach.multiway import MAX_PUBLIC_ACTIONS, PublicAction, advise_multiway, implicit_enabled, ranges_enabled
from drill_attempts import router as drill_attempts_router
from drills import router as drills_router
from my_leaks import ROUTER as leaks_router, study_lifespan
from poker_analyzer import RANKS, SUITS, analyze
from practice_table import router as practice_router
from multiway_practice import router as multiway_practice_router
from simulation.bots import BOT_TYPES
from simulation.engine import SimulationRunner
from simulation.history_service import (
    run_builtin_hand_history,
    run_builtin_match_history,
)
from simulation.match_service import (
    DEFAULT_BIG_BLIND,
    DEFAULT_EQUITY_ITERATIONS,
    DEFAULT_MATCH_SEED,
    DEFAULT_MAX_HANDS,
    DEFAULT_SMALL_BLIND,
    DEFAULT_STARTING_STACK,
    MAX_MATCH_HANDS,
    run_builtin_match,
)

# Every registered built-in bot is selectable through the API.
BotName = Literal[tuple(BOT_TYPES)]

app = FastAPI(title="Poker Analyzer MVP", openapi_url="/api/openapi.json", docs_url=None, redoc_url=None,
              lifespan=study_lifespan)
app.include_router(practice_router)
app.include_router(multiway_practice_router)
app.include_router(drills_router)
app.include_router(drill_attempts_router)
app.include_router(leaks_router)
app.include_router(recovery_router)
app.include_router(pairing_router)
app.add_middleware(AccessBoundary)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])

class AnalyzeRequest(BaseModel):
    hero_cards: list[str]
    board_cards: list[str] = Field(default_factory=list)
    opponents: int = 1
    pot: float = Field(ge=0)
    amount_to_call: float = Field(ge=0)
    hero_stack: float = Field(ge=0)
    position: Literal["UTG", "MP", "CO", "BTN", "SB", "BB"] | None = None
    action_history: str | None = Field(default=None, max_length=2000)
    iterations: Literal[10000, 50000, 100000] = 50000
    @field_validator("hero_cards", "board_cards")
    @classmethod
    def valid_cards(cls, cards):
        for card in cards:
            if not isinstance(card, str) or len(card) != 2 or card[0] not in RANKS or card[1] not in SUITS:
                raise ValueError("Cards must use notation such as As, Kh, Td, or 7c.")
        return cards
    @model_validator(mode="after")
    def valid_game(self):
        if len(self.hero_cards) != 2: raise ValueError("Hero cards must contain exactly 2 cards.")
        if len(self.board_cards) not in (0, 3, 4, 5): raise ValueError("Board cards must contain 0, 3, 4, or 5 cards.")
        if not 1 <= self.opponents <= 8: raise ValueError("Opponents must be between 1 and 8.")
        if len(set(self.hero_cards + self.board_cards)) != len(self.hero_cards + self.board_cards): raise ValueError("Duplicate cards are not allowed.")
        if self.amount_to_call >= self.hero_stack: raise ValueError("All-in call scenarios are outside the MVP scope.")
        return self

@app.get("/api/health")
def health(): return {"status":"OK"}
@app.post("/api/analyze")
def analyze_hand(request: AnalyzeRequest): return analyze(request.hero_cards, request.board_cards, request.pot, request.amount_to_call, request.iterations, request.opponents)

class SimulationRequest(BaseModel):
    bot_a: BotName
    bot_b: BotName
    hands: int = Field(default=100, ge=1, le=10000)
    seed: int | None = None
    starting_stack_bb: int = Field(default=100, ge=10, le=500)
    equity_iterations: Literal[500, 1000, 2000] = 1000

@app.post("/api/simulations/run")
def run_simulation(request: SimulationRequest):
    a=BOT_TYPES[request.bot_a](seed=request.seed, equity_iterations=request.equity_iterations)
    b=BOT_TYPES[request.bot_b](seed=None if request.seed is None else request.seed+1, equity_iterations=request.equity_iterations)
    return SimulationRunner(a,b,request.hands,request.starting_stack_bb,request.seed,request.equity_iterations).run()


class MatchSimulationRequest(BaseModel):
    bot_a: BotName = "random"
    bot_b: BotName = "random"
    starting_stack: StrictInt = Field(default=DEFAULT_STARTING_STACK, gt=0)
    small_blind: StrictInt = Field(default=DEFAULT_SMALL_BLIND, gt=0)
    big_blind: StrictInt = Field(default=DEFAULT_BIG_BLIND, gt=0)
    max_hands: StrictInt = Field(
        default=DEFAULT_MAX_HANDS,
        ge=1,
        le=MAX_MATCH_HANDS,
    )
    seed: StrictInt = DEFAULT_MATCH_SEED
    equity_iterations: StrictInt = DEFAULT_EQUITY_ITERATIONS

    @field_validator("bot_a", "bot_b", mode="before")
    @classmethod
    def normalize_bot_names(cls, value):
        return value.lower() if isinstance(value, str) else value

    @field_validator("equity_iterations")
    @classmethod
    def supported_equity_iterations(cls, value):
        if value not in (500, 1000, 2000):
            raise ValueError("Equity iterations must be 500, 1000, or 2000.")
        return value

    @model_validator(mode="after")
    def valid_blind_relationship(self):
        if self.small_blind > self.big_blind:
            raise ValueError("Small blind cannot exceed big blind.")
        return self


class MatchHandSummaryResponse(BaseModel):
    hand_number: int
    button_player: Literal["a", "b"]
    small_blind_player: Literal["a", "b"]
    big_blind_player: Literal["a", "b"]
    starting_stack_a: int
    starting_stack_b: int
    ending_stack_a: int
    ending_stack_b: int
    winner: Literal["Bot A", "Bot B", "tied"]
    net_chips_a: int
    net_chips_b: int
    showdown: bool
    fold_ended: bool
    board: list[str]
    illegal_actions: int
    fallback_diagnostics: list[dict]
    settlement_complete: bool


class MatchSimulationResponse(BaseModel):
    match_id: str
    seed: int
    bot_a: str
    bot_b: str
    starting_stack: int
    small_blind: int
    big_blind: int
    max_hands: int
    hands_played: int
    final_stack_a: int
    final_stack_b: int
    winner: Literal["Bot A", "Bot B", "tied"]
    termination_reason: Literal["elimination", "hand_limit"]
    bot_a_net_chips: int
    bot_b_net_chips: int
    showdowns: int
    fold_ended_hands: int
    illegal_actions: int
    fallback_diagnostics: int
    hand_summaries: list[MatchHandSummaryResponse]


@app.post("/api/matches/simulate", response_model=MatchSimulationResponse)
def simulate_match(request: MatchSimulationRequest):
    return run_builtin_match(**request.model_dump())


class HandHistoryRequest(BaseModel):
    bot_a: BotName = "random"
    bot_b: BotName = "random"
    starting_stack_a: StrictInt = Field(default=DEFAULT_STARTING_STACK, gt=0)
    starting_stack_b: StrictInt = Field(default=DEFAULT_STARTING_STACK, gt=0)
    small_blind: StrictInt = Field(default=DEFAULT_SMALL_BLIND, gt=0)
    big_blind: StrictInt = Field(default=DEFAULT_BIG_BLIND, gt=0)
    button_player: Literal["a", "b"] = "a"
    seed: StrictInt = DEFAULT_MATCH_SEED
    equity_iterations: StrictInt = DEFAULT_EQUITY_ITERATIONS

    @field_validator("bot_a", "bot_b", mode="before")
    @classmethod
    def normalize_bot_names(cls, value):
        return value.lower() if isinstance(value, str) else value

    @field_validator("equity_iterations")
    @classmethod
    def supported_equity_iterations(cls, value):
        if value not in (500, 1000, 2000):
            raise ValueError("Equity iterations must be 500, 1000, or 2000.")
        return value

    @model_validator(mode="after")
    def valid_blind_relationship(self):
        if self.small_blind > self.big_blind:
            raise ValueError("Small blind cannot exceed big blind.")
        return self


@app.post("/api/histories/hand")
def simulate_hand_history(request: HandHistoryRequest):
    return run_builtin_hand_history(**request.model_dump())


@app.post("/api/histories/match")
def simulate_match_history(request: MatchSimulationRequest):
    return run_builtin_match_history(**request.model_dump())


# ---------------------------------------------------------------- Coach (5F)
# Manual-entry study tool: advice for a typed-in heads-up spot and opponent
# profiles built from logged hands.  No site integration or automation.

def _normalize_card(card):
    if isinstance(card, str) and len(card) == 2:
        return card[0].upper() + card[1].lower()
    return card


class CoachAction(BaseModel):
    actor: Literal["hero", "villain"]
    action: Literal["fold", "check", "call", "bet", "raise", "all_in"]
    amount: StrictInt | None = Field(default=None, gt=0)


class CoachSpot(BaseModel):
    hero_cards: list[str]
    board: list[str] = Field(default_factory=list)
    hero_position: Literal["button", "big_blind"] = "button"
    small_blind: StrictInt = Field(default=50, gt=0)
    big_blind: StrictInt = Field(default=100, gt=0)
    hero_stack: StrictInt = Field(default=10_000, gt=0, le=10_000_000)
    villain_stack: StrictInt = Field(default=10_000, gt=0, le=10_000_000)
    actions: list[CoachAction] = Field(default_factory=list, max_length=80)
    villain_cards: list[str] | None = None

    @field_validator("hero_cards", "board", "villain_cards", mode="before")
    @classmethod
    def normalize_cards(cls, cards):
        return [_normalize_card(card) for card in cards] if isinstance(cards, list) else cards

    def to_spot(self):
        from coach.service import Spot, SpotAction
        return Spot(
            hero_cards=self.hero_cards, board=self.board, hero_position=self.hero_position,
            small_blind=self.small_blind, big_blind=self.big_blind, hero_stack=self.hero_stack,
            villain_stack=self.villain_stack, villain_cards=self.villain_cards,
            actions=[SpotAction(a.actor, a.action, a.amount) for a in self.actions],
        )


class CoachAdviseRequest(CoachSpot):
    opponent: str | None = Field(default=None, max_length=60)
    exploit: bool = True


class CoachLogRequest(CoachSpot):
    save_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    opponent: str = Field(min_length=1, max_length=60)


def _coach_call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def coach_advise(request: CoachAdviseRequest, *, cancelled=None):
    from coach import refresh
    from coach.service import advise
    options = {"cancelled": cancelled} if cancelled is not None else {}
    with refresh.foreground():  # a rebuild after a logged hand gives way to this request
        return _coach_call(advise, request.to_spot(), opponent=request.opponent or None, exploit=request.exploit,
                           **options)


@app.post("/api/coach/advise", name="coach_advise")
async def coach_advise_endpoint(request: CoachAdviseRequest, http: Request):
    if request.opponent and http.scope["coach_level"] == GUEST:
        raise HTTPException(403, "This device is not paired with Coach. Pair it to use saved reads.")
    if http.headers.get("X-Coach-Speculative") == "1":
        from coach.speculation import speculate

        return await speculate(http, lambda cancelled: coach_advise(request, cancelled=cancelled))
    from coach import presolve

    presolver = presolve.active()
    if presolver is None:
        return await run_in_threadpool(coach_advise, request)
    body = request.model_dump()
    running = presolver.confirmed(body)
    if running is not None:  # this exact request is being presolved: let it finish and hit
        await run_in_threadpool(running.wait, presolve.WAIT_SECONDS)
    response = await run_in_threadpool(coach_advise, request)
    presolver.after(body, response)
    return response


@app.get("/api/coach/presolve")
def coach_presolve_status():
    from coach import presolve

    presolver = presolve.active()
    return presolver.status() if presolver is not None else {"workers": 0, "ready": False}


@app.post("/api/coach/advise/quick")
def coach_advise_quick(request: CoachSpot):
    from coach.service import quick_advice
    return _coach_call(quick_advice, request.to_spot())


@app.post("/api/coach/hands")
def coach_log_hand(request: CoachLogRequest, background: BackgroundTasks, http: Request):
    from coach import refresh
    from coach.service import log_hand
    spot = request.to_spot()
    result = _coach_call(log_hand, spot, request.opponent, save_id=request.save_id,
                         target=http.headers.get("x-coach-target"))
    # On by default (POKER_COACH_REFRESH_AFTER_LOG=0 turns it off); queued after the response is sent.
    background.add_task(refresh.after_log, spot, request.opponent)
    return result


@app.get("/api/coach/opponents")
def coach_opponents():
    from coach.store import HandStore
    return [{"name": name, "hands": count} for name, count in HandStore().opponents()]


@app.get("/api/coach/opponent")
@app.get("/api/coach/opponents/{name}")
def coach_opponent(name: str):
    from coach.service import display_profile_for
    from coach.store import HandStore
    return {"name": name, "profile": _coach_call(display_profile_for, HandStore(), name)}


@app.get("/api/coach/review")
def coach_review(opponent: str | None = None):
    from coach.review import review
    from coach.store import HandStore
    return _coach_call(review, HandStore(), opponent)


@app.get("/api/coach/opponent/hands")
@app.get("/api/coach/opponents/{name}/hands")
def coach_opponent_hands(name: str):
    from coach.service import hand_result, spot_from_dict
    from coach.store import HandStore
    hands = _coach_call(HandStore().hands_with_meta, name)
    return [{**hand, "result": hand_result(spot_from_dict(hand["spot"]))} for hand in hands]


@app.delete("/api/coach/hands/{hand_id}")
def coach_delete_hand(hand_id: int):
    from coach.store import HandStore
    if not _coach_call(HandStore().delete_hand, hand_id):
        raise HTTPException(status_code=404, detail="hand not found")
    return {"deleted": True}


@app.delete("/api/coach/opponent")
@app.delete("/api/coach/opponents/{name}")
def coach_delete_opponent(name: str):
    from coach.store import HandStore
    return {"deleted": _coach_call(HandStore().delete_opponent, name)}


@app.get("/api/coach/storage")
def coach_storage():
    from coach.store import HandStore
    from solver.cfr import solver_kernel_status

    return {**HandStore().summary(), **solver_kernel_status()}


@app.delete("/api/coach/hands")
def coach_delete_all(confirm: Literal["delete-all"]):
    from coach import presolve
    from coach.store import HandStore
    deleted = _coach_call(HandStore().delete_all)
    presolve.clear()
    return {"deleted": deleted}


class CoachMultiwayAction(BaseModel):
    seat: StrictInt = Field(ge=1, le=8)
    street: Literal["preflop", "flop", "turn", "river"]
    action: Literal["check", "call", "limp", "bet", "raise", "3-bet", "all_in"]
    pot_fraction: float | None = Field(default=None, ge=0, le=100)


class CoachMultiwayRequest(BaseModel):
    hero_cards: list[str]
    board: list[str] = Field(default_factory=list)
    opponents: StrictInt = Field(ge=1, le=8)
    pot: float = Field(ge=0, le=100_000_000)
    to_call: float = Field(default=0, ge=0, le=100_000_000)
    actions: list[CoachMultiwayAction] = Field(default_factory=list, max_length=MAX_PUBLIC_ACTIONS)

    @field_validator("hero_cards", "board", mode="before")
    @classmethod
    def normalize_cards(cls, cards):
        return [_normalize_card(card) for card in cards] if isinstance(cards, list) else cards


@app.post("/api/coach/multiway")
def coach_multiway(request: CoachMultiwayRequest):
    if request.actions and not ranges_enabled(request.opponents):
        raise HTTPException(422, "Multiway opponent actions are disabled.")
    actions = tuple(PublicAction(**action.model_dump()) for action in request.actions)
    return _coach_call(advise_multiway, request.hero_cards, request.board, request.opponents, request.pot,
                       request.to_call, actions=actions)


@app.get("/api/coach/multiway/settings")
def multiway_settings(opponents: int | None = Query(default=None, ge=1, le=8)):
    """Without `opponents`, the settings for counts where version D is on by default."""
    return {"opponent_actions": ranges_enabled(opponents), "implicit_range": implicit_enabled(opponents)}
