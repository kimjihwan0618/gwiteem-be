"""실제 과금 없이 HTTP 경계·출력 검증·권한·호출 제한을 확인한다."""
import json
from unittest.mock import AsyncMock
import httpx
import pytest
from sqlalchemy import func, select
from app.tests.test_comments import api, auth
from app.core.config import settings
from app.models.survey import Survey
from app.schemas.survey_ai import SurveyDraftRequest
from app.external import survey_ai_client as external
from app.services import survey_ai_service as service

BODY = {"category": "travel", "prompt": "친구와 여행 취향 알아보기", "question_count": 1}
DRAFT = {"title": "우리의 여행", "description": "취향을 알아봐요", "questions": [{"title": "아침에는 무엇을 할까요?", "options": ["산책", "늦잠"]}]}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-not-a-real-key")
    post = AsyncMock(return_value=httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(DRAFT)}]}]}))
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    return post


@pytest.mark.asyncio
async def test_provider_structured_output(provider):
    result = await external.generate(SurveyDraftRequest(**BODY))
    assert result.title == DRAFT["title"]
    sent = provider.call_args.kwargs["json"]
    assert sent["store"] is False
    assert sent["text"]["format"]["strict"] is True
    assert sent["text"]["format"]["schema"]["additionalProperties"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("payload,code", [
    ({"status": "incomplete"}, "AI_INVALID_OUTPUT"),
    ({"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]}, "AI_REFUSED"),
    ({"status": "completed", "output": []}, "AI_INVALID_OUTPUT"),
    ({"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps({**DRAFT, "questions": [{"title": "중복 선택지", "options": ["같음", "같음"]}]})}]}]}, "AI_INVALID_OUTPUT"),
])
async def test_invalid_provider_output(provider, payload, code):
    provider.return_value = httpx.Response(200, json=payload)
    with pytest.raises(external.SurveyAIException) as error:
        await external.generate(SurveyDraftRequest(**BODY))
    assert error.value.code == code


@pytest.mark.asyncio
async def test_timeout_and_provider_error(provider):
    provider.side_effect = httpx.ReadTimeout("private-provider-details")
    with pytest.raises(external.SurveyAIException) as error:
        await external.generate(SurveyDraftRequest(**BODY))
    assert error.value.code == "AI_TIMEOUT" and "private" not in error.value.message
    provider.side_effect = None
    provider.return_value = httpx.Response(401, text="secret-provider-details")
    with pytest.raises(external.SurveyAIException) as error:
        await external.generate(SurveyDraftRequest(**BODY))
    assert error.value.status_code == 503 and "secret" not in error.value.message


@pytest.mark.asyncio
async def test_wrong_count(provider):
    with pytest.raises(external.SurveyAIException) as error:
        await external.generate(SurveyDraftRequest(**{**BODY, "question_count": 2}))
    assert error.value.code == "AI_INVALID_OUTPUT"


@pytest.mark.asyncio
async def test_api_auth_validation_and_no_publication(api, monkeypatch):
    client, sessions = api
    generate = AsyncMock(return_value=external.SurveyDraft(**DRAFT))
    monkeypatch.setattr(service, "generate", generate)
    path = "/api/v1/surveys/ai-draft"
    assert (await client.post(path, json=BODY)).status_code == 401
    for change in ({"prompt": " "}, {"category": "invalid"}, {"question_count": 13}, {"question_count": True}, {"visibility": "public"}):
        assert (await client.post(path, json={**BODY, **change}, headers=auth(1))).status_code == 422
    generate.assert_not_called()
    result = await client.post(path, json=BODY, headers=auth(1))
    assert result.status_code == 200 and result.json()["data"] == DRAFT
    assert generate.call_args.args[1] == 1
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Survey)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("reservation,code", [(-1, "AI_BUSY"), (-2, "AI_LIMIT_REACHED")])
async def test_limits(monkeypatch, reservation, code):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    redis = AsyncMock()
    redis.eval.return_value = reservation
    monkeypatch.setattr(service, "redis_client", redis)
    generate = AsyncMock()
    monkeypatch.setattr(external, "generate", generate)
    with pytest.raises(external.SurveyAIException) as error:
        await service.generate(SurveyDraftRequest(**BODY), 1)
    assert error.value.code == code
    generate.assert_not_called()
    redis.delete.assert_not_called()


@pytest.mark.asyncio
async def test_failure_unlock_and_missing_key(monkeypatch):
    redis = AsyncMock()
    redis.eval.return_value = 1
    monkeypatch.setattr(service, "redis_client", redis)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    with pytest.raises(external.SurveyAIException) as error:
        await service.generate(SurveyDraftRequest(**BODY), 1)
    assert error.value.code == "AI_NOT_CONFIGURED"
    redis.eval.assert_not_called()
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(external, "generate", AsyncMock(side_effect=external.SurveyAIException("AI_TIMEOUT", "시간 초과")))
    with pytest.raises(external.SurveyAIException):
        await service.generate(SurveyDraftRequest(**BODY), 1)
    redis.delete.assert_awaited_once_with("survey-ai:pending:1")
