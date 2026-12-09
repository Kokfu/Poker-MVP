"""Presolve the hero's next decision for the opponent's likely replies (opt-in).

After a confirmed hero action leaves the opponent to act, the server
replays the hand with each reply the Coach offers as one click for the
opponent: the bet or raise size chips (1/3, 1/2, 3/4 pot, pot and all-in),
all-in, and a check where it keeps the hand on the same street. Separate
worker processes at below-normal priority solve the hero's next decision
for each reply. The server keeps the exact street solves they return in a
small memory store and in the normal disk cache, under the keys a
confirmed request computes, so a hit is the same answer a cold solve
gives. The next confirmed request discards queued presolves; one that
matches a presolve already running waits for it.

``POKER_COACH_PRESOLVE_WORKERS`` sets the number of worker processes:
0 (the default) turns presolving off. At most 2, and 1 when less than
4 GB of physical memory is free.
"""

from collections import OrderedDict, deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import math
import multiprocessing
import os
from os import getenv
from threading import Event, Lock
from typing import Any

MAX_WORKERS = 2
LOW_MEMORY_BYTES = 4 * 1024 ** 3
FRACTIONS = (1 / 3, 0.5, 0.75, 1.0)
CHIP_ORDER = (1, 0, 2, 3, 4)  # 1/2 pot first, then 1/3, 3/4, pot and all-in
_STORE_SIZE = 16
WAIT_SECONDS = 30  # longest a confirmed request waits for its own running presolve


def free_memory_bytes() -> int | None:
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total_physical", ctypes.c_ulonglong), ("available_physical", ctypes.c_ulonglong),
                            ("total_page", ctypes.c_ulonglong), ("available_page", ctypes.c_ulonglong),
                            ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
                            ("available_extended", ctypes.c_ulonglong)]

            status = Status()
            status.length = ctypes.sizeof(Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.available_physical)
            return None
        with open("/proc/meminfo", encoding="ascii") as info:
            for line in info:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, AttributeError):
        return None
    return None


def configured_workers() -> int:
    try:
        requested = int(getenv("POKER_COACH_PRESOLVE_WORKERS", "0"))
    except ValueError:
        return 0
    workers = max(0, min(requested, MAX_WORKERS))
    if workers > 1:
        free = free_memory_bytes()
        if free is not None and free < LOW_MEMORY_BYTES:
            workers = 1
    return workers


def _js_round(value: float) -> int:
    return math.floor(value + 0.5)  # Math.round in the browser


def chip_amounts(state: dict[str, Any]) -> list[int]:
    """The opponent's one-click size chips, as ``quickSizes`` in Coach.tsx computes them."""
    pot, to_call = state["pot"], state["to_call"]
    actor_stack, opponent_stack = state["villain_stack"], state["hero_stack"]
    floor = state["minimum_target"] or 0
    maximum = max(floor, min(state["maximum_target"], state["maximum_target"] - actor_stack + to_call + opponent_stack))
    highest = state["maximum_target"] - actor_stack + to_call
    sized = [min(maximum, max(floor, _js_round(highest + fraction * (pot + 2 * to_call) if to_call > 0 else fraction * pot)))
             for fraction in FRACTIONS]
    return [*sized, maximum]


def reply_requests(request: dict[str, Any], state: dict[str, Any]) -> list[dict[str, Any]]:
    """Requests for the opponent replies that keep the hand on this street, in presolve order."""
    from .service import _replay, spot_from_dict

    legal = state["legal_actions"]
    replies = []
    sized = next((action for action in legal if action in ("bet", "raise")), None)
    if sized is not None and state["minimum_target"] is not None:
        chips = chip_amounts(state)
        replies += [(sized, chips[index]) for index in CHIP_ORDER]
    replies += [(action, None) for action in ("all_in", "check") if action in legal]
    requests, seen = [], set()
    for action, amount in replies:
        if (action, amount) in seen:
            continue
        seen.add((action, amount))
        candidate = {**request, "actions": [*request["actions"], {"actor": "villain", "action": action, "amount": amount}]}
        try:
            status, payload, _ = _replay(spot_from_dict(candidate))
        except ValueError:
            continue
        if status == "hero_to_act" and payload["state"]["street"] == state["street"]:
            requests.append(candidate)
    return requests


def request_key(request: dict[str, Any]) -> str:
    return json.dumps(request, sort_keys=True, separators=(",", ":"))


# ---------------------------------------------------------------- worker side
def _init_worker() -> None:
    try:
        if os.name == "nt":
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00004000)  # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass
    from . import solve_disk

    solve_disk.read_only()  # the server writes presolved results after its own revision check
    from solver.preflop import load_charts, load_class_equity

    load_charts()
    load_class_equity()
    from . import service  # noqa: F401


def _presolve(request: dict[str, Any]) -> list[tuple]:
    from .advisor import captured_solves
    from .service import advise, spot_from_dict
    from .solve_disk import _pack

    with captured_solves() as solves:
        try:
            advise(spot_from_dict(request), opponent=request.get("opponent") or None,
                   exploit=request.get("exploit", True))
        except ValueError:
            return []
    return [(key, _pack(solve), solve.locked_nodes, solve.candidate_locks, solve.seconds) for key, solve in solves]


def _ready() -> bool:
    return True


# ---------------------------------------------------------------- server side
@dataclass
class _Job:
    key: str
    request: dict[str, Any]
    disk_path: Any
    revision: int | None
    done: Event = field(default_factory=Event)


