from __future__ import annotations

import logging
import re
from typing import Literal, Optional
from urllib.parse import urljoin, urlparse, quote

import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag
from fastapi import APIRouter, Query
from fastapi.responses import Response

from .. import browser, commons, webutils


log = logging.getLogger(__name__)


PROXY_ENDPOINT = "/api/v1/proxy"


def _proxy_url(url_val: Optional[str], *, base_url: str) -> Optional[str]:
    """Baut die Proxy-URL für url_val relativ zu base_url."""
    if not url_val or url_val.startswith(("#", "data:", "blob:")):
        return None
    return f"{PROXY_ENDPOINT}?_base={quote(base_url, safe='')}&_url={quote(url_val, safe='')}"

def _absolute_url(url_val: Optional[str], *, base_url: str) -> Optional[str]:
    """Löst url_val relativ zu base_url zu einer absoluten URL auf."""
    if not url_val or url_val.startswith(("#", "data:", "blob:")):
        return None
    return urljoin(base_url, url_val)

def _first_attr_str(el: Tag, *keys: str) -> str | None:
    """Gibt den ersten Attributwert zurück, der ein str ist (sonst None)."""
    for k in keys:
        v = el.get(k)
        if isinstance(v, str):
            return v
    return None

def rewrite_assets(
    html: str,
    base_url: str,
    mode: Literal["proxy", "absolute"] = "proxy",
) -> str:
    """
    Schreibt Quellen (img/src, SVG image/use hrefs, CSS url(...) in style) um:
      - mode="proxy": auf /api/v1/proxy?_base=<base>&_url=<rel|abs>
      - mode="absolute": auf absolute URLs relativ zu base_url (für Seiten,
        deren CDN Nicht-Browser-Clients blockt, der Client aber direkt laden darf)
    """
    _rewrite_url = _proxy_url if mode == "proxy" else _absolute_url
    soup = BeautifulSoup(html, "lxml")

    # <img>
    for el in soup.find_all("img"):
        if not isinstance(el, Tag):
            continue
        src = _first_attr_str(el, "src", "data-src", "data-original", "data-lazy-src")
        new = _rewrite_url(src, base_url=base_url)
        if new:
            el["src"] = new
        for k in ("srcset", "data-src", "data-original", "data-lazy-src",
                  "data-srcset", "data-lazy-srcset", "loading"):
            if k in el.attrs:
                del el.attrs[k]

    # SVG <image>
    for el in soup.find_all("image"):
        if not isinstance(el, Tag):
            continue
        href = _first_attr_str(el, "xlink:href", "href")
        new = _rewrite_url(href, base_url=base_url)
        if new:
            el["xlink:href"] = new
            el["href"] = new

    # SVG <use>
    for el in soup.find_all("use"):
        if not isinstance(el, Tag):
            continue
        href = _first_attr_str(el, "xlink:href", "href")
        new = _rewrite_url(href, base_url=base_url)
        if new:
            el["xlink:href"] = new
            el["href"] = new

    # Inline CSS url(...)
    for el in soup.find_all(style=True):
        if not isinstance(el, Tag):
            continue
        style: str = str(el.get("style") or "")

        def repl(m: re.Match[str]) -> str:
            raw = m.group(1).strip("'\"")
            proxed = _rewrite_url(raw, base_url=base_url)
            return f"url({proxed})" if proxed else m.group(0)

        style_new = re.sub(r"url\(([^)]+)\)", repl, style)
        if style_new != style:
            el["style"] = style_new

    return str(soup)


router = APIRouter()


_http_client = httpx.Client(
    timeout=15.0,
    follow_redirects=True,
    headers={
        "User-Agent": browser.CHROME_USER_AGENT,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.7",
    },
)

@router.get(PROXY_ENDPOINT)
def proxy(
    _url: str = Query(..., description="relative oder absolute URL"),
    _base: Optional[str] = Query(None, description="Base-URL für Relativauflösung"),
) -> Response:
    """
    Generischer Proxy:
      - Relatives `_url` ⇒ `_base` MUSS gesetzt sein.
      - Absolutes `_url` ⇒ `_base` optional (nur Referer/Origin).
    """
    target = _url
    if not urlparse(target).scheme:
        if not _base:
            return Response("missing base", status_code=400)
        target = urljoin(_base, _url)

    referer_base = webutils.origin(_base) if _base else webutils.origin(target)

    try:
        r: httpx.Response = _http_client.get(target, headers={"Referer": referer_base})
        ct = r.headers.get("content-type", "application/octet-stream")
        headers = {"Cache-Control": f"public, max-age={commons.CACHE_TTL_SECONDS}"}
        return Response(r.content, media_type=ct, headers=headers, status_code=r.status_code)
    except Exception:
        log.exception("proxy fetch failed for %s (base=%s)", target, _base)
        return Response(status_code=502)
