"""写入初始分类（幂等）。

运行（backend 目录）：
    .venv/bin/python scripts/seed_categories.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import select  # noqa: E402

from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.models.category import Category  # noqa: E402

CATEGORIES = [
    ("RAG", "rag", 10),
    ("LLM Agent", "agent", 20),
    ("多模态", "multimodal", 30),
    ("评测与安全", "evaluation", 40),
    ("微调与对齐", "finetune", 50),
    ("综述与其他", "misc", 60),
    ("用户投稿", "user_submission", 65),
    ("写作与投稿", "writing", 70),
]


async def main() -> None:
    async with get_sessionmaker()() as db:
        for name, slug, sort in CATEGORIES:
            exists = await db.scalar(select(Category.id).where(Category.slug == slug))
            if exists:
                print(f"跳过已存在：{name} ({slug})")
                continue
            db.add(Category(name=name, slug=slug, sort=sort))
            print(f"新增分类：{name} ({slug})")
        await db.commit()
    await get_engine().dispose()
    print("分类初始化完成 ✅")


if __name__ == "__main__":
    asyncio.run(main())
