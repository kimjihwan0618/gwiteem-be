"""속마음 묶음 조회 및 응답 저장."""
from sqlalchemy import func, delete
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.survey import Survey, SurveyResponse


async def find(slug: str, db: AsyncSession, *, lock: bool = False) -> Survey | None:
    stmt = select(Survey).where(Survey.slug == slug)
    if lock:
        stmt = stmt.with_for_update()
    return (await db.execute(stmt)).scalar_one_or_none()


async def response(survey_id: int, key: str, db: AsyncSession) -> SurveyResponse | None:
    return (await db.execute(select(SurveyResponse).where(SurveyResponse.survey_id == survey_id, SurveyResponse.participant_key == key))).scalar_one_or_none()


async def shared(survey_id: int, token: str, db: AsyncSession) -> SurveyResponse | None:
    return (await db.execute(select(SurveyResponse).where(SurveyResponse.survey_id == survey_id, SurveyResponse.share_token == token))).scalar_one_or_none()


async def responses(survey_id: int, db: AsyncSession) -> list[SurveyResponse]:
    return list((await db.scalars(select(SurveyResponse).where(SurveyResponse.survey_id == survey_id))).all())


async def count(survey_id: int, db: AsyncSession) -> int:
    return (await db.scalar(select(func.count()).select_from(SurveyResponse).where(SurveyResponse.survey_id == survey_id))) or 0


async def listing(db: AsyncSession, category: str, search: str, scope: str, user_id: int | None, key: str, offset: int, sort: str) -> list[tuple[Survey, int]]:
    total = select(func.count(SurveyResponse.id)).where(SurveyResponse.survey_id == Survey.id).correlate(Survey).scalar_subquery()
    stmt = select(Survey, total)
    if scope == "created":
        stmt = stmt.where(Survey.author_id == user_id)
    elif scope == "participated":
        stmt = stmt.where(select(SurveyResponse.id).where(SurveyResponse.survey_id == Survey.id, SurveyResponse.participant_key == key).exists())
    else:
        stmt = stmt.where(Survey.visibility == "public")
    if category:
        stmt = stmt.where(Survey.category == category)
    if search:
        stmt = stmt.where(Survey.title.icontains(search, autoescape=True))
    if sort == "popular":
        stmt = stmt.order_by(total.desc())
    return list((await db.execute(stmt.order_by(Survey.created_at.desc(), Survey.id.desc()).offset(offset).limit(16))).all())


async def save(item: Survey | SurveyResponse, db: AsyncSession) -> None:
    db.add(item)
    await db.commit()
    await db.refresh(item)


async def guest_responses(key: str, db: AsyncSession) -> list[SurveyResponse]:
    return list((await db.scalars(select(SurveyResponse).where(SurveyResponse.participant_key == key).order_by(SurveyResponse.survey_id))).all())


async def lock_survey(survey_id: int, db: AsyncSession) -> None:
    await db.execute(select(Survey.id).where(Survey.id == survey_id).with_for_update())


async def remove_response(response_id: int, db: AsyncSession) -> None:
    await db.execute(delete(SurveyResponse).where(SurveyResponse.id == response_id))


async def commit(db: AsyncSession) -> None:
    await db.commit()


async def remove(survey: Survey, db: AsyncSession) -> None:
    await db.execute(delete(SurveyResponse).where(SurveyResponse.survey_id == survey.id))
    await db.delete(survey)
    await db.commit()
