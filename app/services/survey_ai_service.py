"""회원별 호출 제한을 적용하고 게시하지 않은 초안을 반환한다."""
import asyncio
from redis.exceptions import RedisError
from app.core.config import settings
from app.core.redis import redis_client
from app.external.survey_ai_client import SurveyAIException
from app.external import survey_ai_client
from app.schemas.survey_ai import SurveyDraft, SurveyDraftRequest

# 다중 프로세스에서도 동일한 24시간 사용량과 중복 호출 제한을 적용한다.
RESERVE = """
if redis.call('EXISTS', KEYS[2]) == 1 then return -1 end
local count = tonumber(redis.call('GET', KEYS[1]) or '0')
if count >= tonumber(ARGV[1]) then return -2 end
redis.call('INCR', KEYS[1])
if count == 0 then redis.call('EXPIRE', KEYS[1], 86400) end
redis.call('SET', KEYS[2], '1', 'EX', 60)
return 1
"""


async def generate(body: SurveyDraftRequest, user_id: int) -> SurveyDraft:
    if not settings.OPENAI_API_KEY:
        raise SurveyAIException("AI_NOT_CONFIGURED", "AI 초안 생성을 준비 중이에요. 직접 작성해 주세요.")
    count_key = f"survey-ai:usage:{user_id}"
    lock_key = f"survey-ai:pending:{user_id}"
    try:
        async with asyncio.timeout(3):
            reserved = await redis_client.eval(RESERVE, 2, count_key, lock_key, settings.SURVEY_AI_DAILY_LIMIT)
    except (RedisError, TimeoutError) as exc:
        raise SurveyAIException("AI_LIMIT_UNAVAILABLE", "잠시 후 다시 시도해 주세요. 직접 작성은 계속할 수 있어요.") from exc
    if reserved == -1:
        raise SurveyAIException("AI_BUSY", "이미 초안을 만들고 있어요. 잠시 기다려 주세요.", 429)
    if reserved == -2:
        raise SurveyAIException("AI_LIMIT_REACHED", "AI 생성 횟수를 모두 사용했어요. 24시간 후 다시 시도해 주세요.", 429)
    try:
        return await survey_ai_client.generate(body)
    finally:
        try:
            async with asyncio.timeout(3):
                await redis_client.delete(lock_key)
        except (RedisError, TimeoutError):
            pass  # 만료 시간이 있는 잠금이므로 응답을 실패로 바꾸지 않는다.
