from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

import uvicorn

from . import assets, kachelmann


log = logging.getLogger(__name__)

app = FastAPI()


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> PlainTextResponse:
    return PlainTextResponse("ok")


def main() -> None:
    app.include_router(assets.router)
    app.include_router(kachelmann.router)
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)
    finally:
        pass
