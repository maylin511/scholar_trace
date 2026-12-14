"""为公共库中缺少分类的文献按关键词启发式归类。

运行（backend 目录）：
    .venv/bin/python scripts/backfill_categories.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import text  # noqa: E402

from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.services.paper_meta import guess_category  # noqa: E402


async def main() -> None:
    async with get_sessionmaker()() as db:
        cats = {
            row.slug: row.id
            for row in (await db.execute(text("SELECT id, slug FROM categories"))).all()
        }
        rows = (
            await db.execute(
                text(
                    "SELECT id, title, abstract, keywords FROM papers "
                    "WHERE visibility='public' AND category_id IS NULL"
                )
            )
        ).all()
        if not rows:
            print("没有需要归类的公共文献")
        for row in rows:
            blob = f"{row.title} {row.abstract or ''} {row.keywords or ''}"
            slug = guess_category(blob)
            category_id = cats.get(slug) or cats.get("misc")
            if not category_id:
                print(f"#{row.id} 无法归类（分类表为空？）")
                continue
            await db.execute(
                text("UPDATE papers SET category_id=:cid WHERE id=:id"),
                {"cid": category_id, "id": row.id},
            )
            print(f"#{row.id} {row.title[:36]} → {slug}")
        await db.commit()
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
