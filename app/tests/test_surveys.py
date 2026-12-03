"""공개 범위, 응답 검증, 공유 동의와 해제를 실제 API로 검증한다."""
import pytest
from app.tests.test_comments import api, auth


def test_migration_replaces_only_legacy_content() -> None:
    import importlib
    from sqlalchemy import create_engine, text, inspect
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from app.db.base import Base
    module = importlib.import_module("app.db.migrations.versions.2a7ada3496ca_add_survey_bundles_and_replace_legacy_")
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        Base.metadata.create_all(connection, tables=[table for name, table in Base.metadata.tables.items() if name not in ("surveys", "survey_responses")])
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
            assert connection.scalar(text("SELECT count(*) FROM surveys")) == 6
            assert connection.scalar(text("SELECT count(DISTINCT category) FROM surveys")) == 6
            assert connection.scalar(text("SELECT count(*) FROM choice_questions")) == 0
            assert "users" in inspect(connection).get_table_names()
            assert "courses" in inspect(connection).get_table_names()
            module.downgrade()
            assert "surveys" not in inspect(connection).get_table_names()
            assert "courses" in inspect(connection).get_table_names()
    engine.dispose()


def payload(visibility: str = "public") -> dict:
    return {"category": "travel", "title": "우리 여행의 기준", "description": "함께 알아봐요", "visibility": visibility, "questions": [{"title": "아침에는?", "options": ["산책", "늦잠"]}, {"title": "숙소 예산은?", "options": ["절약", "투자", "상관없음"]}]}


@pytest.mark.asyncio
@pytest.mark.parametrize("visibility", ["public", "unlisted"])
async def test_author_delete_removes_answers(api, visibility) -> None:
    from sqlalchemy import select, func
    from app.models.survey import SurveyResponse
    client, session = api
    slug = (await client.post("/api/v1/surveys", headers=auth(1), json=payload(visibility))).json()["data"]["slug"]
    path = f"/api/v1/surveys/{slug}"
    await client.post(path + "/responses", headers=auth(2), json={"answers": [0, 1]})
    assert (await client.delete(path)).status_code == 401
    assert (await client.delete(path, headers=auth(2))).status_code == 403
    assert (await client.get(path, headers=auth(1))).json()["data"]["participant_count"] == 1
    assert (await client.delete(path, headers=auth(1))).status_code == 200
    assert (await client.get(path)).status_code == 404
    assert (await client.post(path + "/responses", headers=auth(2), json={"answers": [0, 1]})).status_code == 404
    async with session() as db:
        assert (await db.scalar(select(func.count()).select_from(SurveyResponse))) == 0


@pytest.mark.asyncio
async def test_guest_migration_preserves_account_answer(api) -> None:
    client, _ = api
    slug = (await client.post("/api/v1/surveys", headers=auth(1), json=payload())).json()["data"]["slug"]
    path = f"/api/v1/surveys/{slug}"
    guest = {"X-Guest-Session-Id": "migration-browser"}
    await client.post(path + "/responses", headers=guest, json={"answers": [1, 2]})
    assert (await client.post("/api/v1/surveys/migrate", headers=guest)).status_code == 401
    migrated = await client.post("/api/v1/surveys/migrate", headers={**auth(1), **guest})
    assert migrated.json()["data"]["migrated_count"] == 1
    assert (await client.get(path, headers=auth(1))).json()["data"]["my_answers"] == [1, 2]
    assert (await client.post("/api/v1/surveys/migrate", headers={**auth(1), **guest})).json()["data"]["migrated_count"] == 0
    await client.post(path + "/responses", headers=guest, json={"answers": [0, 0]})
    await client.post("/api/v1/surveys/migrate", headers={**auth(1), **guest})
    detail = (await client.get(path, headers=auth(1))).json()["data"]
    assert detail["my_answers"] == [1, 2] and detail["participant_count"] == 1


