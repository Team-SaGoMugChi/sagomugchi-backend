"""앱 → AI 서버 요청의 Firebase ID 토큰 확인.

서버는 OpenAI·CLOVA·Fish를 팀 키로 부른다. 주소만 알면 누구나 호출할 수 있으면 안 되므로,
앱은 요청마다 `Authorization: Bearer <Firebase ID 토큰>`을 붙이고 여기서 그 토큰이
이 Firebase 프로젝트가 발급한 유효한 토큰인지 확인한다.

- 확인은 Google 공개키로 서명·만료·발급 프로젝트를 검사한다. 네트워크는 공개키를 받을 때만 쓰고
  이후에는 캐시한다 — 그래서 서비스 계정에 추가 IAM 역할이 필요 없다.
- 토큰 폐기 여부(check_revoked)는 요청마다 Firebase를 한 번 더 부르므로 보지 않는다.
  ID 토큰은 1시간이면 만료된다.
- AUTH_REQUIRED=false면 확인을 건너뛴다(로컬 curl 테스트용). 기본은 true.
"""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from firebase_admin import auth as firebase_auth

from app.core.config import get_settings
from app.core.firestore_client import init_firebase_app

logger = logging.getLogger(__name__)

_UNAUTHORIZED = {"code": "unauthorized", "message": "로그인이 필요해요. 다시 로그인해 주세요."}


def _bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def verify_firebase_token(token: str) -> str:
    """유효한 토큰이면 uid를 돌려준다. 아니면 firebase_admin 예외를 그대로 올린다."""
    init_firebase_app()
    return firebase_auth.verify_id_token(token)["uid"]


def require_user(request: Request) -> str | None:
    """토큰이 없거나 틀리면 401. 확인을 끈 경우(AUTH_REQUIRED=false)에는 None."""
    if not get_settings().auth_required:
        return None
    token = _bearer_token(request)
    if token is None:
        raise HTTPException(status_code=401, detail=_UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"})
    try:
        return verify_firebase_token(token)
    except firebase_auth.CertificateFetchError as exc:
        # 공개키를 못 받은 건 사용자 잘못이 아니다 — 401이면 앱이 로그아웃을 유도할 수 있어 503으로 구분.
        logger.error("Firebase public key fetch failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={"code": "auth_unavailable", "message": "잠시 후 다시 시도해 주세요."},
        ) from exc
    except firebase_auth.InvalidIdTokenError as exc:
        # 형식이 틀린 토큰·만료(ExpiredIdTokenError)·다른 프로젝트 토큰이 모두 여기로 온다.
        logger.info("Rejected Firebase ID token: %s", type(exc).__name__)
        raise HTTPException(
            status_code=401, detail=_UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"}
        ) from exc
    except ValueError as exc:
        # 잘못된 토큰은 위의 InvalidIdTokenError로 온다. 그냥 ValueError는 서버 설정 문제
        # (예: 프로젝트 ID를 못 찾음)라서, 401로 숨기면 모든 사용자가 "로그인 필요"만 보게 된다.
        logger.error("Firebase token verification misconfigured: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={"code": "auth_unavailable", "message": "잠시 후 다시 시도해 주세요."},
        ) from exc


CurrentUid = Annotated[str | None, Depends(require_user)]


def ensure_same_user(token_uid: str | None, requested_uid: str) -> None:
    """요청에 적힌 user_id가 토큰 주인과 다르면 403.

    서버는 Admin SDK로 Firestore에 쓰므로 보안 규칙(users/{uid}는 본인만)이 적용되지 않는다.
    그래서 남의 user_id를 넣어 다른 사람 데이터를 덮어쓰지 못하게 여기서 직접 막는다.
    """
    if token_uid is not None and token_uid != requested_uid:
        raise HTTPException(
            status_code=403,
            detail={"code": "forbidden_user", "message": "다른 사용자의 데이터는 저장할 수 없어요."},
        )
