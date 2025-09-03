from __future__ import annotations

import logging
import time
import traceback
from typing import Optional, Tuple

from .. import webutils


log = logging.getLogger(__name__)


HTML_SHELL = """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <base href="{base}">
  <style>
    html,body{{margin:0;background:#111;color:#eee;font-family:system-ui,Segoe UI,Roboto,Ubuntu,sans-serif}}
    .wrap{{padding:8px}}
  </style>
</head>
<body><div class="wrap">{inner}</div></body></html>
"""

def document(snippet: str, url: str) -> str:
    return HTML_SHELL.format(inner=snippet, base=webutils.origin(url))
