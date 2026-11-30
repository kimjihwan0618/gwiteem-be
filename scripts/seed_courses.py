"""발걸음 예시 10개와 각 댓글 3개를 생성한다. --apply 지정 시 저장한다."""
import argparse
import asyncio
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from dotenv import dotenv_values
from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings
from app.models.user import User
from app.models.course import Course, CoursePlace, CourseComment

CATALOG = [
    ("성수에서 보내는 초록빛 오후", "데이트", ["서울숲", "성수연방", "성수동 대림창고"], "공원 산책과 공간 구경을 이어 보는 코스예요."),
    ("북촌 골목과 궁궐 사이", "친구", ["국립현대미술관 서울", "북촌한옥마을", "창덕궁"], "전시와 골목 산책을 함께 담았어요."),
    ("서촌에서 천천히 걷는 하루", "혼자", ["경복궁", "통인시장", "박노수미술관"], "궁궐에서 시장과 작은 미술관으로 이어집니다."),
    ("여의도 강바람 나들이", "가족", ["더현대 서울", "여의도공원", "여의도한강공원"], "실내 구경 후 공원과 한강을 즐기는 동선이에요."),
    ("잠실 호수와 책 사이", "데이트", ["롯데월드몰", "석촌호수 동호", "서울책보고"], "호수 주변 산책과 책 구경을 엮었어요."),
    ("연남에서 홍대까지 골목 여행", "친구", ["경의선숲길 연남동", "경의선책거리", "홍익대학교 서울캠퍼스"], "골목과 책거리를 따라 걸어 보는 코스예요."),
    ("용산에서 만나는 전시와 공원", "혼자", ["국립중앙박물관", "용산가족공원", "아이파크몰 용산점"], "전시 감상과 공원 휴식을 함께 담았어요."),
    ("부산 바다를 따라 걷기", "친구", ["해운대해수욕장", "동백섬", "더베이101"], "바다 풍경을 이어서 보는 동선이에요."),
    ("수원 성곽과 행궁 산책", "가족", ["화성행궁", "수원화성 화홍문", "방화수류정"], "성곽 주변에서 풍경을 즐기는 코스예요."),
    ("대전 도심 문화 산책", "혼자", ["한밭수목원", "대전시립미술관", "엑스포다리"], "수목원과 미술관을 둘러보고 강변으로 이어집니다."),
]
NICKNAMES = ["느린오후", "모카산책", "주말수집가"]
COMMENTS = [
    ["서울숲 먼저 들르고 커피 마시면 딱이겠다", "성수연방도 같이 묶을 수 있네요. 주말 코스로 저장해요!", "점심 먹고 출발해도 여유 있을까요?"],
    ["전시 보고 북촌 걷는 순서가 마음에 들어요", "창덕궁까지 가려면 편한 신발 필수겠네요 ㅎㅎ", "미술관 전시 일정부터 찾아봐야겠어요"],
    ["통인시장에서 점심 해결하면 좋겠네요", "혼자 쉬는 날 이렇게 걸어보고 싶어요", "박노수미술관은 처음 알았어요. 저장!"],
    ["한강은 해 질 때 맞춰 가고 싶네요", "비 오면 더현대에서 시간을 좀 더 보내도 되겠어요", "가족이랑 갈 곳 찾고 있었는데 참고할게요"],
    ["책 구경까지 있는 코스라 좋네요", "호수 한 바퀴까지 돌면 꽤 걸을 것 같은데요?", "서울책보고 가보고 싶었는데 같이 들러야겠어요"],
    ["친구랑 약속 잡을 때 이 동선 써봐야겠어요", "중간에 카페 하나 넣어도 좋겠다", "책거리 구경하는 시간은 넉넉하게 잡고 싶네요"],
    ["박물관만 봐도 시간이 꽤 걸릴 것 같아요", "공원에서 잠깐 쉬고 마무리하면 좋겠네요", "전시 일정 확인하고 날짜 잡아볼게요"],
    ["바다 보고 싶을 때 꺼내봐야겠어요", "동백섬까지 이어지는 동선 마음에 들어요", "마지막 장소는 저녁에 가면 어떨까요?"],
    ["행궁동에서 밥 먹고 출발해도 괜찮겠네요", "부모님이랑 천천히 걸어보고 싶은 코스예요", "방화수류정에서 쉬는 시간도 넣어야겠어요"],
    ["수목원이랑 미술관을 같이 볼 수 있군요", "날씨 선선할 때 가려고 저장해둡니다", "엑스포다리까지 걸으면 하루 알차겠어요"],
]

