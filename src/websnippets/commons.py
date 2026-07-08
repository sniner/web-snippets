from __future__ import annotations

import os
from .utils import safe_int


DEBUG = os.getenv("DEBUG", "0") == "1"

CACHE_TTL_SECONDS = safe_int(os.getenv("CACHE_TTL_SECONDS"), default=3600)

# Token for API access (?access_token=...); None disables the check.
API_TOKEN = os.getenv("API_TOKEN") or None
