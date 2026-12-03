"""질문 묶음 공개 범위, 참여 및 명시적 답변 공유."""
import hashlib
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.choice_categories import category_label
from app.core.exceptions import InvalidRequestException, NotFoundException, UnauthorizedException, ForbiddenException
from app.models.survey import Survey, SurveyResponse, new_token
from app.repositories import survey_repo as repo
from app.schemas.survey import SurveyCreate, SurveyDetail, SurveyItem, SurveyList


def participant(user_id: int | None, guest: str) -> str:
    return f"user:{user_id}" if user_id else "guest:" + hashlib.sha256(guest.encode()).hexdigest()


def item(survey: Survey, count: int, user_id: int | None) -> SurveyItem:
    return SurveyItem(slug=survey.slug, category=survey.category, category_label=category_label(survey.category), title=survey.title, description=survey.description, visibility=survey.visibility, question_count=len(survey.questions), participant_count=count, is_demo=survey.is_demo, is_author=user_id is not None and survey.author_id == user_id, created_at=survey.created_at)


async def require(slug: str, db: AsyncSession, *, lock: bool = False) -> Survey:
    survey = await repo.find(slug, db, lock=lock)
    if survey is None:
        raise NotFoundException("질문 묶음을 찾을 수 없습니다.")
    return survey


async def listing(db: AsyncSession, category: str, search: str, scope: str, user_id: int | None, guest: str, offset: int, sort: str) -> SurveyList:
    if scope == "created" and user_id is None:
        raise UnauthorizedException()
    rows = await repo.listing(db, category, search, scope, user_id, participant(user_id, guest), offset, sort)
    return SurveyList(items=[item(s, n, user_id) for s, n in rows[:15]], next_offset=offset + 15 if len(rows) > 15 else None)


async def detail(slug: str, user_id: int | None, guest: str, db: AsyncSession, compare: str | None = None) -> SurveyDetail:
    survey = await require(slug, db)
    mine = await repo.response(survey.id, participant(user_id, guest), db)
    total = await repo.count(survey.id, db)
    summary = item(survey, total, user_id)
    results = None
    friend_answers = None
    if mine or summary.is_author:
        results = [[0 for _ in q["options"]] for q in survey.questions]
        for response in await repo.responses(survey.id, db):
            for i, answer in enumerate(response.answers):
                results[i][answer] += 1
    if compare:
        friend = await repo.shared(survey.id, compare, db)
        if friend is None:
            raise NotFoundException("비교 링크가 없거나 답변 공유가 해제되었습니다.")
        if mine:
            friend_answers = friend.answers
    return SurveyDetail(**summary.model_dump(), questions=survey.questions, my_answers=mine.answers if mine else None, share_token=mine.share_token if mine else None, results=results, friend_answers=friend_answers)


async def create(body: SurveyCreate, user_id: int, guest: str, db: AsyncSession) -> SurveyDetail:
    survey = Survey(**body.model_dump(), author_id=user_id, is_demo=False)
    await repo.save(survey, db)
    return await detail(survey.slug, user_id, guest, db)


async def remove(slug: str, user_id: int, db: AsyncSession) -> None:
    survey = await require(slug, db, lock=True)
    if survey.author_id != user_id:
        raise ForbiddenException("작성자만 질문을 삭제할 수 있습니다.")
    await repo.remove(survey, db)


async def answer(slug: str, answers: list[int], user_id: int | None, guest: str, db: AsyncSession) -> SurveyDetail:
    survey = await require(slug, db, lock=True)
    if len(answers) != len(survey.questions) or any(a >= len(q["options"]) for a, q in zip(answers, survey.questions)):
        raise InvalidRequestException("모든 문항에 유효한 선택지를 골라 주세요.")
    key = participant(user_id, guest)
    response = await repo.response(survey.id, key, db)
    if response is None:
        response = SurveyResponse(survey_id=survey.id, participant_key=key, user_id=user_id, answers=answers)
    else:
        response.answers = answers
        # 답변 수정 후에는 이전 공유 링크를 폐기한다.
        response.share_token = None
    await repo.save(response, db)
    return await detail(slug, user_id, guest, db)


async def share(slug: str, enabled: bool, user_id: int | None, guest: str, db: AsyncSession) -> SurveyDetail:
    survey = await require(slug, db, lock=True)
    response = await repo.response(survey.id, participant(user_id, guest), db)
    if response is None:
        raise InvalidRequestException("먼저 질문에 참여해 주세요.")
    response.share_token = (response.share_token or new_token()) if enabled else None
    await repo.save(response, db)
    return await detail(slug, user_id, guest, db)


async def migrate(user_id: int, guest: str, db: AsyncSession) -> int:
    """게스트 참여를 계정으로 옮기되 기존 계정 답변을 우선한다."""
    guest_key = participant(None, guest)
    user_key = participant(user_id, guest)
    migrated = 0
    for candidate in await repo.guest_responses(guest_key, db):
        await repo.lock_survey(candidate.survey_id, db)
        current = await repo.response(candidate.survey_id, guest_key, db)
        if current is None:
            continue
        existing = await repo.response(candidate.survey_id, user_key, db)
        if existing:
            await repo.remove_response(current.id, db)
        else:
            current.participant_key = user_key
            current.user_id = user_id
            migrated += 1
    await repo.commit(db)
    return migrated
