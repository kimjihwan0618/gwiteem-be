# Gwiteem Backend

**생각을 나누고, 좋은 곳을 잇다.** 귀띔(Gwiteem)은 질문 묶음으로 서로의 생각을 알아가는 **속마음**과, 장소를 코스로 엮어 공유하는 **발걸음** 서비스입니다.

초기 데일리 루틴·아침 브리핑 서비스에서 전환했으며 날씨·뉴스·주식·출근 브리핑은 현재 서비스 기능이 아닙니다.

## 현재 서비스

### 속마음

- 일상·관계·직장·소비·취향·여행 6개 카테고리의 질문 묶음을 탐색합니다. 제목 검색, 최신순·참여순 정렬, 15개 단위 더 보기를 지원합니다.
- 로그인 후 1~~12문항의 묶음을 제작합니다. 문항마다 2~~4개의 선택지를 작성하고 전체 공개 또는 링크 공개를 선택합니다. 링크 공개는 링크를 가진 사람이 접근하는 방식이며 초대 전용이 아닙니다.
- 비로그인으로도 모든 문항에 응답할 수 있으며 재제출하면 기존 응답을 갱신합니다. 전체 통계는 참여자와 제작자에게만 제공하고 제작자에게 개별 참여자의 신원·답변을 노출하지 않습니다.
- 참여자가 자신의 답변 공유를 켜면 친구 비교 링크를 발급합니다. 친구는 응답 제출 후 서로의 선택을 비교합니다. 공유 해제·응답 변경 시 기존 비교 토큰은 폐기됩니다.
- 작성자는 묶음을 삭제할 수 있습니다. 게시 후 문항 편집, 대표 이미지 업로드, 유형 점수 계산은 지원하지 않습니다. 이전 단일 질문의 필수 이유·좋아요·댓글은 현재 질문 묶음 기능이 아닙니다.

### 발걸음

- 공개 코스를 제목·지역으로 검색하고 동행 필터, 사진 카드와 커서 기반 추가 조회로 탐색합니다.
- 로그인 후 방문 장소·순서·메모·사진·소개·동행·비용을 작성합니다. 공개 코스에는 2~8곳이 필요하며 임시 저장·수정·삭제를 지원합니다. 임시 저장 코스는 작성자만 조회합니다.
- 상세에서 지도·방문 순서·장소 사진·경로를 확인하고 좋아요·저장·공유·댓글·답글로 소통합니다. 코스와 반응은 실제 백엔드에 저장됩니다.
- 지도·장소 검색·경로는 프론트엔드의 카카오 연동, 장소 사진은 백엔드의 비공개 S3 저장소를 사용합니다.

### 마이와 계정

- 마이에서 내가 만든·참여한 질문 묶음, 내 코스·저장한 코스를 확인합니다.
- 이메일 가입·인증·로그인, 비밀번호 재설정, 카카오·네이버·Google 로그인, 로그아웃·회원 탈퇴를 지원합니다.
- 게스트 참여는 브라우저 식별자로 구분합니다. 로그인 시 현재 브라우저의 응답을 계정에 병합하고 중복 참여는 기존 계정 답변을 유지합니다.

이 저장소는 질문 묶음·응답·친구 비교, 코스·사진·반응·댓글, 사용자 인증을 제공하는 FastAPI 백엔드입니다. 게스트 식별자는 `X-Guest-Session-Id`, 회원 인증은 Bearer 토큰을 사용합니다. 프론트엔드의 Next.js Route Handler가 HTTP-only 쿠키에서 토큰을 읽어 전달합니다.

## 기술 스택

- FastAPI, Pydantic, Uvicorn
- PostgreSQL, 비동기 SQLAlchemy, asyncpg
- Alembic: 스키마 마이그레이션
- JWT, bcrypt, OAuth: 사용자 인증
- Redis, AWS SES: 이메일 인증 등 인증 관련 저장소·발송 연동
- pytest, pytest-asyncio, aiosqlite: 자동화 테스트

## 로컬 실행

### 환경 준비

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS/Linux에서는 `source .venv/bin/activate`로 가상환경을 활성화합니다.

