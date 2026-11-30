"""발걸음 게시글 API. 읽기는 공개, 쓰기는 회원 인증 필수."""
from typing import Literal
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.deps import get_current_user, get_optional_user, get_db
from app.models.user import User
from app.schemas.common import ApiResponse, CursorPage
from app.schemas.course import CourseWrite, CourseView, CommentWrite, CommentPage, MutationResponse, MutationResult
from app.services import course_service as service

router = APIRouter(prefix="/courses", tags=["courses"])


def result(item_id: int, message: str) -> MutationResponse:
    return MutationResponse(data=MutationResult(id=item_id), message=message)


@router.get("", response_model=ApiResponse[CursorPage[CourseView]])
async def listing(q: str = Query("", max_length=100), purpose: str = Query("", max_length=20), scope: Literal["all", "mine", "saved"] = "all", cursor: int | None = Query(None, ge=1), user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)) -> ApiResponse[CursorPage[CourseView]]:
    return ApiResponse(data=await service.listing(db, user.id if user else None, scope, q.strip(), purpose, cursor))


@router.post("", response_model=MutationResponse, status_code=201)
async def create(body: CourseWrite, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    return result(await service.save(db, body, user.id), "코스를 임시 저장했습니다." if body.status == "draft" else "코스를 공개했습니다.")


@router.get("/{course_id}", response_model=ApiResponse[CourseView])
async def detail(course_id: int, user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)) -> ApiResponse[CourseView]:
    return ApiResponse(data=await service.detail(db, course_id, user.id if user else None))


@router.put("/{course_id}", response_model=MutationResponse)
async def update(course_id: int, body: CourseWrite, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    return result(await service.save(db, body, user.id, course_id), "코스를 저장했습니다.")


@router.delete("/{course_id}", response_model=MutationResponse)
async def remove(course_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.remove(db, course_id, user.id)
    return result(course_id, "코스를 삭제했습니다.")


@router.put("/{course_id}/reactions/{kind}", response_model=MutationResponse)
async def react(course_id: int, kind: Literal["like", "bookmark"], user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.react(db, course_id, user.id, kind, True)
    return result(course_id, "좋아요를 남겼습니다." if kind == "like" else "코스를 저장했습니다.")


@router.delete("/{course_id}/reactions/{kind}", response_model=MutationResponse)
async def unreact(course_id: int, kind: Literal["like", "bookmark"], user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.react(db, course_id, user.id, kind, False)
    return result(course_id, "좋아요를 취소했습니다." if kind == "like" else "저장을 취소했습니다.")


@router.get("/{course_id}/comments", response_model=ApiResponse[CommentPage])
async def comments(course_id: int, cursor: int | None = Query(None, ge=1), user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)) -> ApiResponse[CommentPage]:
    return ApiResponse(data=await service.comments(db, course_id, user.id if user else None, cursor))


@router.post("/{course_id}/comments", response_model=MutationResponse, status_code=201)
async def add_comment(course_id: int, body: CommentWrite, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    return result(await service.add_comment(db, course_id, user.id, body), "답글을 등록했습니다." if body.parent_id else "댓글을 등록했습니다.")


@router.patch("/{course_id}/comments/{comment_id}", response_model=MutationResponse)
async def edit_comment(course_id: int, comment_id: int, body: CommentWrite, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.change_comment(db, course_id, comment_id, user.id, body.content)
    return result(comment_id, "댓글을 수정했습니다.")


@router.delete("/{course_id}/comments/{comment_id}", response_model=MutationResponse)
async def delete_comment(course_id: int, comment_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.change_comment(db, course_id, comment_id, user.id, None)
    return result(comment_id, "댓글을 삭제했습니다.")


@router.put("/{course_id}/comments/{comment_id}/like", response_model=MutationResponse)
async def like_comment(course_id: int, comment_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.change_comment(db, course_id, comment_id, user.id, None, like=True)
    return result(comment_id, "댓글에 좋아요를 남겼습니다.")


@router.delete("/{course_id}/comments/{comment_id}/like", response_model=MutationResponse)
async def unlike_comment(course_id: int, comment_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MutationResponse:
    await service.change_comment(db, course_id, comment_id, user.id, None, like=False)
    return result(comment_id, "댓글 좋아요를 취소했습니다.")

@router.get("/{course_id}/photo")
async def photo(course_id: int, user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)) -> Response:
    return Response(await service.photo(db, course_id, user.id if user else None),
        media_type="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/{course_id}/places/{position}/photo")
async def place_photo(course_id: int, position: int, user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)) -> Response:
    return Response(await service.photo(db, course_id, user.id if user else None, position),
        media_type="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
