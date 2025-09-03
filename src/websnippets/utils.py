from __future__ import annotations

from typing import Optional


def safe_int(text: Optional[str], *, default: int = 0) -> int:
    if text:
        try:
            return int(text)
        except Exception:
            pass
    return default
