"""Firebase ID 토큰 확인(app/core/auth.py) 테스트.

실제 Firebase에 접속하지 않도록 verify_firebase_token을 가짜로 바꾼다.
"good-token"만 uid "user-a"로 통과시키고, 나머지는 firebase_admin이 실제로 던지는 예외를 낸다.
"""

import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth

from app.core import auth
from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def _fake_verify(token: str) -> str:
    if token == "good-token":
        return "user-a"
    if token == "expired-token":
        raise firebase_auth.ExpiredIdTokenError("Token expired", cause=None)
    if token == "no-network":
        raise firebase_auth.CertificateFetchError("cannot fetch keys", cause=None)
    if token == "misconfigured":
        raise ValueError("Failed to ascertain project ID from the credential or the environment.")
    raise firebase_auth.InvalidIdTokenError("bad token")


@pytest.fixture(autouse=True)
def auth_on(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(auth, "verify_firebase_token", _fake_verify)
    yield
    get_settings.cache_clear()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_is_open_without_token():
    assert client.get("/health").status_code == 200


def test_protected_api_rejects_missing_token():
    response = client.get("/video/jobs/unknown")
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["good-token", "Basic good-token", "Bearer ", "Bearer"])
def test_rejects_header_that_is_not_bearer(header):
    response = client.get("/video/jobs/unknown", headers={"Authorization": header})
    assert response.status_code == 401


@pytest.mark.parametrize("token", ["wrong-token", "expired-token"])
def test_rejects_invalid_or_expired_token(token):
    response = client.get("/video/jobs/unknown", headers=_bearer(token))
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"


@pytest.mark.parametrize("token", ["no-network", "misconfigured"])
def test_server_side_failure_is_503_not_401(token):
    # 공개키를 못 받았거나 서버 설정이 틀린 건 사용자 잘못이 아니다.
    # 401로 숨기면 모든 사용자가 "로그인 필요"만 보고 원인을 못 찾으므로 503으로 구분한다.
    response = client.get("/video/jobs/unknown", headers=_bearer(token))
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "auth_unavailable"


def test_valid_token_reaches_the_endpoint():
    # 인증을 통과하면 엔드포인트 자체의 응답(없는 작업 → 404)이 나온다.
    response = client.get("/video/jobs/unknown", headers=_bearer("good-token"))
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "job_not_found"


# 토큰 없이 여는 것으로 정한 경로. 여기 없는 API는 전부 토큰이 있어야 한다.
OPEN_ROUTES = {
    ("GET", "/health"),
    ("GET", "/video/jobs/{job_id}/file"),
    ("GET", "/video/jobs/{job_id}/thumbnail"),
    ("GET", "/video/jobs/{job_id}/subtitles"),
}
_DOC_PATHS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}
API_ROUTES = sorted(
    (method, route.path)
    for route in app.routes
    if getattr(route, "methods", None) and route.path not in _DOC_PATHS
    for method in route.methods - {"HEAD", "OPTIONS"}
)


def test_route_list_is_not_empty():
    assert len(API_ROUTES) >= 19


@pytest.mark.parametrize("method, path", [r for r in API_ROUTES if r not in OPEN_ROUTES])
def test_every_other_route_requires_token(method, path):
    # 앱의 라우트를 전부 훑는다 — 새 API를 추가하면서 인증을 빠뜨리면 여기서 걸린다.
    # 본문 검사(422)보다 인증(401)이 먼저여야 한다 — 토큰 없이는 아무것도 처리하지 않는다.
    response = client.request(method, path.replace("{job_id}", "unknown"))
    assert response.status_code == 401, f"{method} {path}"


@pytest.mark.parametrize("suffix", ["file", "thumbnail", "subtitles"])
def test_video_files_stay_open_for_the_player(suffix):
    # 동영상 플레이어는 헤더를 못 붙인다. 토큰 없이도 401이 아니라 "아직 없음"(404)이어야 한다.
    assert client.get(f"/video/jobs/unknown/{suffix}").status_code == 404


def test_baseline_rejects_other_users_id(monkeypatch):
    called = []
    monkeypatch.setattr(
        "app.api.routes.baseline.build_baseline_profile", lambda **kwargs: called.append(kwargs)
    )
    response = client.post(
        "/baseline",
        headers=_bearer("good-token"),
        data={"user_id": "user-b"},
        files={"voice_file": ("voice.wav", b"RIFF", "audio/wav")},
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "forbidden_user"
    assert called == []  # 분석·저장 전에 막혔다


def test_auth_can_be_disabled_for_local_testing(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    response = client.get("/video/jobs/unknown")
    assert response.status_code == 404