@pytest.mark.asyncio
async def test_unlisted_scope_and_author_results(api) -> None:
    client, _ = api
    assert (await client.post("/api/v1/surveys", json=payload())).status_code == 401
    created = await client.post("/api/v1/surveys", headers=auth(1), json=payload("unlisted"))
    assert created.status_code == 201, created.text
    slug = created.json()["data"]["slug"]
    assert len(slug) >= 32
    assert (await client.get("/api/v1/surveys")).json()["data"]["items"] == []
    assert (await client.get("/api/v1/surveys?q=우리&category=travel&sort=popular")).json()["data"]["items"] == []
    assert (await client.get("/api/v1/surveys?scope=created")).status_code == 401
    assert (await client.get("/api/v1/surveys?scope=created", headers=auth(2))).json()["data"]["items"] == []
    assert len((await client.get("/api/v1/surveys?scope=created", headers=auth(1))).json()["data"]["items"]) == 1
    detail = (await client.get(f"/api/v1/surveys/{slug}")).json()["data"]
    assert detail["results"] is None and detail["my_answers"] is None
    author = (await client.get(f"/api/v1/surveys/{slug}", headers=auth(1))).json()["data"]
    assert author["results"] == [[0, 0], [0, 0, 0]]


@pytest.mark.asyncio
async def test_answer_and_comparison_consent(api) -> None:
    client, _ = api
    slug = (await client.post("/api/v1/surveys", headers=auth(1), json=payload())).json()["data"]["slug"]
    path = f"/api/v1/surveys/{slug}"
    first = {"X-Guest-Session-Id": "guest-one"}
    second = {"X-Guest-Session-Id": "guest-two"}
    for answers in ([0], [0, 3], [2, 0], [True, 0], [-1, 0]):
        assert (await client.post(path + "/responses", headers=first, json={"answers": answers})).status_code in (400, 422)
    assert (await client.post(path + "/share", headers=first, json={"enabled": True})).status_code == 400
    result = (await client.post(path + "/responses", headers=first, json={"answers": [0, 1]})).json()["data"]
    assert result["share_token"] is None and result["participant_count"] == 1
    token = (await client.post(path + "/share", headers=first, json={"enabled": True})).json()["data"]["share_token"]
    assert (await client.get(path, params={"compare": token}, headers=second)).json()["data"]["friend_answers"] is None
    await client.post(path + "/responses", headers=second, json={"answers": [1, 1]})
    compared = (await client.get(path, params={"compare": token}, headers=second)).json()["data"]
    assert compared["friend_answers"] == [0, 1] and compared["results"] == [[1, 1], [0, 2, 0]]
    author = (await client.get(path, headers=auth(1))).json()["data"]
    assert author["my_answers"] is None and author["friend_answers"] is None and author["share_token"] is None
    await client.post(path + "/share", headers=first, json={"enabled": False})
    assert (await client.get(path, params={"compare": token}, headers=second)).status_code == 404
    token = (await client.post(path + "/share", headers=first, json={"enabled": True})).json()["data"]["share_token"]
    changed = (await client.post(path + "/responses", headers=first, json={"answers": [1, 0]})).json()["data"]
    assert changed["participant_count"] == 2 and changed["share_token"] is None
    assert changed["results"] == [[0, 2], [1, 1, 0]]
    assert (await client.get(path, params={"compare": token}, headers=second)).status_code == 404


@pytest.mark.asyncio
async def test_validation_categories_and_pagination(api) -> None:
    client, _ = api
    for changes in ({"category": "bad"}, {"questions": []}, {"questions": [{"title": "질문", "options": ["같음", " 같음 "]}]}, {"visibility": "private"}):
        assert (await client.post("/api/v1/surveys", headers=auth(1), json={**payload(), **changes})).status_code == 422
    for i in range(17):
        assert (await client.post("/api/v1/surveys", headers=auth(1), json={**payload(), "title": f"여행 질문 {i}"})).status_code == 201
    first = (await client.get("/api/v1/surveys?category=travel")).json()["data"]
    second = (await client.get(f"/api/v1/surveys?category=travel&offset={first['next_offset']}")).json()["data"]
    assert len(first["items"]) == 15 and len(second["items"]) == 2 and second["next_offset"] is None
    assert not ({i["slug"] for i in first["items"]} & {i["slug"] for i in second["items"]})
