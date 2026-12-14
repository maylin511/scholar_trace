"""回填论文自身摘要：对已解析但 abstract 为空的文献，从已有 chunk 中提取。

运行（backend 目录）：
    .venv/bin/python scripts/backfill_abstracts.py            # 全部
    .venv/bin/python scripts/backfill_abstracts.py --paper 33 # 指定文献
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import text  # noqa: E402

from app.integrations.mongo import get_mongo_client, get_mongo_db  # noqa: E402
from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.services.parse.chunker import (  # noqa: E402
    extract_abstract,
    extract_abstract_from_content_list,
)


async def main(paper_id: int | None, force: bool) -> None:
    async with get_sessionmaker()() as db:
        if paper_id:
            where = "id=:id" if force else "id=:id AND (abstract IS NULL OR abstract='')"
            papers = (
                await db.execute(
                    text(f"SELECT id, title FROM papers WHERE {where}"),
                    {"id": paper_id},
                )
            ).all()
        else:
            papers = (
                await db.execute(
                    text(
                        "SELECT id, title FROM papers "
                        "WHERE (abstract IS NULL OR abstract='') "
                        "AND chunk_status='ready'"
                    )
                )
            ).all()

        if not papers:
            print("没有需要回填摘要的文献")
        for paper in papers:
            rows = (
                await db.execute(
                    text(
                        "SELECT content FROM paper_chunks WHERE paper_id=:pid "
                        "ORDER BY seq LIMIT 6"
                    ),
                    {"pid": paper.id},
                )
            ).all()
            chunks = [{"content": row.content} for row in rows]
            # 优先按 MinerU 块结构提取（兼容 "Abstract" 单独成块），再退回 chunk 规则
            abstract = None
            try:
                doc = await get_mongo_db()["parse_results"].find_one({"paper_id": paper.id})
                if doc and doc.get("raw"):
                    abstract = extract_abstract_from_content_list(doc["raw"])
            except Exception:  # noqa: BLE001
                abstract = None
            if not abstract:
                abstract = extract_abstract(chunks)
            if abstract:
                await db.execute(
                    text("UPDATE papers SET abstract=:a WHERE id=:id"),
                    {"a": abstract, "id": paper.id},
                )
                await db.commit()
                print(f"#{paper.id} {paper.title[:40]} → 已回填（{len(abstract)} 字）")
            else:
                print(f"#{paper.id} {paper.title[:40]} → 未找到摘要段落，跳过")

    await get_engine().dispose()
    try:
        mongo = get_mongo_client()
        closer = mongo.close()
        if hasattr(closer, "__await__"):
            await closer
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="回填论文摘要")
    parser.add_argument("--paper", type=int, default=None, help="只处理指定文献 id")
    parser.add_argument(
        "--force", action="store_true", help="即使已有摘要也重新提取（配合 --paper）"
    )
    args = parser.parse_args()
    asyncio.run(main(args.paper, args.force))
