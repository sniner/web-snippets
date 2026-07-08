from __future__ import annotations

import logging
import secrets

from fastapi import HTTPException, Query

from .. import commons


log = logging.getLogger(__name__)


def require_token(
    access_token: str | None = Query(None, description="API access token"),
) -> None:
    """
    FastAPI dependency: validates ?access_token= against the API_TOKEN
    environment variable. If API_TOKEN is not set, access is unrestricted.
    """
    if commons.API_TOKEN is None:
        return
    if access_token is None or not secrets.compare_digest(
        access_token, commons.API_TOKEN
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing access token")
