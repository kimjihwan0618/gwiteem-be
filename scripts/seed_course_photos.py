"""지정한 개발용 코스 3개의 장소 사진을 실제 API로 등록한다. --apply 필요."""
import argparse
import asyncio
import base64
from pathlib import Path
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.core.config import settings
from app.core.security import create_access_token
from app.models.course import Course
from app.models.user import User
from app.schemas.course import CourseWrite, PlaceWrite

TARGETS = [
    ('성수에서 보내는 초록빛 오후', 0, 'course-park.jpg'),
    ('여의도 강바람 나들이', 2, 'course-river.jpg'),
    ('대전 도심 문화 산책', 0, 'course-garden.jpg'),
]

async def main(apply: bool) -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    try:
        async with async_sessionmaker(engine)() as db:
            rows = (await db.execute(select(Course.id, Course.title, Course.author_id).join(User, Course.author_id == User.id).where(User.provider == 'demo', User.provider_id.in_([f'course-demo-v1-{n}' for n in range(1, 4)])))).all()
        async with httpx.AsyncClient(base_url='http://127.0.0.1:8000/api/v1', timeout=120) as client:
            for title, position, filename in TARGETS:
                row = next(r for r in rows if r.title == title)
                response = await client.get(f'/courses/{row.id}')
                response.raise_for_status()
                detail = response.json()['data']
                if detail['places'][position].get('has_photo'):
                    print('Already has place photo:', row.id)
                    continue
                if not apply:
                    print('Would attach photo:', row.id, position, filename)
                    continue
                data = (Path(__file__).parent / 'fixtures' / filename).read_bytes()
                body = {k: v for k, v in detail.items() if k in CourseWrite.model_fields}
                body['places'] = [{k: v for k, v in p.items() if k in PlaceWrite.model_fields} for p in detail['places']]
                body['places'][position]['photo'] = 'data:image/jpeg;base64,' + base64.b64encode(data).decode()
                body['cover_image'] = None
                response = await client.put(f'/courses/{row.id}', json=body, headers={'Authorization': 'Bearer ' + create_access_token(row.author_id)})
                response.raise_for_status()
                image = await client.get(f'/courses/{row.id}/places/{position}/photo')
                assert image.status_code == 200 and image.content == data
                print('Uploaded and verified:', row.id, position)
            photo_count = 0
            for row in rows:
                detail = (await client.get(f'/courses/{row.id}')).json()['data']
                photo_count += any(p.get('has_photo') for p in detail['places'])
            print(f'Courses with place photos: {photo_count}/{len(rows)}')
    finally:
        await engine.dispose()

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    asyncio.run(main(parser.parse_args().apply))
