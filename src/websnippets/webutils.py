from __future__ import annotations

import logging
from urllib.parse import urlsplit
from typing import Iterable, Iterator, Optional, Tuple

from bs4 import BeautifulSoup
from bs4.element import Tag


log = logging.getLogger(__name__)


def origin(url: str) -> str:
    """https://host[:port]/ aus URL extrahieren, mit trailing Slash."""
    s = urlsplit(url)
    return f"{s.scheme}://{s.netloc}/"


def first_node_by_selector(
    html: str,
    selector: str | Iterable[str],
) -> Optional[Tag]:
    soup = BeautifulSoup(html, "lxml")
    selectors = (selector,) if isinstance(selector, str) else tuple(selector)
    combined = ",".join(selectors)

    return soup.select_one(combined)

def first_fragment_by_selector(
    html: str,
    selector: str | Iterable[str],
    *,
    outer: bool = True,
    default: Optional[str] = None,
) -> Optional[str]:
    """
    Liefert das erste Element (per CSS-Selektor) als HTML-Fragment.
    outer=True => outerHTML, outer=False => innerHTML.
    Fallback: gibt `html` unverändert zurück, wenn kein Treffer.
    """
    node = first_node_by_selector(html, selector)
    if isinstance(node, Tag):
        return str(node) if outer else "".join(str(c) for c in node.contents)
    return default

def nodes_by_selector(
    html: str,
    selector: str | Iterable[str],
    *,
    dedupe: bool = True,
) -> Iterator[Tag]:
    soup = BeautifulSoup(html, "lxml")
    selectors = (selector,) if isinstance(selector, str) else tuple(selector)
    combined = ",".join(selectors)

    seen: set[int] = set()
    for node in soup.select(combined):
        if not isinstance(node, Tag):
            continue
        oid = id(node)
        if dedupe and oid in seen:
            continue
        seen.add(oid)
        yield node

def fragments_by_selector(
    html: str,
    selector: str | Iterable[str],
    *,
    outer: bool = True,
    dedupe: bool = True,
) -> Iterator[str]:
    """
    Erzeugt alle Treffer (in Dokumentreihenfolge) als HTML-Fragmente.
    - `selector`: CSS-Selektor(e). Mehrere Selektoren sind Union (`,`).
    - `outer=True`: outerHTML, sonst innerHTML.
    - `dedupe=True`: vermeidet Duplikate, falls ein Element mehrere Selektoren matcht.
    """
    for node in nodes_by_selector(html, selector, dedupe=dedupe):
        yield str(node) if outer else "".join(str(c) for c in node.contents)
