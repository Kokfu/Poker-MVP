"""Rebuild an opponent's locked preflop policy after a hand is logged.

A logged hand changes the opponent's profile, so the next hand's first
request would rebuild the locked preflop policy for its seat. The server
starts that work in the background once the log response has been sent,
at the logged hand's stacks and blinds, as the startup warmup does for
the two most-used opponents. Heads-up seats alternate every hand, so only
the next hand's seat (the opposite of the logged hand's) is rebuilt.
The result is the same exact policy under the same cache key.
On by default since night 12 (it passed night 10's amendment-3 rule);
``POKER_COACH_REFRESH_AFTER_LOG=0`` turns it off.

Take-over (night 11): a request that arrives while the rebuild runs never
computes alongside it. If the rebuild is building the profile, the request
waits for that build (``service.profile_for``); if it is solving the locked
preflop policy, the request waits for that solve (the shared exact-cache
future). A rebuild that has not started its preflop solve when a request
is in progress gives way instead (``foreground``): the request does that
work itself, once, and the rebuild stops.

Stop inside the preflop solve (night 12, C2): a rebuild that is already
inside its locked preflop solve checks between CFR iterations and stops
while a Coach request is in progress, unless a request already waits on
that solve's exact-cache future (then it runs to the end, and the waiting
request gets the full answer). A stopped solve stores nothing (memory,
exact cache or disk); the request computes what it needs itself.
"""

from concurrent.futures import ThreadPoolExecutor
from logging import getLogger
from os import getenv
from threading import Lock

_LOG = getLogger(__name__)
_LOCK = Lock()
_EXECUTOR: ThreadPoolExecutor | None = None
_PENDING: dict[str, object] = {}  # opponent -> newest queued spot settings
_FOREGROUND = 0  # Coach advice requests in progress (confirmed or speculative)


class foreground:
    """Mark a Coach advice request in progress, so a rebuild gives way to it."""

    def __enter__(self):
        global _FOREGROUND
        with _LOCK:
            _FOREGROUND += 1
        return self

    def __exit__(self, *exc):
        global _FOREGROUND
        with _LOCK:
            _FOREGROUND -= 1
        return False


def _busy() -> bool:
    return _FOREGROUND > 0


def enabled() -> bool:
    return getenv("POKER_COACH_REFRESH_AFTER_LOG", "1") == "1"


def after_log(spot, opponent: str) -> bool:
    """Queue a rebuild for ``opponent``; returns whether one was queued."""
    global _EXECUTOR
    if not enabled() or getenv("POKER_COACH_SOLVE_CACHE") == "0":
        return False
    with _LOCK:
        queued = opponent in _PENDING
        _PENDING[opponent] = spot  # a newer hand replaces a rebuild that has not started
        if queued:
            return True
        if _EXECUTOR is None:
            _EXECUTOR = ThreadPoolExecutor(1, thread_name_prefix="coach-refresh")
        try:
            _EXECUTOR.submit(_refresh, opponent)
        except RuntimeError:
            del _PENDING[opponent]
            return False
    return True


def _refresh(opponent: str) -> None:
    from solver.cfr import SolveStopped

    from .service import Spot, SpotAction, advise
    from .speculation import StaleSpeculation

    with _LOCK:
        logged = _PENDING.pop(opponent, None)
    if logged is None:
        return
    settings = {"small_blind": logged.small_blind, "big_blind": logged.big_blind,
                "hero_stack": logged.hero_stack, "villain_stack": logged.villain_stack}
    if logged.hero_position == "big_blind":
        spot = Spot(["As", "Kd"], hero_position="button", **settings)
    else:
        opening = min(int(2.5 * logged.big_blind), logged.villain_stack)
        spot = Spot(["As", "Kd"], hero_position="big_blind", actions=[SpotAction("villain", "raise", opening)],
                    **settings)
    try:
        # A request in progress takes over: the rebuild stops before its own
        # preflop solve, or inside it between iterations unless a request
        # waits on that solve (bot.SolverBot._preflop_stop_check).
        advise(spot, opponent=opponent, cancelled=_busy, preflop_stop=_busy)
    except (StaleSpeculation, SolveStopped):
        pass
    except ValueError:
        pass  # stacks too short for this opening; the request path handles it
    except Exception:
        _LOG.exception("Coach profile refresh failed")


def wait() -> None:
    """Wait for queued rebuilds (tests and timing tools)."""
    with _LOCK:
        executor = _EXECUTOR
    if executor is not None:
        executor.submit(lambda: None).result()
