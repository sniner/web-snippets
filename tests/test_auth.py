import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from websnippets import commons
from websnippets.api import auth


def make_client() -> TestClient:
    app = FastAPI()
    router = APIRouter(dependencies=[Depends(auth.require_token)])

    @router.get("/protected")
    def protected() -> dict[str, bool]:
        return {"ok": True}

    app.include_router(router)
    return TestClient(app)


def test_no_token_configured_allows_access(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(commons, "API_TOKEN", None)
    client = make_client()
    assert client.get("/protected").status_code == 200


def test_missing_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(commons, "API_TOKEN", "sesame")
    client = make_client()
    assert client.get("/protected").status_code == 401


def test_wrong_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(commons, "API_TOKEN", "sesame")
    client = make_client()
    assert client.get("/protected", params={"access_token": "wrong"}).status_code == 401


def test_correct_token_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(commons, "API_TOKEN", "sesame")
    client = make_client()
    resp = client.get("/protected", params={"access_token": "sesame"})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
