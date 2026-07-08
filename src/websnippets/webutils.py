from __future__ import annotations

import logging
from urllib.parse import urlsplit
from typing import Iterable, Iterator, Optional, Tuple

from bs4 import BeautifulSoup
from bs4.element import Tag


log = logging.getLogger(__name__)


def origin(url: str) -> str:
    """Extract https://host[:port]/ from URL, with trailing slash."""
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
    Returns the first element (by CSS selector) as an HTML fragment.
    outer=True => outerHTML, outer=False => innerHTML.
    Returns `default` if there is no match.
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
    Yields all matches (in document order) as HTML fragments.
    - `selector`: CSS selector(s). Multiple selectors form a union (`,`).
    - `outer=True`: outerHTML, otherwise innerHTML.
    - `dedupe=True`: avoids duplicates if an element matches several selectors.
    """
    for node in nodes_by_selector(html, selector, dedupe=dedupe):
        yield str(node) if outer else "".join(str(c) for c in node.contents)
