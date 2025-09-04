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
    Refresh-Ahead Cache (proaktives Nachladen):
    - Frische Werte werden normal geliefert.
    - Abgelaufene Werte werden standardmäßig weiterhin geliefert (stale),
      während im Hintergrund sofort neu geladen wird.
      Dieses Verhalten lässt sich global (allow_stale_default) oder pro get()
      via allow_stale=False unterbinden.
    - Ein periodischer Scanner lädt abgelaufene Einträge aktiv nach,
      ohne dass ein get() sie anfasst.
    - lazy_load(key) darf V oder (V, ttl_in_s) zurückgeben.
    - Fehler beim Nachladen erzeugen pro Key ein Backoff-Fenster.

    Parameter:
        ttl:                Default-TTL neuer/geladener Werte.
        lazy_load:          Callable zum Nachladen (fehlend/abgelaufen).
        scan_interval:      Sekundentakt für den aktiven Scan.
        refresh_backoff:    Sek. Sperrfrist nach fehlgeschlagenem Nachladen.
        allow_stale_default:Standard für get(..., allow_stale=?).
        load_on_miss:       Miss triggert Hintergrund-Load.
        wait_for_load:      Bei Miss synchron laden und Ergebnis liefern.

    Thread-sicher via RLock; Hintergrundthreads sind daemon=True.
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
        self._next_refresh_after: Dict[K, float] = {}  # per-key Backoff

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
                # Miss: optional sofort laden
                if self.lazy_load and self.load_on_miss:
                    if self.wait_for_load:
                        self._refresh_worker(key)  # synchron
                        entry = self._entries.get(key)
                        return entry.value if entry else default
                    else:
                        self._spawn_refresh_if_needed(key)
                return default

            if not self._expired(entry):
                return entry.value

            # expired
            if allow_stale_eff:
                # sofort Refresh anstoßen, aber stale liefern
                self._spawn_refresh_if_needed(key)
                return entry.value

            # kein stale gewünscht -> wie Basis: löschen & default
            del self._entries[key]
            return default

    def shutdown(self, *, join_timeout: Optional[float] = 1.0) -> None:
        """Scanner sauber beenden (optional)."""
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
        # Schlichte periodische Schleife; bewusst einfach gehalten.
        while not self._stop.is_set():
            now = _now()
            expired_keys: list[K] = []
            with self._lock:
                for k, e in self._entries.items():
                    if e.expires_at <= now:
                        expired_keys.append(k)
            # Außerhalb des Locks Refreshs anstoßen
            for k in expired_keys:
                self._spawn_refresh_if_needed(k)

            # Optional: auf nächstes ablaufendes Entry warten wäre aufwendiger;
            # hier genügt ein fester Takt.
            self._stop.wait(self.scan_interval)

    # ---- Housekeeping ----

    def __contains__(self, key: K) -> bool:
        # True nur für frische Einträge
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
