"""코스 공개 범위, 소유권, 수정 충돌과 게시글 참여 규칙."""
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.exceptions import NotFoundException, ForbiddenException, UnauthorizedException, ConflictException, InvalidRequestException
from app.models.course import Course
from app.external import course_photo_client as photos
from app.repositories import course_repo as repo
from app.schemas.common import CursorPage
from app.schemas.course import CourseWrite, CourseView, PlaceView, CommentWrite, CommentView, CommentPage


async def visible(db: AsyncSession, course_id: int, user_id: int | None, lock: bool = False, published: bool = False) -> Course:
    course = await repo.get_course(db, course_id, lock)
    if course is None or (course.status != "published" and course.author_id != user_id):
        raise NotFoundException("코스를 찾을 수 없습니다.")
    if published and course.status != "published":
        raise InvalidRequestException("공개한 코스에서만 이용할 수 있습니다.")
    return course


async def views(db: AsyncSession, courses: list[Course], user_id: int | None) -> list[CourseView]:
    counters = await repo.metrics(db, [c.id for c in courses], user_id)
    return [CourseView(
        id=c.id, has_photo=bool(c.cover_image or any(p.photo for p in c.places)), title=c.title, description=c.description, region=c.region, purpose=c.purpose,
        duration_minutes=c.duration_minutes, budget=c.budget, status=c.status, revision=c.revision,
        author_name=c.author.nickname, is_mine=c.author_id == user_id, created_at=c.created_at,
        updated_at=c.updated_at, places=[PlaceView(**{k: getattr(p, k) for k in PlaceView.model_fields if k != "has_photo"}, has_photo=bool(p.photo)) for p in c.places],
        **counters[c.id],
    ) for c in courses]


async def listing(db: AsyncSession, user_id: int | None, scope: str, query: str, purpose: str, cursor: int | None) -> CursorPage[CourseView]:
    if scope != "all" and user_id is None:
        raise UnauthorizedException()
    rows = await repo.list_courses(db, user_id, scope, query, purpose, cursor)
    return CursorPage(items=await views(db, rows[:20], user_id), next_cursor=str(rows[19].id) if len(rows) > 20 else None)


async def detail(db: AsyncSession, course_id: int, user_id: int | None) -> CourseView:
    return (await views(db, [await visible(db, course_id, user_id)], user_id))[0]


async def save(db: AsyncSession, body: CourseWrite, user_id: int, course_id: int | None = None) -> int:
    course = await visible(db, course_id, user_id, lock=True) if course_id else None
    if course is not None:
        if course.author_id != user_id:
            raise ForbiddenException("작성자만 코스를 수정할 수 있습니다.")
        if body.revision != course.revision:
            raise ConflictException("다른 화면에서 코스가 변경되었습니다. 새로고침 후 다시 수정해 주세요.")
    previous = course.cover_image if course else None
    uploaded = None
    new_photos: list[str] = []
    previous_places = {p.provider_id: p.photo for p in course.places} if course else {}
    place_photos: dict[str, str | None] = {}
    try:
        if body.cover_image is not None:
            uploaded = await photos.upload(body.cover_image, user_id)
        for place in body.places:
            reference = previous_places.get(place.provider_id)
            if "photo" in place.model_fields_set:
                reference = await photos.upload(place.photo, user_id) if place.photo else None
                if reference:
                    new_photos.append(reference)
            place_photos[place.provider_id] = reference
        saved = await repo.save_course(db, course, user_id, body, cover_reference=uploaded, place_photos=place_photos)
        result = saved.id
        await db.commit()
    except Exception:
        await db.rollback()
        await photos.discard(uploaded)
        for reference in new_photos:
            await photos.discard(reference)
        raise
    if "cover_image" in body.model_fields_set and previous != uploaded:
        await photos.discard(previous)
    for reference in set(previous_places.values()) - set(place_photos.values()):
        await photos.discard(reference)
    return result


async def remove(db: AsyncSession, course_id: int, user_id: int) -> None:
    course = await visible(db, course_id, user_id, lock=True)
    if course.author_id != user_id:
        raise ForbiddenException("작성자만 코스를 삭제할 수 있습니다.")
    previous = [course.cover_image, *[p.photo for p in course.places]]
    await repo.delete_course(db, course_id)
    await db.commit()
    for reference in previous:
        await photos.discard(reference)


async def react(db: AsyncSession, course_id: int, user_id: int, kind: str, enabled: bool) -> None:
    await visible(db, course_id, user_id, lock=True, published=True)
    await repo.set_reaction(db, course_id, user_id, kind, enabled)
    await db.commit()


async def comments(db: AsyncSession, course_id: int, user_id: int | None, cursor: int | None) -> CommentPage:
    await visible(db, course_id, user_id, published=True)
    rows, total, next_id = await repo.comments(db, course_id, cursor)
    counts, liked = await repo.comment_metrics(db, [c.id for c in rows], user_id)
    return CommentPage(items=[CommentView(
        id=c.id, parent_id=c.parent_id, author_name=c.author.nickname, avatar_url=c.author.profile_image_url, is_mine=c.user_id == user_id,
        content=c.content, created_at=c.created_at, updated_at=c.updated_at,
        like_count=counts.get(c.id, 0), is_liked=c.id in liked,
    ) for c in rows], total_count=total, next_cursor=str(next_id) if next_id else None)


async def add_comment(db: AsyncSession, course_id: int, user_id: int, body: CommentWrite) -> int:
    await visible(db, course_id, user_id, lock=True, published=True)
    if body.parent_id:
        parent = await repo.get_comment(db, course_id, body.parent_id)
        if parent is None:
            raise NotFoundException("원댓글을 찾을 수 없습니다.")
        if parent.parent_id is not None:
            raise InvalidRequestException("답글에는 다시 답글을 달 수 없습니다.")
    row = await repo.add_comment(db, course_id, user_id, body.content, body.parent_id)
    result = row.id
    await db.commit()
    return result


async def change_comment(db: AsyncSession, course_id: int, comment_id: int, user_id: int, content: str | None, like: bool | None = None) -> None:
    await visible(db, course_id, user_id, lock=True, published=True)
    comment = await repo.get_comment(db, course_id, comment_id)
    if comment is None:
        raise NotFoundException("댓글을 찾을 수 없습니다.")
    if like is None:
        if comment.user_id != user_id:
            raise ForbiddenException("작성자만 댓글을 변경할 수 있습니다.")
        await repo.change_comment(db, comment, content)
    else:
        await repo.like_comment(db, comment_id, user_id, like)
    await db.commit()

async def photo(db: AsyncSession, course_id: int, user_id: int | None, position: int | None = None) -> bytes:
    import base64
    course = await visible(db, course_id, user_id)
    if position is None:
        reference = next((p.photo for p in course.places if p.photo), None) or course.cover_image
    else:
        reference = next((p.photo for p in course.places if p.position == position), None)
    if not reference:
        raise NotFoundException("사진이 없습니다.")
    if reference.startswith("s3:"):
        return await photos.read(reference)
    return base64.b64decode(reference.split(",", 1)[1])
