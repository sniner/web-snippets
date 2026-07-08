from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple, Union
import threading
import logging
import time

from .base import Cache, CacheEntry, K, V, _now
from .lazy import LazyLoadRet

log = logging.getLogger(__name__)


class ActiveLoadCache(Cache[K, V]):
    """
    Refresh-ahead cache (proactive reloading):
    - Fresh values are served as usual.
    - Expired values are still served by default (stale) while an immediate
      reload happens in the background. This behavior can be disabled
      globally (allow_stale) or per get() via allow_stale=False.
    - A periodic scanner actively reloads expired entries without any get()
      touching them.
    - lazy_load(key) may return V or (V, ttl_in_s).
    - Reload failures create a per-key backoff window.

    Parameters:
        ttl:                Default TTL of new/loaded values.
        lazy_load:          Callable for reloading (missing/expired).
        scan_interval:      Interval in seconds for the active scan.
        refresh_backoff:    Seconds of hold-off after a failed reload.
        allow_stale:        Default for get(..., allow_stale=?).
        load_on_miss:       A miss triggers a background load.
        wait_for_load:      On a miss, load synchronously and return the result.

    Thread-safe via RLock; background threads are daemon=True.
    """

    def __init__(
        self,
        ttl: int = 3600,
        *,
        lazy_load: Optional[Callable[[K], LazyLoadRet]] = None,
        scan_interval: int = 2,
        refresh_backoff: int = 30,
        allow_stale: bool = True,
        load_on_miss: bool = False,
        wait_for_load: bool = False,
    ) -> None:
        super().__init__(ttl=ttl)
        self.lazy_load = lazy_load
        self.scan_interval = max(int(scan_interval), 1)
        self.refresh_backoff = max(int(refresh_backoff), 1)
        self.allow_stale = bool(allow_stale)
        self.load_on_miss = bool(load_on_miss)
        self.wait_for_load = bool(wait_for_load)

        self._lock = threading.RLock()
        self._refreshing: set[K] = set()
        self._next_refresh_after: Dict[K, float] = {}  # per-key backoff

        self._stop = threading.Event()
        self._scanner = threading.Thread(target=self._scan_loop, daemon=True)
        self._scanner.start()

    # ---------- Public API ----------

    def get(
        self,
        key: K,
        default: Any = None,
        *,
        allow_stale: Optional[bool] = None,
    ) -> Union[V, Any]:
        allow_stale_eff = self.allow_stale if allow_stale is None else bool(allow_stale)

        with self._lock:
            entry = self._entries.get(key)

            if entry is None:
                # miss: optionally load right away
                if self.lazy_load and self.load_on_miss:
                    if self.wait_for_load:
                        self._refresh_worker(key)  # synchronous
                        entry = self._entries.get(key)
                        return entry.value if entry else default
                    else:
                        self._spawn_refresh_if_needed(key)
                return default

            if not self._expired(entry):
                return entry.value

            # expired
            if allow_stale_eff:
                # trigger a refresh immediately, but serve stale
                self._spawn_refresh_if_needed(key)
                return entry.value

            # stale not wanted -> like base: delete & default
            del self._entries[key]
            return default

    def shutdown(self, *, join_timeout: Optional[float] = 1.0) -> None:
        """Shut down the scanner cleanly (optional)."""
        self._stop.set()
        self._scanner.join(timeout=join_timeout)

    # ---------- Internals ----------

    def _spawn_refresh_if_needed(self, key: K) -> None:
        if not self.lazy_load:
            return
        now = _now()
        with self._lock:
            if key in self._refreshing:
                return
            next_ok = self._next_refresh_after.get(key, 0.0)
            if now < next_ok:
                return
            self._refreshing.add(key)
            t = threading.Thread(target=self._refresh_worker, args=(key,), daemon=True)
            t.start()

    def _refresh_worker(self, key: K) -> None:
        try:
            log.debug("refresh-ahead: executing lazy_load for %r", key)
            result = self.lazy_load(key)  # type: ignore[misc]
            if isinstance(result, tuple) and len(result) == 2:
                value, ttl = result  # type: ignore[misc]
                ttl = max(int(ttl), 0)
            else:
                value = result  # type: ignore[assignment]
                ttl = self.default_ttl

            with self._lock:
                self._entries[key] = CacheEntry(value=value, expires_at=_now() + ttl)  # type: ignore
                self._next_refresh_after.pop(key, None)
            log.debug("refresh-ahead: success for %r (ttl=%s)", key, ttl)

        except Exception as e:
            log.warning("refresh-ahead: lazy_load failed for %r: %s", key, e)
            with self._lock:
                self._next_refresh_after[key] = _now() + self.refresh_backoff
        finally:
            with self._lock:
                self._refreshing.discard(key)

    def _scan_loop(self) -> None:
        # Plain periodic loop; deliberately kept simple.
        while not self._stop.is_set():
            now = _now()
            expired_keys: list[K] = []
            with self._lock:
                for k, e in self._entries.items():
                    if e.expires_at <= now:
                        expired_keys.append(k)
            # Trigger refreshes outside the lock
            for k in expired_keys:
                self._spawn_refresh_if_needed(k)

            # Optional: waiting for the next expiring entry would be more
            # elaborate; a fixed interval is good enough here.
            self._stop.wait(self.scan_interval)

    # ---- Housekeeping ----

    def __contains__(self, key: K) -> bool:
        # True only for fresh entries
        with self._lock:
            entry = self._entries.get(key)
            return bool(entry and not self._expired(entry))

    def __delitem__(self, key: K) -> None:
        with self._lock:
            super().__delitem__(key)
            self._refreshing.discard(key)
            self._next_refresh_after.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            super().clear()
            self._refreshing.clear()
            self._next_refresh_after.clear()
