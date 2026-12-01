from fastapi import APIRouter, Depends

from app.core.auth import require_user
from app.api.routes import (
    tts,
    baseline,
    counsel,
    diary_handoff,
    diary_interview,
    face,
    health,
    step2,
    stt,
    text_emotion,
    video,
    voice,
)

# Firebase ID 토큰 확인(app/core/auth.py). 외부 API 비용이 드는 요청을 로그인한 앱 사용자로 제한한다.
_signed_in = [Depends(require_user)]

api_router = APIRouter()
# 서버 감시(UptimeRobot 등)가 토큰 없이 확인하므로 열어 둔다.
api_router.include_router(health.router)
api_router.include_router(voice.router, dependencies=_signed_in)
api_router.include_router(face.router, dependencies=_signed_in)
api_router.include_router(baseline.router, dependencies=_signed_in)
api_router.include_router(diary_interview.router, dependencies=_signed_in)
api_router.include_router(diary_handoff.router, dependencies=_signed_in)
api_router.include_router(step2.router, dependencies=_signed_in)
api_router.include_router(counsel.router, dependencies=_signed_in)
api_router.include_router(stt.router, dependencies=_signed_in)

api_router.include_router(text_emotion.router, dependencies=_signed_in)
# 영상은 라우트별로 건다 — 파일·썸네일·자막은 앱이 동영상 플레이어로 직접 불러서 토큰을 붙일 수 없다
# (app/api/routes/video.py 참고).
api_router.include_router(video.router)

api_router.include_router(tts.router, dependencies=_signed_in)
