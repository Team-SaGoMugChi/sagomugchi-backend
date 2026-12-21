from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse

from app.core.auth import require_user
from app.models.video import VideoJobRequest, VideoJobStatus
from app.services.video_job import VideoJobManager, get_video_jobs

router = APIRouter(prefix="/video", tags=["video"])

# 작업 만들기·진행률은 로그인한 사용자만. 완성된 파일·썸네일·자막 GET은 토큰 없이 연다:
# 앱이 동영상 플레이어(VideoPlayerController.networkUrl)와 Dio().get으로 직접 불러 헤더를 붙일 수 없고,
# 외부 API를 부르지 않으며, 주소의 job_id가 uuid4(추측 불가)라 링크 자체가 열쇠 역할을 한다.
_signed_in = [Depends(require_user)]


@router.post("/jobs", response_model=VideoJobStatus, status_code=202, dependencies=_signed_in)
async def create_video_job(
    payload: VideoJobRequest,
    background: BackgroundTasks,
    jobs: VideoJobManager = Depends(get_video_jobs),
) -> VideoJobStatus:
    """Step3 영상 생성을 시작한다. 응답의 job_id로 상태를 폴링한다."""
    job_id = jobs.create()
    background.add_task(jobs.run, job_id, payload)
    return jobs.status(job_id)


@router.get("/jobs/{job_id}", response_model=VideoJobStatus, dependencies=_signed_in)
def get_video_job(
    job_id: str, jobs: VideoJobManager = Depends(get_video_jobs)
) -> VideoJobStatus:
    status = jobs.status(job_id)
    if status is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "job_not_found", "message": "영상 작업을 찾지 못했어요."},
        )
    return status


@router.get("/jobs/{job_id}/file")
def get_video_file(
    job_id: str, jobs: VideoJobManager = Depends(get_video_jobs)
) -> FileResponse:
    path = jobs.final_path(job_id)
    if path is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "video_not_ready", "message": "영상이 아직 준비되지 않았어요."},
        )
    return FileResponse(path, media_type="video/mp4", filename=f"{job_id}.mp4")


@router.get("/jobs/{job_id}/thumbnail")
def get_video_thumbnail(
    job_id: str, jobs: VideoJobManager = Depends(get_video_jobs)
) -> FileResponse:
    """대표 장면 가로(16:9) 썸네일 — 앱 홈 영상 카드에 쓴다."""
    path = jobs.thumbnail_path(job_id)
    if path is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "thumbnail_not_ready", "message": "썸네일이 아직 준비되지 않았어요."},
        )
    return FileResponse(path, media_type="image/jpeg", filename=f"{job_id}.jpg")


@router.get("/jobs/{job_id}/subtitles")
def get_video_subtitles(
    job_id: str, jobs: VideoJobManager = Depends(get_video_jobs)
) -> FileResponse:
    """완성 영상의 자막(WebVTT). 영상에 글자를 박지 않고 따로 준다 — 앱에서 켜고 끈다."""
    path = jobs.subtitles_path(job_id)
    if path is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "subtitles_not_ready", "message": "자막이 아직 준비되지 않았어요."},
        )
    return FileResponse(path, media_type="text/vtt; charset=utf-8", filename=f"{job_id}.vtt")
