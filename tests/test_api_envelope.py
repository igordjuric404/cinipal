"""M11-01: the REST base paths and the error envelope. FastAPI TestClient, no network."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api.app import BETA_HEADER, create_app
from api.errors import STATUS_TO_CODE, ApiError, ErrorCode

CODES = {
    "conflict", "internal", "invalid_argument", "not_found", "payload_too_large",
    "permission_denied", "precondition_failed", "resource_exhausted", "unauthenticated",
    "unavailable", "unsupported_media_type",
}


class FakeEvents:
    def get(self, channel=None):
        return [{"incident_id": channel, "type": "x"}] if channel else []


def build():
    app = create_app(events=FakeEvents())

    for status in STATUS_TO_CODE:
        def make(status):
            def route():
                raise HTTPException(status_code=status, detail=f"detail {status}")
            return route
        app.get(f"/probe/{status}")(make(status))

    @app.get("/probe/retry")
    def retry():
        raise ApiError(ErrorCode.resource_exhausted, "slow down", retry_after=17, status=429)

    @app.get("/probe/no-retry")
    def no_retry():
        raise ApiError(ErrorCode.conflict, "reused key", status=409)

    @app.get("/probe/typed")
    def typed(q: int):
        return {"q": q}

    @app.get("/probe/boom")
    def boom():
        raise RuntimeError("hidden secret traceback text")

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def client():
    return build()


def test_code_enum_has_exactly_11_members():
    assert len(ErrorCode) == 11
    assert {c.value for c in ErrorCode} == CODES


@pytest.mark.parametrize("status,code", sorted((s, c.value) for s, c in STATUS_TO_CODE.items()))
def test_status_maps_to_code(client, status, code):
    resp = client.get(f"/probe/{status}")
    assert resp.status_code == status
    body = resp.json()
    assert "detail" not in body
    assert body == {"error": {"code": code, "message": f"detail {status}"}}
    assert "Retry-After" not in resp.headers


def test_retry_after_mirrored_in_header(client):
    resp = client.get("/probe/retry")
    assert resp.status_code == 429
    assert resp.json() == {"error": {"code": "resource_exhausted", "message": "slow down", "retry_after": 17}}
    assert resp.headers["Retry-After"] == "17"


def test_no_retry_after_no_header(client):
    resp = client.get("/probe/no-retry")
    assert "retry_after" not in resp.json()["error"]
    assert "Retry-After" not in resp.headers


def test_401_carries_www_authenticate(client):
    resp = client.get("/probe/401")
    assert resp.headers["WWW-Authenticate"] == "Bearer"


def test_405_carries_allow(client):
    resp = client.post("/probe/typed")
    assert resp.status_code == 405
    assert resp.json()["error"]["code"] == "invalid_argument"
    assert "GET" in resp.headers["Allow"]


def test_unknown_path_under_v1_is_envelope_404(client):
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert "detail" not in body
    assert body["error"]["code"] == "not_found"


def test_validation_error_is_invalid_argument(client):
    resp = client.get("/probe/typed", params={"q": "abc"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_argument"


def test_unhandled_exception_is_internal_without_traceback(client):
    resp = client.get("/probe/boom")
    assert resp.status_code == 500
    assert resp.json() == {"error": {"code": "internal", "message": "internal error"}}
    assert "hidden secret traceback text" not in resp.text
    assert "Traceback" not in resp.text


def test_v1_base_path_answers(client):
    resp = client.get("/api/v1")
    assert resp.status_code == 200
    assert resp.json()["version"] == "v1"


def test_v0_events_is_marked_beta(client):
    resp = client.get("/api/v0/events", params={"channel": "C1"})
    assert resp.status_code == 200
    assert resp.json() == [{"incident_id": "C1", "type": "x"}]
    assert resp.headers[BETA_HEADER] == "true"
