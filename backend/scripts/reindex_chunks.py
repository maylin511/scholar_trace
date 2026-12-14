"""重建 ES `paper_chunks` 索引（修复重复文档 / 索引与 MySQL 不一致）。

以 MySQL 为唯一事实源：清空 ES paper_chunks 后按 MySQL 全量重写。
（Milvus 向量无需重建，它按 paper_id 删除重插，天然一致。）

运行（backend 目录）：
    .venv/bin/python scripts/reindex_chunks.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import text  # noqa: E402

from app.integrations.es import get_es  # noqa: E402
from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402


async def main() -> None:
    es = get_es()
    async with get_sessionmaker()() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT c.id, c.paper_id, c.content, c.section_title, p.lang "
                    "FROM paper_chunks c JOIN papers p ON p.id = c.paper_id"
                )
            )
        ).all()
    print(f"MySQL chunks: {len(rows)}")

    if not rows:
        print("没有可重建的数据")
        await es.close()
        await get_engine().dispose()
        return

    await es.delete_by_query(
        index="paper_chunks", query={"match_all": {}}, refresh=True, conflicts="proceed"
    )
    print("已清空 ES paper_chunks")

    operations: list[dict] = []
    for row in rows:
        operations.append({"index": {"_index": "paper_chunks", "_id": str(row.id)}})
        operations.append(
            {
                "chunk_id": row.id,
                "paper_id": row.paper_id,
                "owner_id": 0,
                "visibility": "public",
                "lang": row.lang,
                "section_title": row.section_title,
                "content": row.content,
            }
        )

    for i in range(0, len(operations), 1000):
        resp = await es.bulk(operations=operations[i : i + 1000], refresh=False)
        body = getattr(resp, "body", resp)
        if body.get("errors"):
            print(f"  批次 {i} 有写入失败")

    await es.indices.refresh(index="paper_chunks")
    count = (await es.count(index="paper_chunks"))["count"]
    print(f"ES paper_chunks 重建完成: {count}")

    await es.close()
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
