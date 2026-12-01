"""전환 전 속마음 테이블만 로컬 백업하고 보존 대상의 수를 기록한다."""
import asyncio
import json
from datetime import datetime
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings


async def main() -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    tables = ("choice_questions", "choice_reasons", "choice_votes", "choice_likes", "choice_comments", "choice_comment_likes", "choice_replies")
    async with engine.connect() as connection:
        data = {table: [dict(row) for row in (await connection.execute(text(f"SELECT * FROM {table}"))).mappings()] for table in tables}
        preserved = {table: (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one() for table in ("users", "courses", "course_places")}
    folder = Path(".database-backups")
    folder.mkdir(exist_ok=True)
    path = folder / f"choices-before-surveys-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps({"tables": data, "preserved_counts": preserved}, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps({"backup": str(path), "legacy_counts": {k: len(v) for k, v in data.items()}, "preserved_counts": preserved}))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
