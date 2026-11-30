"""코스 데이터 조회·저장. 공개 범위와 소유자 판단은 서비스에서 수행한다."""
from datetime import datetime
from sqlalchemy import delete, exists, func, or_
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.course import Course, CoursePlace, CourseLike, CourseBookmark, CourseComment, CourseCommentLike
from app.schemas.course import CourseWrite


async def get_course(db: AsyncSession, course_id: int, lock: bool = False) -> Course | None:
    stmt = select(Course).where(Course.id == course_id).execution_options(populate_existing=True)
    if lock:
        stmt = stmt.with_for_update()
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_courses(db: AsyncSession, user_id: int | None, scope: str, query: str, purpose: str, cursor: int | None) -> list[Course]:
    stmt = select(Course)
    if scope == "mine":
        stmt = stmt.where(Course.author_id == user_id)
    else:
        stmt = stmt.where(Course.status == "published")
    if scope == "saved":
        stmt = stmt.where(exists().where(CourseBookmark.course_id == Course.id, CourseBookmark.user_id == user_id))
    if query:
        pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(or_(Course.title.ilike(pattern, escape="\\"), Course.region.ilike(pattern, escape="\\")))
    if purpose:
        stmt = stmt.where(Course.purpose == purpose)
    if cursor:
        stmt = stmt.where(Course.id < cursor)
    return list((await db.scalars(stmt.order_by(Course.id.desc()).limit(21))).all())


async def metrics(db: AsyncSession, ids: list[int], user_id: int | None) -> dict[int, dict]:
    result = {i: {"like_count": 0, "comment_count": 0, "is_liked": False, "is_saved": False} for i in ids}
    for model, key in ((CourseLike, "like_count"), (CourseComment, "comment_count")):
        rows = await db.execute(select(model.course_id, func.count()).where(model.course_id.in_(ids)).group_by(model.course_id))
        for course_id, count in rows:
            result[course_id][key] = count
    if user_id:
        for model, key in ((CourseLike, "is_liked"), (CourseBookmark, "is_saved")):
            for course_id in (await db.scalars(select(model.course_id).where(model.course_id.in_(ids), model.user_id == user_id))).all():
                result[course_id][key] = True
    return result


async def save_course(db: AsyncSession, course: Course | None, user_id: int, body: CourseWrite, cover_reference: str | None = None, place_photos: dict[str, str | None] | None = None) -> Course:
    values = body.model_dump(exclude={"places", "revision"})
    values.pop("cover_image", None)
    if "cover_image" in body.model_fields_set:
        values["cover_image"] = cover_reference
    if course is None:
        course = Course(author_id=user_id, **values)
        db.add(course)
        await db.flush()
    else:
        for key, value in values.items():
            setattr(course, key, value)
        course.revision += 1
        await db.execute(delete(CoursePlace).where(CoursePlace.course_id == course.id))
    course.updated_at = datetime.utcnow()
    if course.status == "published" and course.published_at is None:
        course.published_at = datetime.utcnow()
    db.add_all([CoursePlace(course_id=course.id, position=i, **place.model_dump(exclude={"photo"}), photo=(place_photos or {}).get(place.provider_id)) for i, place in enumerate(body.places)])
    await db.flush()
    return course


async def delete_course(db: AsyncSession, course_id: int) -> None:
    await db.execute(delete(Course).where(Course.id == course_id))


async def set_reaction(db: AsyncSession, course_id: int, user_id: int, kind: str, enabled: bool) -> None:
    model = CourseLike if kind == "like" else CourseBookmark
    clause = (model.course_id == course_id, model.user_id == user_id)
    if not enabled:
        await db.execute(delete(model).where(*clause))
    elif not (await db.scalars(select(model).where(*clause))).first():
        db.add(model(course_id=course_id, user_id=user_id))


async def get_comment(db: AsyncSession, course_id: int, comment_id: int) -> CourseComment | None:
    return (await db.scalars(select(CourseComment).where(CourseComment.course_id == course_id, CourseComment.id == comment_id))).first()


async def comments(db: AsyncSession, course_id: int, cursor: int | None) -> tuple[list[CourseComment], int, int | None]:
    clause = [CourseComment.course_id == course_id, CourseComment.parent_id.is_(None)]
    if cursor:
        clause.append(CourseComment.id < cursor)
    roots = list((await db.scalars(select(CourseComment).where(*clause).order_by(CourseComment.id.desc()).limit(21))).all())
    next_id = roots[19].id if len(roots) > 20 else None
    roots = roots[:20]
    replies = list((await db.scalars(select(CourseComment).where(CourseComment.course_id == course_id, CourseComment.parent_id.in_([c.id for c in roots])).order_by(CourseComment.id))).all())
    total = await db.scalar(select(func.count()).select_from(CourseComment).where(CourseComment.course_id == course_id))
    return roots + replies, total or 0, next_id


async def comment_metrics(db: AsyncSession, ids: list[int], user_id: int | None) -> tuple[dict[int, int], set[int]]:
    counts = dict((await db.execute(select(CourseCommentLike.comment_id, func.count()).where(CourseCommentLike.comment_id.in_(ids)).group_by(CourseCommentLike.comment_id))).all())
    liked = set((await db.scalars(select(CourseCommentLike.comment_id).where(CourseCommentLike.comment_id.in_(ids), CourseCommentLike.user_id == user_id))).all()) if user_id else set()
    return counts, liked


async def add_comment(db: AsyncSession, course_id: int, user_id: int, content: str, parent_id: int | None) -> CourseComment:
    comment = CourseComment(course_id=course_id, user_id=user_id, content=content, parent_id=parent_id)
    db.add(comment)
    await db.flush()
    return comment


async def change_comment(db: AsyncSession, comment: CourseComment, content: str | None) -> None:
    if content is None:
        await db.execute(delete(CourseComment).where(CourseComment.id == comment.id))
    else:
        comment.content = content
        comment.updated_at = datetime.utcnow()


async def like_comment(db: AsyncSession, comment_id: int, user_id: int, enabled: bool) -> None:
    clause = (CourseCommentLike.comment_id == comment_id, CourseCommentLike.user_id == user_id)
    if not enabled:
        await db.execute(delete(CourseCommentLike).where(*clause))
    elif not (await db.scalars(select(CourseCommentLike).where(*clause))).first():
        db.add(CourseCommentLike(comment_id=comment_id, user_id=user_id))
