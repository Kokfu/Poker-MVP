"""Bounded cache for exact values that are expensive to compute concurrently."""
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock, Thread
from typing import Generic, TypeVar


Value = TypeVar("Value")


class ExactCache(Generic[Value]):
    def __init__(self, capacity: int):
        self._capacity = capacity
        self._values: OrderedDict[tuple, Value] = OrderedDict()
        self._pending: dict[tuple, Future[Value]] = {}
        self._lock = Lock()

    def get_or_compute(self, key: tuple, compute: Callable[[], Value]) -> Value:
        with self._lock:
            if key in self._values:
                self._values.move_to_end(key)
                return self._values[key]
            pending = self._pending.get(key)
            is_owner = pending is None
            if is_owner:
                pending = self._pending[key] = Future()
        if not is_owner:
            return pending.result()
        return self._fill(key, pending, compute)

    def _fill(self, key: tuple, pending: Future, compute: Callable[[], Value]) -> Value:
        try:
            value = compute()
        except BaseException as error:
            with self._lock:
                del self._pending[key]
            pending.set_exception(error)
            raise
        with self._lock:
            self._values[key] = value
            if len(self._values) > self._capacity:
                self._values.popitem(last=False)
            del self._pending[key]
        pending.set_result(value)
        return value

    def has(self, key: tuple) -> bool:
        """Whether ``key`` is cached or being computed."""
        with self._lock:
            return key in self._values or key in self._pending

    def start(self, key: tuple, compute: Callable[[], Value]) -> bool:
        """Compute ``key`` in a background thread unless it is cached or pending.

        Callers of ``get_or_compute`` for the same key wait for that result.
        """
        with self._lock:
            if key in self._values or key in self._pending:
                return False
            pending = self._pending[key] = Future()

        def run():
            try:
                self._fill(key, pending, compute)
            except BaseException:
                pass  # waiters receive the exception through the future

        Thread(target=run, name="exact-cache-start", daemon=True).start()
        return True

    def clear(self) -> None:
        with self._lock:
            self._values.clear()
