import threading
import time
from collections import OrderedDict
from typing import Any, Hashable, Optional


class TTLCache:
    """Small thread-safe in-memory cache with expiry and size cap (per process)."""

    def __init__(self, ttl_seconds: float = 1800, max_entries: int = 200):
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self._data: "OrderedDict[Hashable, tuple]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> Optional[Any]:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at < time.monotonic():
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + self.ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