class Presolver:
    def __init__(self, workers: int):
        self.workers = workers
        self._pool = ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"),
                                         initializer=_init_worker)
        self._storer = ThreadPoolExecutor(1, thread_name_prefix="coach-presolve-store")
        self._lock = Lock()
        self._queue: deque[_Job] = deque()
        self._running: dict[str, _Job] = {}
        self._store: OrderedDict[tuple, tuple] = OrderedDict()
        self.counts = {"scheduled": 0, "discarded": 0, "completed": 0, "saved": 0, "hits": 0, "failed": 0}
        self._closed = False
        self._generation = 0
        self._warming = [self._pool.submit(_ready) for _ in range(workers)]

    # -- requests
    def confirmed(self, request: dict[str, Any]) -> Event | None:
        """A confirmed request arrived: drop queued presolves; return a matching running one."""
        key = request_key(request)
        with self._lock:
            self._generation += 1
            self.counts["discarded"] += len(self._queue)
            self._queue.clear()
            job = self._running.get(key)
        return job.done if job is not None else None

    def after(self, request: dict[str, Any], response: dict[str, Any]) -> None:
        """After a confirmed response that leaves the opponent to act, queue its replies."""
        if response.get("status") != "villain_to_act":
            return
        disk_path = revision = None
        if getenv("POKER_COACH_SOLVE_CACHE") == "0":
            return
        if getenv("POKER_COACH_SOLVE_DISK_CACHE") != "0":
            from .store import default_path, solve_cache_path, solve_cache_revision

            database = default_path()
            if database.name:
                disk_path = solve_cache_path(database)
                revision = solve_cache_revision(disk_path)
        with self._lock:
            generation = self._generation
        try:
            self._storer.submit(self._schedule_replies, request, response["state"], disk_path, revision, generation)
        except RuntimeError:
            pass  # shutting down

    def _schedule_replies(self, request, state, disk_path, revision, generation) -> None:
        try:
            requests = reply_requests(request, state)
        except Exception:
            return
        self.schedule(requests, disk_path, revision, generation)

    def schedule(self, requests: list[dict[str, Any]], disk_path, revision, generation: int | None = None) -> None:
        with self._lock:
            if self._closed or (generation is not None and generation != self._generation):
                return  # a newer confirmed request arrived first
            for request in requests:
                key = request_key(request)
                if key in self._running or any(job.key == key for job in self._queue):
                    continue
                self._queue.append(_Job(key, request, disk_path, revision))
                self.counts["scheduled"] += 1
            self._dispatch()

    def _dispatch(self) -> None:  # holds self._lock
        while self._queue and len(self._running) < self.workers and not self._closed:
            job = self._queue.popleft()
            try:
                future = self._pool.submit(_presolve, job.request)
            except RuntimeError:
                self.counts["failed"] += 1
                continue
            self._running[job.key] = job
            future.add_done_callback(lambda future, job=job: self._storer.submit(self._finish, job, future))

    def _finish(self, job: _Job, future) -> None:
        try:
            results = future.result()
        except Exception:
            results = None
        try:
            if results is None:
                with self._lock:
                    self.counts["failed"] += 1
            else:
                self._save(job, results)
        finally:
            with self._lock:
                self._running.pop(job.key, None)
                self._dispatch()
            job.done.set()

    def _save(self, job: _Job, results: list[tuple]) -> None:
        from .solve_disk import store_payload
        from .store import solve_cache_revision

        with self._lock:
            self.counts["completed"] += 1
        for key, payload, locked, candidates, seconds in results:
            if job.disk_path is not None and solve_cache_revision(job.disk_path) != job.revision:
                return  # Delete all ran after this presolve was scheduled
            row = (payload, locked, candidates, seconds)
            with self._lock:
                self._store[key] = (job.disk_path, job.revision, row)
                self._store.move_to_end(key)
                while len(self._store) > _STORE_SIZE:
                    self._store.popitem(last=False)
                self.counts["saved"] += 1
            if job.disk_path is not None:
                store_payload(job.disk_path, key, row, revision=job.revision)

    def take(self, key: tuple):
        from .store import solve_cache_revision

        with self._lock:
            entry = self._store.get(key)
        if entry is None:
            return None
        path, revision, row = entry
        if path is not None and solve_cache_revision(path) != revision:
            with self._lock:
                self._store.pop(key, None)
            return None
        with self._lock:
            self.counts["hits"] += 1
        return row

    def clear(self) -> None:
        with self._lock:
            self._queue.clear()
            self._store.clear()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {"workers": self.workers, "ready": all(future.done() for future in self._warming),
                    "queued": len(self._queue), "running": len(self._running), "stored": len(self._store), **self.counts}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._queue.clear()
        self._pool.shutdown(wait=True, cancel_futures=True)
        self._storer.shutdown(wait=True)


_ACTIVE: Presolver | None = None
_ACTIVE_LOCK = Lock()


def start() -> Presolver | None:
    global _ACTIVE
    workers = configured_workers()
    with _ACTIVE_LOCK:
        if _ACTIVE is None and workers > 0:
            _ACTIVE = Presolver(workers)
        return _ACTIVE


def stop() -> None:
    global _ACTIVE
    with _ACTIVE_LOCK:
        active, _ACTIVE = _ACTIVE, None
    if active is not None:
        active.close()


def active() -> Presolver | None:
    return _ACTIVE


def take(key: tuple):
    presolver = _ACTIVE
    return presolver.take(key) if presolver is not None else None


def clear() -> None:
    presolver = _ACTIVE
    if presolver is not None:
        presolver.clear()
