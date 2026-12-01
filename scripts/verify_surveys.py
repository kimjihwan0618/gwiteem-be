"""전환 후 예시 개수와 기존 속마음 정리 및 다른 도메인 보존을 확인한다."""
import asyncio
import json
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings


async def main() -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.connect() as connection:
        counts = {table: (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one() for table in ("users", "courses", "course_places", "choice_questions", "choice_votes", "choice_comments", "choice_replies", "choice_likes", "choice_reasons", "choice_comment_likes", "surveys")}
        categories = [dict(row) for row in (await connection.execute(text("SELECT category, count(*) AS count FROM surveys WHERE is_demo = true GROUP BY category ORDER BY category"))).mappings()]
        print(json.dumps({"counts": counts, "demo_categories": categories}))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
