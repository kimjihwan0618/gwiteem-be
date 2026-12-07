# 속마음 AI 초안

로그인 사용자의 주제로 질문 묶음 초안을 만든다. OpenAI Responses API의 JSON Schema 구조화 출력을 사용하고 기존 httpx로 호출한다. RAG·웹 검색·자동 게시·DB 변경은 없다.

## 서버 설정

백엔드 `.env` 또는 배포 프로세스 환경에 설정하고 재시작한다. 키를 프론트엔드나 `NEXT_PUBLIC_*`에 넣지 않는다.

```dotenv
OPENAI_API_KEY=발급받은_API_키
OPENAI_SURVEY_MODEL=gpt-4.1-mini
SURVEY_AI_DAILY_LIMIT=10
```

모델은 Responses API와 JSON Schema 구조화 출력을 지원해야 한다. 기본값을 다른 모델로 바꾸면 아래 검증과 실제 생성 품질을 다시 확인한다. Redis는 기존 `REDIS_URL`을 사용한다. 키 미설정 또는 Redis 장애 시 AI만 503으로 실패하며 수동 작성은 가능하다. DB 마이그레이션이나 추가 Python 패키지는 필요 없다.

## 계약과 제한

`POST /api/v1/surveys/ai-draft`는 Bearer 인증 필수다.

```json
{
  "category": "travel",
  "prompt": "친구와 여행 가기 전 서로의 여행 취향을 알아보고 싶어요",
  "question_count": 5
}
```

- prompt: 공백 정리 후 5~~1500자. question_count: 1~~12 정수, 기본 5.
- 카테고리는 활성화된 카탈로그 코드만 허용한다.
- 응답: `success`, `data: {title, description, questions: [{title, options}]}`, `error`, `message`.
- 제목 2~~200자, 소개 500자 이하, 문항 제목 2~~200자, 문항당 선택지 2~~4개·각 1~~100자. 중복 문항 제목·선택지와 요청 문항 수 불일치를 거절한다.
- Redis Lua로 회원별 첫 요청부터 24시간 동안 최대 10회(설정 가능)를 예약한다. 외부 호출을 시작한 실패 요청도 사용량에 포함한다. 키 미설정·입력 오류는 포함하지 않는다.
- 회원별 동시 생성 1회, 잠금 TTL 60초. 외부 호출 전체 제한 45초, Redis 작업 제한 각 3초. 자동 재시도는 하지 않는다. 출력은 최대 4500토큰이다.
- 429: 중복 생성/횟수 제한. 422: 모델 거절. 502: 잘못되거나 불완전한 출력. 503: 설정/제공사/연결 오류. 504: 시간 초과. 제공사 원문 오류는 사용자에게 노출하지 않는다.
- 생성은 저장·게시하지 않는다. 사용자가 초안을 적용한 뒤 기존 작성 화면에서 검토하고 게시한다. 공개 범위는 AI가 결정하지 않는다.

## 데이터와 관측

외부 전송은 입력 주제·카테고리·문항 수와 생성 지침으로 제한한다. 회원 식별자·친구 답변·기존 게시물은 보내지 않는다. UI에서 전송 안내를 제공한다. `store: false`를 사용하지만 이는 제공사의 모든 보존 정책을 없애는 설정을 뜻하지 않는다. 서비스 공개 시 실제 처리 정책에 맞춰 개인정보 처리방침을 검토한다.

애플리케이션 로그에는 성공한 요청의 모델·프롬프트 버전·소요 시간·입출력 토큰 수만 기록한다. API 키·프롬프트·생성 본문은 기록하지 않는다. 실제 비용은 사용 모델의 과금과 토큰 사용량으로 확인하며 비용 추정값을 응답하지 않는다.

## 검증

```bash
python -m pytest app/tests/test_survey_ai.py app/tests/test_surveys.py -q
```

테스트는 제공사 HTTP 호출과 Redis 경계를 대체하고 격리 SQLite에서 인증·입력 제한·출력 오류·거절·시간 초과·제한 응답·잠금 해제·미게시를 검증한다. 실제 OpenAI 품질이나 실제 Redis Lua 실행을 검증하는 테스트는 아니다.

배포 전 실제 키와 Redis로 6개 카테고리, 1/5/12문항을 생성해 주제 적합성·편향된 선택지·의미상 중복을 확인한다. 모델 실패 때 기존 입력 유지, 초안 적용 시 교체 확인, 공개 범위 유지와 최종 게시를 점검한다.

참고: [구조화 출력](https://developers.openai.com/api/docs/guides/structured-outputs), [기본 모델](https://developers.openai.com/api/docs/models/gpt-4.1-mini).
