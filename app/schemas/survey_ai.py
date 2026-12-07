"""AI 초안 계약. 게시 여부와 공개 범위는 사용자가 결정한다."""
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from app.core.choice_categories import CreationCategory
from app.schemas.common import ApiResponse
from app.schemas.survey import SurveyQuestion


class SurveyDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: CreationCategory
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1500)]
    question_count: int = Field(default=5, strict=True, ge=1, le=12)


class SurveyDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
    questions: list[SurveyQuestion] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def unique_questions(self) -> "SurveyDraft":
        if len({q.title.casefold() for q in self.questions}) != len(self.questions):
            raise ValueError("중복된 문항이 있습니다.")
        return self


class SurveyDraftResponse(ApiResponse[SurveyDraft]):
    message: str
