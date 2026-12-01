"""질문 묶음 입력과 결과 계약."""
from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from app.core.choice_categories import CreationCategory

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class SurveyQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    options: list[Label] = Field(min_length=2, max_length=4)

    @field_validator("options")
    @classmethod
    def unique_options(cls, values: list[str]) -> list[str]:
        if len(set(v.casefold() for v in values)) != len(values):
            raise ValueError("선택지는 서로 다르게 작성해 주세요.")
        return values


class SurveyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: CreationCategory
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    visibility: Literal["public", "unlisted"] = "public"
    questions: list[SurveyQuestion] = Field(min_length=1, max_length=12)


class SurveyAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[Annotated[int, Field(strict=True, ge=0, le=3)]] = Field(min_length=1, max_length=12)


class ShareSetting(BaseModel):
    enabled: bool


class SurveyMigration(BaseModel):
    migrated_count: int


class SurveyItem(BaseModel):
    slug: str
    category: str
    category_label: str
    title: str
    description: str
    visibility: Literal["public", "unlisted"]
    question_count: int
    participant_count: int
    is_demo: bool
    is_author: bool
    created_at: datetime


class SurveyList(BaseModel):
    items: list[SurveyItem]
    next_offset: int | None = None


class SurveyDetail(SurveyItem):
    questions: list[SurveyQuestion]
    my_answers: list[int] | None = None
    share_token: str | None = None
    results: list[list[int]] | None = None
    friend_answers: list[int] | None = None


class SurveyEnvelope(BaseModel):
    success: bool = True
    data: SurveyDetail
    message: str
