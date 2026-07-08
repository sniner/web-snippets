from __future__ import annotations

import logging
import os
import time
import traceback
from dataclasses import dataclass
from typing import Optional, Tuple

from . import assets, snippet
from .. import browser, cache, commons, utils, webutils

log = logging.getLogger(__name__)

from fastapi import APIRouter, Request, Path, Query
from fastapi.responses import HTMLResponse, PlainTextResponse


router = APIRouter()


KACHELMANN_DEFAULT_LOCATION="2950159-berlin"
KACHELMANN_TREND_DIV_SELECTOR = "#weather-overview-14daystrend"
KACHELMANN_TREND_SHORT_SELECTOR = ".trend14days-diagram-short"


@dataclass
class CacheItem:
    url: str
    fragment: str
    status_code: int

def get_kachelmann_trend(location: str) -> CacheItem:
    page_url = f"https://kachelmannwetter.com/de/wetter/{location}"
    print("RELOAD")
    try:
        with browser.BrowserFactory().chrome() as b:
            page = b.get(page_url, ready_selector=KACHELMANN_TREND_DIV_SELECTOR)
        frag = webutils.first_fragment_by_selector(page, KACHELMANN_TREND_SHORT_SELECTOR, outer=True)
        if frag:
            base_for_assets = webutils.origin(page_url)
            # Kachelmann (Akamai) blockt den Asset-Proxy per TLS-Fingerprint,
            # erlaubt aber direktes Laden im Browser -> absolute URLs statt Proxy.
            frag = assets.rewrite_assets(frag, base_url=base_for_assets, mode="absolute")
        else:
            frag = "<p>Inhalt nicht gefunden</p>"
        return CacheItem(page_url, frag, 200)
    except Exception as e:
        if commons.DEBUG:
            log.error("URL: {page_url} -> {e}\n{traceback.format_exc()}")
        return CacheItem(page_url, f"<p><b>ERROR:</b> {e}</p>", 502)


# _kachelmann_cache: cache.LazyLoadCache[str, CacheItem] = cache.LazyLoadCache(
#     lazy_load=get_kachelmann_trend,
#     load_on_miss=True,
#     wait_for_load=True,
#     ttl=3600*3,
#     max_stale=3600*24,
# )

_kachelmann_cache: cache.ActiveLoadCache[str, CacheItem] = cache.ActiveLoadCache(
    lazy_load=get_kachelmann_trend,
    load_on_miss=True,
    wait_for_load=True,
    ttl=3600*3,  # Daten bleiben 3 Stunden frisch
    scan_interval=600,  # alle 10 Minuten nach veralteten Einträgen suchen
)

@router.get("/api/v1/kachelmann/14daystrend/{location}", response_class=HTMLResponse)
def kachelmann_div(
    request: Request,
    location: str = Path(..., pattern=r"^[0-9]+-[a-z0-9\-]+$"),
) -> HTMLResponse:
    item = _kachelmann_cache.get(location)
    if item:
        return HTMLResponse(
            snippet.document(snippet=item.fragment, url=item.url),
            status_code=item.status_code,
        )
    else:
        return HTMLResponse(
            snippet.document(
                snippet="<p><b>INFO:</b> No data available yet</p>",
                url=str(request.url),
            ),
            status_code=200,
        )
