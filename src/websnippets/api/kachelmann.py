from __future__ import annotations

import logging
import os
import time
import traceback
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

_kachelmann_cache: cache.Cache[str, str] = cache.Cache()

def get_kachelmann_trend(location: str) -> Tuple[str, str, int]:
    page_url = f"https://kachelmannwetter.com/de/wetter/{location}"
    try:
        frag = _kachelmann_cache.get(page_url)
        if not frag:
            with browser.BrowserFactory().chrome() as b:
                page = b.get(page_url, ready_selector=KACHELMANN_TREND_DIV_SELECTOR)
            frag = webutils.first_fragment_by_selector(page, KACHELMANN_TREND_SHORT_SELECTOR, outer=True)
            base_for_assets = webutils.origin(page_url)
            frag = assets.rewrite_assets(frag, base_url=base_for_assets)
            _kachelmann_cache.set(page_url, frag)
        return frag, page_url, 200
    except Exception as e:
        if commons.DEBUG:
            log.error("URL: {page_url} -> {e}\n{traceback.format_exc()}")
        return f"<p><b>ERROR:</b> {e}</p>", page_url, 502


@router.get("/api/v1/kachelmann/14daystrend/{location}", response_class=HTMLResponse)
def kachelmann_div(
    request: Request,
    location: str = Path(..., pattern=r"^[0-9]+-[a-z0-9\-]+$"),
) -> HTMLResponse:
    result, url, code = get_kachelmann_trend(location)
    return HTMLResponse(
        snippet.document(snippet=result, url=url),
        status_code=code,
    )
