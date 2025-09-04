#!/usr/bin/python

import logging
import sys
import time

from websnippets.lazycache import LazyLoadCache
from websnippets.browser import BrowserFactory
from websnippets.webutils import first_node_by_selector


log = logging.getLogger(__name__)


def load_page(url: str) -> str:
    log.info(f"load_page({url!r})")
    with BrowserFactory().chrome() as b:
        page = b.get(url)
        node = first_node_by_selector(page, "input#ip-lookup")
        return str(node.get("value")) if node else ""

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)

    cache = LazyLoadCache(
        ttl=8,
        max_stale=15,
        load_on_miss=True,
        lazy_load=load_page,
    )

    print("==== FIRST GET ====")
    print(cache.get("https://ip.me", "Nothing here yet ..."), file=sys.stderr)
    time.sleep(5)
    print("==== SECOND GET ====")
    print(cache.get("https://ip.me", "Still nothing here yet ..."), file=sys.stderr)
    time.sleep(5)
    print("==== THIRD GET ====")
    print(cache.get("https://ip.me", "Still nothing here yet ..."), file=sys.stderr)
    time.sleep(10)
    print("==== FOURTH GET ====")
    print(cache.get("https://ip.me", "Still nothing here yet ..."), file=sys.stderr)
