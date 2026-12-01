"""카테고리별 예시 질문 묶음을 하나씩, 중복 없이 추가한다."""
import asyncio
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import AsyncSessionLocal, engine
from app.models.survey import Survey


async def seed_surveys(db: AsyncSession) -> None:
    catalog = json.loads((Path(__file__).resolve().parents[1] / "app/db/migrations/data/surveys_v1.json").read_text(encoding="utf-8"))
    for entry in catalog:
        slug = f"example-{entry['category']}"
        if await db.scalar(select(Survey.id).where(Survey.slug == slug)) is None:
            db.add(Survey(**entry, slug=slug, visibility="public", author_id=None, is_demo=True))
    await db.flush()


async def main() -> None:
    async with AsyncSessionLocal() as db:
        await seed_surveys(db)
        await db.commit()
    await engine.dispose()
    print("카테고리별 예시 질문 묶음을 확인했습니다.")


if __name__ == "__main__":
    asyncio.run(main())
