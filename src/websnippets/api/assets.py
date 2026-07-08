from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from bs4.element import Tag


log = logging.getLogger(__name__)


def _absolute_url(url_val: str | None, *, base_url: str) -> str | None:
    """Resolves url_val relative to base_url into an absolute URL."""
    if not url_val or url_val.startswith(("#", "data:", "blob:")):
        return None
    return urljoin(base_url, url_val)

def _first_attr_str(el: Tag, *keys: str) -> str | None:
    """Returns the first attribute value that is a str (None otherwise)."""
    for k in keys:
        v = el.get(k)
        if isinstance(v, str):
            return v
    return None

def rewrite_assets(html: str, base_url: str) -> str:
    """
    Rewrites sources (img/src, SVG image/use hrefs, CSS url(...) in style)
    to absolute URLs relative to base_url. The assets are then loaded
    directly by the client's browser, which also works for sites whose CDN
    blocks non-browser clients (e.g. by TLS fingerprint), as long as they
    allow hotlinking.
    """
    soup = BeautifulSoup(html, "lxml")

    # <img>
    for el in soup.find_all("img"):
        if not isinstance(el, Tag):
            continue
        src = _first_attr_str(el, "src", "data-src", "data-original", "data-lazy-src")
        new = _absolute_url(src, base_url=base_url)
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
        new = _absolute_url(href, base_url=base_url)
        if new:
            el["xlink:href"] = new
            el["href"] = new

    # SVG <use>
    for el in soup.find_all("use"):
        if not isinstance(el, Tag):
            continue
        href = _first_attr_str(el, "xlink:href", "href")
        new = _absolute_url(href, base_url=base_url)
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
            absolute = _absolute_url(raw, base_url=base_url)
            return f"url({absolute})" if absolute else m.group(0)

        style_new = re.sub(r"url\(([^)]+)\)", repl, style)
        if style_new != style:
            el["style"] = style_new

    return str(soup)
