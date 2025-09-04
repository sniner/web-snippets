from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, Generic, Hashable, Optional, TypeVar, Union

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")

def _now() -> float:
    return time.monotonic()

@dataclass(frozen=True)
class CacheEntry(Generic[V]):
    value: V
    expires_at: float

_MISSING = object()

class Cache(Generic[K, V]):
    def __init__(self, ttl: int = 3600):
        self.default_ttl = max(int(ttl), 0)
        self._entries: Dict[K, CacheEntry[V]] = {}

    def _expired(self, entry: CacheEntry[V]) -> bool:
        return entry.expires_at <= _now()

    def get(self, key: K, default: Any = None) -> Union[V, Any]:
        entry = self._entries.get(key)
        if entry is None:
            return default
        if self._expired(entry):
            del self._entries[key]
            return default
        return entry.value

    def set(self, key: K, value: V, *, ttl: Optional[int] = None) -> None:
        t = self.default_ttl if ttl is None else max(int(ttl), 0)
        self._entries[key] = CacheEntry(value=value, expires_at=_now() + t)

    def __getitem__(self, key: K) -> V:
        v = self.get(key, _MISSING)
        if v is _MISSING:
            raise KeyError(key)
        return v

    def __setitem__(self, key: K, value: V) -> None:
        self.set(key, value)

    def __delitem__(self, key: K) -> None:
        del self._entries[key]

    def __contains__(self, key: K) -> bool:
        entry = self._entries.get(key)
        return bool(entry and not self._expired(entry))

    def purge(self) -> int:
        now = _now()
        dead_keys = [k for k, e in self._entries.items() if e.expires_at <= now]
        for k in dead_keys:
            del self._entries[k]
        return len(dead_keys)

    def clear(self) -> None:
        self._entries.clear()
