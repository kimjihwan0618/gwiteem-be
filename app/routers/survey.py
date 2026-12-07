"""질문 묶음 API. 링크 공개 항목은 추측할 수 없는 주소로만 접근한다."""
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.deps import get_current_user, get_optional_user, get_guest_session_id, get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.survey import SurveyCreate, SurveyAnswer, ShareSetting, SurveyDetail, SurveyList, SurveyEnvelope, SurveyMigration
from app.services import survey_service as service

from app.schemas.survey_ai import SurveyDraftRequest, SurveyDraftResponse
from app.services import survey_ai_service

router = APIRouter(prefix="/surveys", tags=["surveys"])


@router.post("/ai-draft", response_model=SurveyDraftResponse)
async def ai_draft(body: SurveyDraftRequest, user: User = Depends(get_current_user)) -> SurveyDraftResponse:
    return SurveyDraftResponse(data=await survey_ai_service.generate(body, user.id), message="초안을 만들었어요. 내용을 확인해 주세요.")


@router.delete("/{slug}", response_model=ApiResponse[None])
async def remove(slug: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> ApiResponse[None]:
    await service.remove(slug, user.id, db)
    return ApiResponse(data=None, message="질문을 삭제했어요.")


@router.get("", response_model=ApiResponse[SurveyList])
async def listing(category: str = Query("", max_length=20), q: str = Query("", max_length=200), scope: Literal["all", "created", "participated"] = "all", sort: Literal["latest", "popular"] = "latest", offset: int = Query(0, ge=0, le=100000), user: User | None = Depends(get_optional_user), guest: str = Depends(get_guest_session_id), db: AsyncSession = Depends(get_db)) -> ApiResponse[SurveyList]:
    return ApiResponse(data=await service.listing(db, category, q, scope, user.id if user else None, guest, offset, sort))


@router.post("", response_model=SurveyEnvelope, status_code=201)
async def create(body: SurveyCreate, user: User = Depends(get_current_user), guest: str = Depends(get_guest_session_id), db: AsyncSession = Depends(get_db)) -> SurveyEnvelope:
    return SurveyEnvelope(data=await service.create(body, user.id, guest, db), message="질문 묶음을 게시했어요.")


@router.post("/migrate", response_model=ApiResponse[SurveyMigration])
async def migrate(user: User = Depends(get_current_user), guest: str = Depends(get_guest_session_id), db: AsyncSession = Depends(get_db)) -> ApiResponse[SurveyMigration]:
    return ApiResponse(data=SurveyMigration(migrated_count=await service.migrate(user.id, guest, db)))


@router.get("/{slug}", response_model=ApiResponse[SurveyDetail])
async def detail(slug: str, compare: str | None = Query(None, max_length=48), user: User | None = Depends(get_optional_user), guest: str = Depends(get_guest_session_id), db: AsyncSession = Depends(get_db)) -> ApiResponse[SurveyDetail]:
    return ApiResponse(data=await service.detail(slug, user.id if user else None, guest, db, compare))


@router.post("/{slug}/responses", response_model=SurveyEnvelope)
async def answer(slug: str, body: SurveyAnswer, user: User | None = Depends(get_optional_user), guest: str = Depends(get_guest_session_id), db: AsyncSession = Depends(get_db)) -> SurveyEnvelope:
    return SurveyEnvelope(data=await service.answer(slug, body.answers, user.id if user else None, guest, db), message="속마음을 남겼어요.")


@router.post("/{slug}/share", response_model=SurveyEnvelope)
async def share(slug: str, body: ShareSetting, user: User | None = Depends(get_optional_user), guest: str = Depends(get_guest_session_id), db: AsyncSession = Depends(get_db)) -> SurveyEnvelope:
    return SurveyEnvelope(data=await service.share(slug, body.enabled, user.id if user else None, guest, db), message="답변 공유 설정을 변경했어요.")
