"""코스 마이그레이션과 게시글 권한·반응·댓글을 격리 DB에서 검증한다."""
import importlib

import pytest
from sqlalchemy import create_engine, inspect
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.db.base import Base
from app.tests.test_comments import api, auth  # 동일한 격리 DB fixture 재사용


def test_course_migration_roundtrip():
    module = importlib.import_module('app.db.migrations.versions.d73d2368e6c5_add_course_posts_places_reactions_')
    engine = create_engine('sqlite://')
    expected = {'courses', 'course_places', 'course_likes', 'course_bookmarks', 'course_comments', 'course_comment_likes'}
    with engine.begin() as connection:
        Base.metadata.create_all(connection, tables=[t for t in Base.metadata.sorted_tables if t.name not in expected])
        before = set(inspect(connection).get_table_names())
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
            assert set(inspect(connection).get_table_names()) == before | expected
            assert inspect(connection).get_unique_constraints('course_places')[0]['column_names'] == ['course_id', 'position']
            module.downgrade()
            assert set(inspect(connection).get_table_names()) == before
            module.upgrade()
            assert expected <= set(inspect(connection).get_table_names())
    engine.dispose()


def payload(status='published'):
    return {'title': '성수 산책', 'description': '추천 코스', 'region': '서울', 'purpose': '친구', 'status': status,
            'places': [{'provider_id': str(i), 'name': f'장소{i}', 'latitude': 37.5 + i / 100, 'longitude': 127.0} for i in (1, 2)]}


@pytest.mark.asyncio
async def test_publish_without_region_or_duration(api) -> None:
    """지역·시간 없이 공개·수정하되 최소 장소 수는 검증한다."""
    client, _ = api
    body = payload()
    body.pop('region')
    base = '/api/v1/courses'
    created = await client.post(base, json=body, headers=auth(1))
    assert created.status_code == 201, created.text
    path = f"{base}/{created.json()['data']['id']}"
    detail = (await client.get(path)).json()['data']
    assert detail['region'] == '' and detail['duration_minutes'] is None
    body.update(title='수정한 산책', revision=detail['revision'])
    updated = await client.put(path, json=body, headers=auth(1))
    assert updated.status_code == 200, updated.text
    body['revision'] += 1
    body['places'] = body['places'][:1]
    assert (await client.put(path, json=body, headers=auth(1))).status_code == 422
    assert (await client.post(base, json=body, headers=auth(1))).status_code == 422


@pytest.mark.asyncio
async def test_course_lifecycle(api):
    client, _ = api
    base = '/api/v1/courses'
    assert (await client.get(base)).json()['data']['items'] == []
    assert (await client.post(base, json=payload())).status_code == 401
    created = await client.post(base, json=payload('draft'), headers=auth(1))
    assert created.status_code == 201, created.text
    path = f"{base}/{created.json()['data']['id']}"
    assert (await client.get(path)).status_code == 404
    assert (await client.get(path, headers=auth(2))).status_code == 404
    assert (await client.get(base)).json()['data']['items'] == []
    assert len((await client.get(base + '?scope=mine', headers=auth(1))).json()['data']['items']) == 1
    assert (await client.put(path + '/reactions/like', headers=auth(1))).status_code == 400
    assert (await client.put(path, json=payload(), headers=auth(1))).status_code == 409
    body = payload() | {'revision': 1}
    assert (await client.put(path, json=body, headers=auth(1))).status_code == 200
    detail = (await client.get(path)).json()['data']
    assert detail['revision'] == 2 and len(detail['places']) == 2
    assert (await client.put(path, json=body, headers=auth(1))).status_code == 409
    assert (await client.delete(path, headers=auth(2))).status_code == 403
    assert (await client.put(path, json=body, headers=auth(2))).status_code == 403
    for kind in ('like', 'bookmark'):
        for _ in range(2):
            assert (await client.put(path + '/reactions/' + kind, headers=auth(2))).status_code == 200
    detail = (await client.get(path, headers=auth(2))).json()['data']
    assert detail['like_count'] == 1 and detail['is_liked'] and detail['is_saved']
    assert len((await client.get(base + '?scope=saved', headers=auth(2))).json()['data']['items']) == 1
    comments = path + '/comments'
    assert (await client.post(comments, json={'content': '   '}, headers=auth(2))).status_code == 422
    root = (await client.post(comments, json={'content': '좋아요'}, headers=auth(2))).json()['data']['id']
    reply = (await client.post(comments, json={'content': '감사해요', 'parent_id': root}, headers=auth(1))).json()['data']['id']
    assert (await client.post(comments, json={'content': '중첩', 'parent_id': reply}, headers=auth(1))).status_code == 400
    assert (await client.patch(f'{comments}/{root}', json={'content': '다른 사람'}, headers=auth(1))).status_code == 403
    assert (await client.patch(f'{comments}/{root}', json={'content': '수정'}, headers=auth(2))).status_code == 200
    assert (await client.put(f'{comments}/{root}/like', headers=auth(1))).status_code == 200
    rows = (await client.get(comments)).json()['data']
    assert rows['total_count'] == 2 and next(c for c in rows['items'] if c['id'] == root)['like_count'] == 1
    assert (await client.delete(f'{comments}/{root}', headers=auth(2))).status_code == 200
    assert (await client.get(comments)).json()['data']['total_count'] == 0
    assert (await client.delete(path, headers=auth(1))).status_code == 200
    assert (await client.get(path)).status_code == 404

@pytest.mark.asyncio
async def test_course_photo_permissions_and_updates(api, monkeypatch) -> None:
    """사진 저장·비공개 접근·유지·삭제와 잘못된 파일을 검증한다."""
    import base64
    from io import BytesIO
    from PIL import Image
    from app.external import course_photo_client as photos
    objects = {}
    async def upload(value, user_id):
        key = f"s3:courses/{user_id}/test.jpg"
        objects[key] = base64.b64decode(value.split(",", 1)[1])
        return key
    async def read(key):
        return objects[key]
    async def discard(key):
        objects.pop(key, None)
    monkeypatch.setattr(photos, "upload", upload)
    monkeypatch.setattr(photos, "read", read)
    monkeypatch.setattr(photos, "discard", discard)
    client, _ = api
    stream = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(stream, format="JPEG")
    data = stream.getvalue()
    cover = "data:image/jpeg;base64," + base64.b64encode(data).decode()
    body = payload("draft") | {"cover_image": cover}
    created = await client.post("/api/v1/courses", json=body, headers=auth(1))
    assert created.status_code == 201, created.text
    path = f"/api/v1/courses/{created.json()['data']['id']}"
    assert (await client.get(path + "/photo")).status_code == 404
    assert (await client.get(path + "/photo", headers=auth(2))).status_code == 404
    photo = await client.get(path + "/photo", headers=auth(1))
    assert photo.content == data and photo.headers["content-type"] == "image/jpeg"
    body = payload() | {"revision": 1}
    assert (await client.put(path, json=body, headers=auth(1))).status_code == 200
    detail = (await client.get(path)).json()["data"]
    assert detail["has_photo"] and "cover_image" not in detail
    assert (await client.get(path + "/photo")).content == data
    assert (await client.put(path, json=body | {"revision": 2, "cover_image": "data:image/jpeg;base64,invalid"}, headers=auth(1))).status_code == 422
    assert (await client.put(path, json=body | {"revision": 2, "cover_image": None}, headers=auth(1))).status_code == 200
    assert (await client.get(path + "/photo")).status_code == 404
    assert not (await client.get(path)).json()["data"]["has_photo"]
    assert objects == {}
