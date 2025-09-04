from __future__ import annotations

from typing import Any, Callable, Dict, Tuple, Union, Optional
import threading
import logging

from .cache import Cache, CacheEntry, K, V, _now

log = logging.getLogger(__name__)


LazyLoadRet = Union[V, Tuple[V, int]]

class LazyLoadCache(Cache[K, V]):
    """
    Erweiterter Cache mit stale-while-revalidate (SWR):
    - Frische Werte: normal liefern.
    - Abgelaufene Werte: bis 'max_stale' weiter liefern und im Hintergrund neu laden.
    - 'lazy_load(key)' lädt nach, darf V oder (V, ttl_in_s) zurückgeben.
    - Optional: load_on_miss -> Miss startet Hintergrund-Load, liefert aber 'default'.
    Thread-sicher via RLock.
    """

    def __init__(
        self,
        ttl: int = 3600,
        *,
        lazy_load: Optional[Callable[[K], LazyLoadRet]] = None,
        max_stale: int = 0,
        refresh_backoff: int = 30,
        load_on_miss: bool = False,
        wait_for_load: bool = False,
    ) -> None:
        super().__init__(ttl=ttl)
        self.lazy_load = lazy_load
        self.max_stale = max(int(max_stale), 0)
        self.refresh_backoff = max(int(refresh_backoff), 1)
        self.load_on_miss = bool(load_on_miss)
        self.wait_for_load = bool(wait_for_load)

        self._lock = threading.RLock()
        self._refreshing: set[K] = set()
        self._next_refresh_after: Dict[K, float] = {}  # per-key Backoff

    def _within_stale_window(self, entry: CacheEntry[V]) -> bool:
        # max_stale==0 bedeutet: stale unbegrenzt zulassen, bis Revalidate fertig
        return (self.max_stale == 0) or (_now() <= entry.expires_at + self.max_stale)

    def _spawn_refresh_if_needed(self, key: K) -> None:
        if not self.lazy_load:
            return
        with self._lock:
            if key in self._refreshing:
                return
            next_ok = self._next_refresh_after.get(key, 0.0)
            if _now() < next_ok:
                return
            self._refreshing.add(key)
            t = threading.Thread(target=self._refresh_worker, args=(key,), daemon=True)
            t.start()

    def _refresh_worker(self, key: K) -> None:
        try:
            log.debug("executing lazy_load for key %r", key)
            result = self.lazy_load(key)  # type: ignore[misc]
            if isinstance(result, tuple) and len(result) == 2:
                value, ttl = result  # type: ignore[misc]
                ttl = max(int(ttl), 0)
            else:
                value = result  # type: ignore[assignment]
                ttl = self.default_ttl

            log.debug("lazy_load for key %r succeeded, ttl=%r", key, ttl)
            with self._lock:
                self._entries[key] = CacheEntry(value=value, expires_at=_now() + ttl)  # type: ignore
                self._next_refresh_after.pop(key, None)

        except Exception as e:
            log.warning("lazy_load for key %r failed: %s", key, e)
            with self._lock:
                self._next_refresh_after[key] = _now() + self.refresh_backoff
        finally:
            with self._lock:
                self._refreshing.discard(key)

    def get(self, key: K, default: Any = None, *, allow_stale: bool = True) -> Union[V, Any]:
        with self._lock:
            entry = self._entries.get(key)

            if entry is None:
                if self.lazy_load and self.load_on_miss:
                    if self.wait_for_load:
                        self._refresh_worker(key)
                        entry = self._entries.get(key)
                        return entry.value if entry else default
                    else:
                        self._spawn_refresh_if_needed(key)
                return default

            if not self._expired(entry):
                return entry.value

            # expired
            if self.lazy_load and allow_stale and self._within_stale_window(entry):
                self._spawn_refresh_if_needed(key)
                return entry.value

            # außerhalb Stale-Fenster ODER SWR aus -> wie Basis: löschen & default
            del self._entries[key]
            return default

    def set(self, key: K, value: V, *, ttl: Optional[int] = None) -> None:
        with self._lock:
            super().set(key, value, ttl=ttl)

    def __delitem__(self, key: K) -> None:
        with self._lock:
            super().__delitem__(key)
            self._refreshing.discard(key)
            self._next_refresh_after.pop(key, None)

    def __contains__(self, key: K) -> bool:
        # Bewahrt das Semantik der Basis: True nur für frische Einträge
        with self._lock:
            entry = self._entries.get(key)
            return bool(entry and not self._expired(entry))

    def purge(self) -> int:
        # Entfernt nur Einträge, die nicht mehr als „stale ok“ gelten
        now = _now()
        with self._lock:
            dead_keys = [
                k for k, e in self._entries.items()
                if e.expires_at <= now and not self._within_stale_window(e)
            ]
            for k in dead_keys:
                del self._entries[k]
                self._refreshing.discard(k)
                self._next_refresh_after.pop(k, None)
            return len(dead_keys)

    def clear(self) -> None:
        with self._lock:
            super().clear()
            self._refreshing.clear()
            self._next_refresh_after.clear()