저장소 루트의 `.env`에 실행 환경을 설정합니다. 아래 값은 예시이며 실제 PostgreSQL·Redis 연결 정보와 별도 생성한 JWT 비밀키로 바꿉니다.

```env
APP_ENV=development
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@localhost:5432/gwiteem
REDIS_URL=redis://localhost:6379/0
JWT_SECRET_KEY=replace-with-a-random-secret
```

추가 설정은 [설정 정의](app/core/config.py)를 참고하세요. 이메일 인증·비밀번호 재설정에는 AWS SES 설정이, 소셜 로그인에는 해당 제공사의 client 정보와 redirect URI 설정이 필요합니다.

### DB 준비

기존 마이그레이션 이력이 있는 DB는 적용 대상을 확인하고 백업한 뒤 최신 스키마를 적용합니다. 질문 묶음 전환 `2a7ada3496ca`에는 기존 `choice_*` 콘텐츠·반응·댓글 삭제가 포함됩니다. 먼저 [질문 묶음 마이그레이션 안내](docs/surveys.md#마이그레이션)의 백업·검증 절차를 확인하세요.

```bash
python -m alembic upgrade head
```

완전히 빈 DB는 최초 마이그레이션이 레거시 테이블의 변경부터 시작하므로 위 명령만으로 초기화할 수 없습니다. 이 경우 [DB 초기화·샘플 데이터 안내](docs/database-bootstrap.md)에 따라 상태를 확인하고 초기화합니다.

```bash
python -m scripts.bootstrap_database
python -m scripts.bootstrap_database --apply
```

`--apply`는 빈 스키마에 현재 모델의 테이블을 만들고 Alembic head를 기록하며 샘플 데이터를 생성합니다. 샘플 사용자는 비밀번호가 없는 합성 데이터이므로 로그인용 계정으로 사용할 수 없습니다.

### 서버 실행

```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- [Swagger UI](http://localhost:8000/docs)
- [Health check](http://localhost:8000/health)

프론트엔드의 `API_BASE_URL`에는 `http://localhost:8000`을 설정합니다.

## 주요 API

기본 prefix는 `/api/v1`입니다. 아래 경로는 prefix를 생략했으며 상세 스키마는 Swagger UI에서 확인합니다.

| 메서드             | 경로                                       | 용도                     |
| ------------------ | ------------------------------------------ | ------------------------ |
| GET                | `/choices/categories`                      | 공통 카테고리 설정       |
| GET / POST         | `/surveys`                                 | 묶음 목록·제작           |
| GET / DELETE       | `/surveys/{slug}`                          | 상세·작성자 삭제         |
| POST               | `/surveys/{slug}/responses`                | 모든 문항 응답·변경      |
| POST               | `/surveys/{slug}/share`                    | 내 답변 비교 공유 설정   |
| POST               | `/surveys/migrate`                         | 게스트 응답 계정 병합    |
| GET / POST         | `/courses`                                 | 코스 목록·작성           |
| GET / PUT / DELETE | `/courses/{id}`                            | 상세·수정·삭제           |
| PUT / DELETE       | `/courses/{id}/reactions/{kind}`           | 좋아요·북마크 설정·해제  |
| GET / POST         | `/courses/{id}/comments`                   | 댓글 조회·댓글/답글 등록 |
| PATCH / DELETE     | `/courses/{id}/comments/{comment_id}`      | 본인 댓글·답글 수정·삭제 |
| PUT / DELETE       | `/courses/{id}/comments/{comment_id}/like` | 댓글 좋아요 설정·해제    |
| GET                | `/courses/{id}/photo`                      | 목록 대표 사진           |
| GET                | `/courses/{id}/places/{position}/photo`    | 장소 사진                |

질문 묶음 목록은 `category`, `q`, `sort=latest|popular`, `scope=all|created|participated`, `offset`을 사용하고 15개씩 반환합니다. 상세의 `compare` 쿼리로 친구 비교 토큰을 전달합니다. 제작·응답·공유 정책은 [질문 묶음 문서](docs/surveys.md)를 참고하세요.

코스 목록은 `q`, `purpose`, `scope=all|mine|saved`, `cursor`를 받습니다. 수정 시 revision으로 충돌을 검사합니다. 사진은 비공개 S3에 저장하고 API에서 접근 권한을 검사해 제공합니다. 사진 기능에는 `AWS_S3_BUCKET`, `AWS_REGION`, AWS 자격 증명이 필요합니다.

카테고리 원본은 `app/choice_categories.toml`입니다. 변경 후 서버를 재시작하고 기존 데이터의 코드는 유지합니다. `enabled = false`는 신규 등록을 막습니다.

### 레거시 단일 질문 API

`/choices/questions`와 투표·좋아요·댓글 API는 호환성을 위해 남아 있지만 현재 질문 묶음과 데이터·기능이 다릅니다. 이전 동작은 [질문 목록·검색·페이지네이션](docs/question-feed.md), [댓글·답글 API](docs/question-comments.md)를 참고하세요. 현재 속마음 UI는 `/surveys`를 사용합니다.

공통 응답은 `ApiResponse[T]`를 사용합니다.

```json
{
  "success": true,
  "data": {},
  "error": null
}
```

오류 응답은 `success: false`, `data: null`, `error: { "code": "...", "message": "..." }` 형태입니다.

## 구조

```text
app/
  main.py          # FastAPI 앱, 라우터 등록, 공통 예외 처리
  core/            # 설정, 인증 의존성, 예외
  db/              # DB 세션과 Alembic 마이그레이션
  models/          # 사용자·질문 묶음·응답·코스 및 레거시 모델
  schemas/         # 요청·응답 검증
  routers/         # 인증·질문 묶음·코스·사용자 및 레거시 API
  services/        # 권한과 서비스 로직
  repositories/    # DB 조회·저장
  external/        # 외부 서비스 연동
  tests/           # API·페이지네이션·샘플 데이터 테스트
scripts/           # DB 초기화와 개발용 데이터 관리
```

계층 의존 방향은 `routers → services → repositories → models`입니다. 요청과 인증 처리는 router, 서비스 규칙은 service, DB 접근은 repository에서 담당합니다.

## API 요청 로그

`/api/` 아래 요청은 콘솔과 롤링 파일에 다음 형식으로 한 줄씩 기록됩니다.

```text
2026-11-05 14:30:00, [public], POST, /api/v1/auth/login, success
2026-11-05 14:30:01, [42], POST, /api/v1/choices/questions/1/like, success
2026-11-05 14:30:02, [public], POST, /api/v1/auth/password/reset-code, failed
```

- 시간: 요청 시작 시각, 한국 시간(KST), 24시간 표기.
- 사용자: Required/Optional 인증 의존성이 검증한 사용자 ID. 미인증·인증 실패·인증을 수행하지 않는 공개 API는 `public`입니다. 로그인 API 자체는 공개 요청이므로 성공해도 `public`입니다.
- HTTP 메서드: GET, POST, PUT, PATCH, DELETE 등 실제 요청 메서드를 경로 앞에 기록합니다.
- 경로: query string 없이 실제 요청 path만 기록합니다. 토큰·비밀번호·요청/응답 본문은 기록하지 않습니다.
- 결과: HTTP 200~399는 `success`, 400 이상 또는 처리 중 예외는 `failed`입니다.
- `/health`, 문서 및 WebSocket은 대상에서 제외합니다. Uvicorn 기본 접근 로그와는 별도이며, 컨테이너에서는 기존 로그 수집 방식으로 조회할 수 있습니다.

## 테스트

```bash
python -m pytest app/tests -q
```

질문 묶음 응답·공유·권한, 코스 저장·반응·댓글, 레거시 질문 API와 샘플 데이터 등을 검증합니다. 테스트는 격리된 SQLite DB 등을 사용하며 필요한 패키지는 `requirements.txt`에 포함돼 있습니다.

### 로그 라이브러리와 설정

현재 단일 Uvicorn 프로세스 구조에 맞춰 Python 표준 `logging`을 사용합니다. Loguru의 별도 로거 연동이나 structlog의 구조화 이벤트 처리가 필요하지 않아 추가 의존성 없이 표준 롤링 핸들러를 채택했습니다. `QueueHandler` / `QueueListener`로 파일 I/O를 별도 스레드에서 처리하며 정상 종료 시 큐를 비우고 파일을 닫습니다.

설정 파일은 `app/logging.toml`입니다. 다른 파일을 사용하려면 `.env` 또는 실행 환경에 `LOG_CONFIG_FILE=/app/config/logging.toml`을 설정합니다. 변경 후 서버를 재시작해야 합니다. 잘못된 설정이나 쓰기 불가능한 경로는 시작 시 오류로 표시됩니다.

| 설정              | 기본값                | 의미                                                      |
| ----------------- | --------------------- | --------------------------------------------------------- |
| `level`           | `INFO`                | DEBUG / INFO / WARNING / ERROR / CRITICAL                 |
| `console_enabled` | `true`                | stderr 출력                                               |
| `file_enabled`    | `true`                | 파일 출력                                                 |
| `file_path`       | `logs/api-access.log` | 절대 경로 또는 BE 루트 기준 상대 경로, 디렉터리 자동 생성 |
| `rotation`        | `size`                | `size` 또는 `time`                                        |
| `max_bytes`       | `10485760`            | size 모드에서 약 10MiB마다 분리                           |
| `backup_count`    | `14`                  | 활성 파일 외 백업 최대 14개, 롤링 시 오래된 파일 삭제     |
| `when`            | `midnight`            | time 모드에서 S/M/H/D/midnight/W0~W6                      |
| `interval`        | `1`                   | 시간 롤링 주기                                            |
| `utc`             | `true`                | 시간 롤링 UTC 기준; false이면 서버 로컬 시간              |

성공 요청은 INFO, HTTP 4xx는 WARNING, 5xx·예외는 ERROR 레벨입니다. `level = "WARNING"`이면 실패 요청만 남습니다. 출력 순서는 시간, 사용자, HTTP 메서드, 경로, 성공 여부입니다. 이 설정은 API 접근 로그 전용이며 Uvicorn 및 다른 애플리케이션 로그 정책은 바꾸지 않습니다.

용량 모드는 `api-access.log.1`~`.14`, 시간 모드는 `api-access.log.날짜` 형식으로 보관합니다. 예를 들어 `rotation = "time"`, `when = "midnight"`, `interval = 1`이면 매일 경계 이후 첫 로그에서 롤링합니다. `backup_count`는 보관 일수가 아니라 파일 개수입니다. 로그에 찍히는 요청 시간은 계속 KST이며 UTC 자정 롤링은 KST 오전 9시에 해당합니다. 시간 모드에서는 `max_bytes`가 적용되지 않습니다.

기본 로그 경로는 로컬에서 `<BE>/logs/api-access.log`, NAS의 `/app` 마운트 배포에서는 `/app/logs/api-access.log`입니다. 로그를 배포 파일과 분리하려면 영속 디렉터리를 `/var/log/gwiteem`에 마운트하고 `file_path = "/var/log/gwiteem/api-access.log"`로 설정하세요. 실제 NAS 마운트 변경은 별도로 적용해야 합니다. 기본 TOML은 `app` 디렉터리와 함께 배포 패키지에 포함됩니다.

표준 롤링 파일은 단일 프로세스용입니다. 여러 worker/컨테이너가 동일 파일에 기록하도록 구성하지 마세요. 다중 프로세스로 확장할 때는 `file_enabled = false`와 콘솔 로그 수집기의 롤링을 사용하거나 프로세스별 독립 파일 경로로 분리해야 합니다. 기존 Uvicorn 접근 로그는 별도 출력되며 필요하면 실행 옵션 `--no-access-log`로 중복 접근 로그를 끌 수 있습니다.

## 속마음 AI 초안

로그인 후 `POST /api/v1/surveys/ai-draft`로 주제·카테고리·문항 수를 보내면 OpenAI 기반 질문 묶음 초안을 반환합니다. DB에 게시하지 않으며 기존 게시 API는 사용자가 검토한 뒤 호출합니다. 구조화 출력·입력/출력 검증·회원별 호출 제한·시간 초과 처리를 포함합니다. 설정과 검증은 [AI 초안 운영 안내](docs/survey-ai.md)를 참고하세요. 이 기능은 검색을 사용하지 않는 LLM 생성 기능이며 RAG는 아닙니다.
