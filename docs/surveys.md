# 속마음 질문 묶음

속마음은 테스트/설문 구분 없이 1~12개 문항을 한 묶음으로 게시한다. 문항은 2~4개의 서로 다른 선택지를 갖는다. 카테고리는 `app/choice_categories.toml`의 일상·관계·직장·소비·취향·여행 6개다.

- `POST /api/v1/surveys`: 로그인 사용자 제작. `visibility`는 `public` 또는 `unlisted`.
- `GET /api/v1/surveys`: 공개 목록. `category`, `q`, `sort=latest|popular`, `offset`, `scope=all|created|participated` 지원. 페이지 크기는 15개다. `created`는 로그인 필요.
- `GET /api/v1/surveys/{slug}`: 링크로 상세 접근. 링크 공개도 같은 경로를 쓰며 24바이트 난수 slug로 생성한다. 링크 공개는 인증된 초대 전용이 아니므로 링크 재전달이 가능하다.
- `POST /api/v1/surveys/{slug}/responses`: 0부터 시작하는 선택지 인덱스 배열 `answers`. 모든 문항에 응답해야 한다. 동일 참여자의 재제출은 기존 응답을 갱신한다.
- `POST /api/v1/surveys/{slug}/share`: `{ "enabled": true|false }`. 참여자가 명시적으로 공유를 켜면 무작위 비교 토큰을 발급한다. 자신의 응답만 공유할 수 있다.
- 상세의 `compare` 쿼리는 공유된 친구 응답과 비교한다. 자신의 응답을 제출하기 전에는 친구의 선택을 반환하지 않는다. 공유 해제/응답 변경 시 기존 토큰은 폐기한다.

전체 결과는 참여자와 제작자에게만 반환한다. 제작자에게 개별 참여자의 신원·답변·비교 토큰을 노출하지 않는다. 비로그인은 브라우저 게스트 식별자를 사용한다. 게스트 식별자가 바뀌면 다른 참여자로 취급한다. 로그인 시 `POST /api/v1/surveys/migrate`로 현재 브라우저 참여를 계정에 연결하며, 겹치면 기존 계정 답변을 유지한다. 게시 후 문항 편집은 지원하지 않는다.

## 마이그레이션

`2a7ada3496ca`는 Alembic autogenerate로 생성·검토한 스키마 변경과 사용자 승인된 콘텐츠 초기화를 포함한다. `surveys`, `survey_responses`를 생성한 후 기존 `choice_*` 콘텐츠/반응/댓글 데이터를 삭제하고 `data/surveys_v1.json`의 예시를 카테고리마다 하나씩 넣는다. 각 예시는 3문항이며 가짜 참여 수를 만들지 않는다. 회원과 발걸음 데이터는 변경하지 않는다. 기존 테이블과 API는 호환성을 위해 남아 있으나 새 UI는 `/surveys`를 사용한다.

적용 전 `python -m scripts.backup_legacy_choices`, 적용은 `python -m alembic upgrade head`, 확인은 `python -m alembic check`와 `python -m scripts.verify_surveys`로 수행한다. downgrade는 새 스키마를 되돌리지만 삭제한 콘텐츠는 복원하지 않으므로 필요한 경우 적용 전 백업을 사용한다.

빈 DB는 `python -m scripts.bootstrap_database --apply`를 사용한다. 예시만 보충할 때는 `python -m scripts.seed_surveys`를 사용하며 기존 질문이나 응답을 삭제하지 않는다. 과거 `seed_choice_*` 및 `refresh_sample_data`는 레거시 전용이므로 새 속마음의 초기화에 사용하지 않는다.

검증: `python -m pytest app/tests/test_surveys.py -q`.
