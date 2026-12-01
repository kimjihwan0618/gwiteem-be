"""코스 API의 입력 검증 및 공개 응답 계약."""
from datetime import datetime
import base64
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from app.schemas.common import ApiResponse


def validate_photo(value: str | None) -> str | None:
    if value is None:
        return None
    if not value.startswith("data:image/jpeg;base64,"):
        raise ValueError("JPEG 사진만 저장할 수 있습니다.")
    try:
        data = base64.b64decode(value.split(",", 1)[1], validate=True)
        with Image.open(BytesIO(data)) as image:
            if image.format != "JPEG" or max(image.size) > 1600:
                raise ValueError("사진 크기를 확인해 주세요.")
            image.verify()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError("올바른 사진 파일이 아닙니다.") from exc
    return value


class PlaceFields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    provider_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=120)
    address: str = Field(default="", max_length=300)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    note: str = Field(default="", max_length=1000)


class PlaceWrite(PlaceFields):
    photo: str | None = Field(default=None, max_length=700000)
    _validate_photo = field_validator("photo")(validate_photo)


class PlaceView(PlaceFields):
    has_photo: bool = False


class CourseWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    cover_image: str | None = Field(default=None, max_length=700000)
    _validate_cover = field_validator("cover_image")(validate_photo)
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    region: str = Field(default="", max_length=80)
    purpose: Literal["데이트", "친구", "혼자", "가족"] = "혼자"
    duration_minutes: int | None = Field(default=None, ge=1, le=10080)
    budget: str = Field(default="", max_length=80)
    status: Literal["draft", "published"] = "published"
    places: list[PlaceWrite] = Field(default_factory=list, max_length=8)
    revision: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_places(self) -> "CourseWrite":
        if self.status == "published" and len(self.places) < 2:
            raise ValueError("공개하려면 두 곳 이상의 장소를 입력해 주세요.")
        if len({p.provider_id for p in self.places}) != len(self.places):
            raise ValueError("같은 장소를 중복으로 추가할 수 없습니다.")
        return self


class CourseView(BaseModel):
    has_photo: bool = False
    id: int
    title: str
    description: str
    region: str
    purpose: str
    duration_minutes: int | None
    budget: str
    status: str
    revision: int
    author_name: str
    is_mine: bool
    created_at: datetime
    updated_at: datetime
    places: list[PlaceView]
    like_count: int
    comment_count: int
    is_liked: bool
    is_saved: bool


class CommentWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    content: str = Field(min_length=1, max_length=1000)
    parent_id: int | None = Field(default=None, ge=1)


class CommentView(BaseModel):
    id: int
    parent_id: int | None
    avatar_url: str | None = None
    author_name: str
    is_mine: bool
    content: str
    created_at: datetime
    updated_at: datetime
    like_count: int
    is_liked: bool


class CommentPage(BaseModel):
    items: list[CommentView]
    next_cursor: str | None = None
    total_count: int


class MutationResult(BaseModel):
    id: int


class MutationResponse(ApiResponse[MutationResult]):
    message: str