async def seed(apply: bool) -> None:
    config = dotenv_values(Path(__file__).resolve().parents[2] / "gwiteem-fe" / ".env.local")
    key = config.get("KAKAO_MAP_REST_API_KEY")
    if not key:
        raise RuntimeError("카카오 REST API 키가 필요합니다.")
    resolved = []
    async with httpx.AsyncClient(timeout=15) as client:
        for title, purpose, queries, description in CATALOG:
            places = []
            for query in queries:
                response = await client.get("https://dapi.kakao.com/v2/local/search/keyword.json",
                    params={"query": query, "size": 1}, headers={"Authorization": f"KakaoAK {key}"})
                if response.status_code != 200:
                    raise RuntimeError(f"장소 검색 실패: {query} ({response.status_code})")
                rows = response.json()["documents"]
                if not rows:
                    raise RuntimeError(f"장소 검색 결과 없음: {query}")
                places.append(rows[0])
            if len({place["id"] for place in places}) != len(places):
                raise RuntimeError(f"중복 장소 확인 필요: {title}")
            resolved.append((title, purpose, places, description))
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    added_courses = added_comments = 0
    try:
        async with sessions() as db:
            await db.execute(text("SELECT pg_advisory_xact_lock(20261130, 10)"))
            users = []
            for number in range(1, 4):
                provider_id = f"course-demo-v1-{number}"
                user = await db.scalar(select(User).where(User.provider == "demo", User.provider_id == provider_id))
                if user is None:
                    user = User(provider="demo", provider_id=provider_id, nickname=NICKNAMES[number-1], email=None, password_hash=None)
                    db.add(user)
                    await db.flush()
                user.nickname = NICKNAMES[number-1]
                users.append(user)
            ids = []
            for index, (title, purpose, places, description) in enumerate(resolved):
                course = await db.scalar(select(Course).where(Course.title == title, Course.author_id.in_([user.id for user in users])))
                now = datetime.utcnow() - timedelta(hours=10-index)
                if course is None:
                    course = Course(author_id=users[index % len(users)].id, title=title,
                        description=description,
                        purpose=purpose, region="", budget="", duration_minutes=None,
                        status="published", revision=1, created_at=now, updated_at=now, published_at=now)
                    db.add(course)
                    await db.flush()
                    for position, place in enumerate(places):
                        db.add(CoursePlace(course_id=course.id, position=position, provider_id=place["id"],
                            name=place["place_name"], address=place["road_address_name"] or place["address_name"],
                            latitude=float(place["y"]), longitude=float(place["x"]),
                            note="방문 전 운영시간과 이용 조건을 확인해 주세요."))
                    added_courses += 1
                ids.append(course.id)
                old_comments = list((await db.scalars(select(CourseComment).where(CourseComment.course_id == course.id, CourseComment.user_id.in_([u.id for u in users]), CourseComment.parent_id.is_(None)).order_by(CourseComment.id))).all())
                for number, content in enumerate(COMMENTS[index]):
                    if number < len(old_comments):
                        old_comments[number].content = content
                        continue
                    exists = await db.scalar(select(CourseComment.id).where(CourseComment.course_id == course.id, CourseComment.content == content))
                    if exists is None:
                        db.add(CourseComment(course_id=course.id, user_id=users[(index+number+1) % len(users)].id,
                            content=content, created_at=now+timedelta(minutes=number+1), updated_at=now+timedelta(minutes=number+1)))
                        added_comments += 1
                await db.flush()
            counts = (await db.execute(select(CourseComment.course_id, func.count()).where(CourseComment.course_id.in_(ids)).group_by(CourseComment.course_id))).all()
            assert len(ids) == 10 and len(counts) == 10 and all(count >= 3 for _, count in counts)
            if apply:
                await db.commit()
            else:
                await db.rollback()
            print(f"{'저장' if apply else '미리보기'}: 코스 추가 {added_courses}개, 댓글 추가 {added_comments}개")
            print(f"검증: 더미 코스 {len(ids)}개, 코스당 댓글 최소 {min(count for _, count in counts)}개")
    finally:
        await engine.dispose()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    asyncio.run(seed(parser.parse_args().apply))
