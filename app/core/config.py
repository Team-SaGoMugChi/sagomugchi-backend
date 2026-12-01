from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    app_name: str = "Oddo AI Server"
    allowed_origins: list[str] = ["*"]

    # 앱 요청의 Firebase ID 토큰 확인(app/core/auth.py). 기본은 켜짐 — 설정을 빠뜨려도
    # 서버가 열린 채로 배포되지 않게 한다. 로컬에서 curl로 테스트할 때만 false.
    auth_required: bool = True

    # Firestore 쓰기(Firebase Admin SDK)용 서비스 계정 키 경로.
    # Firebase 콘솔 > 프로젝트 설정 > 서비스 계정 > 새 비공개 키 생성 (README.md 참고)
    google_application_credentials: str | None = None

    # KOTE model is pinned in app/services/kote_emotion.py.
    kote_cache_dir: str = ".cache/kote"
    kote_local_files_only: bool = False
    kote_device: Literal["cpu", "cuda"] = "cpu"
    kote_threshold: float = Field(default=0.4, gt=0, le=1)

    # 표정 AU 추출용 MediaPipe 모델. 없으면 첫 사용 때 받아온다 (app/services/face_au.py).
    face_landmarker_model_path: str = ".cache/mediapipe/face_landmarker.task"

    # 일기 말하기·정리, 상담 대화·리포트용 LLM. .env의 LLM_MODEL이 있으면 그 값이 우선한다.
    # gpt-4o·gpt-4o-mini는 2027-01-14 종료 — OpenAI 권장 대체인 gpt-6-luna를 쓴다.
    llm_api_key: str | None = None
    llm_model: str = "gpt-6-luna"
    # 추론형 모델의 생각 단계. none이면 추론 토큰 0으로 응답 속도가 gpt-4o-mini와 같다
    # (2026-11-05 일기 1편 실측). medium(OpenAI 기본값)은 응답이 2~3배 느려진다.
    llm_reasoning_effort: Literal["none", "low", "medium", "high", "xhigh"] = "none"

    # 상담 맥락(baseline 신호·일기 요약 등)이 앱에서 안 넘어올 때 더미로 채울지.
    # 실제 사용자에게 예시 감정·주제가 섞이지 않도록 기본은 false다. UI 흐름만
    # 개발할 때 COUNSEL_DUMMY_CONTEXT=true를 명시해 켠다.
    counsel_dummy_context: bool = False
    # 위기 판정 2단계(app/services/counsel_risk_judge.py). 규칙이 CRISIS가 아니라고 본
    # 발화만 LLM이 한 번 더 본다. 켜면 상담 한 턴에 짧은 LLM 호출이 하나 늘어난다.
    counsel_llm_judge: bool = False
    counsel_judge_model: str = "gpt-6-luna"
    counsel_judge_timeout_sec: float = Field(default=5.0, gt=0)

    # Naver CLOVA Speech(STT). 도메인 하나에 Invoke URL과 Secret Key 두 값이 나오므로
    # 기존 naver_clova_api_key 한 칸으로는 담을 수 없어 둘로 나눴다.
    # Secret Key는 서버에만 둔다 — 앱에 넣으면 APK에서 추출돼 과금 남용이 가능하다.
    clova_speech_invoke_url: str | None = None
    clova_speech_secret: str | None = None
    clova_speech_timeout_sec: float = 60.0

    # CLOVA Voice credentials remain on the server.
    clova_voice_client_id: str | None = None
    clova_voice_client_secret: str | None = None

    # 탄카츄 목소리(/tts). 키가 있으면 Fish Audio로 읽는다(말투별 목소리는 app/api/routes/tts.py).
    # 영상 나레이션과 같은 FISH_API_KEY를 쓴다. s2.1-pro-free는 무료지만 보장·기한이 불확실하다.
    fish_api_key: str | None = None
    tts_fish_model: str = "s2.1-pro-free"


@lru_cache
def get_settings() -> Settings:
    return Settings()
