"""回填作者/单位 + 修复历史评审归属 + 修正公共摘要向量。

1) 作者为空或单位为空的文献：从 Mongo 解析产物的首页块提取作者/单位；
2) 已审核通过的投稿：恢复 papers.owner_id = 投稿用户（私人库与公共库共存）；
3) 已通过文献的摘要向量 owner 改为 0，保证公共推荐命中。

运行（backend 目录）：
    .venv/bin/python scripts/backfill_front_matter.py
    .venv/bin/python scripts/backfill_front_matter.py --paper 38 [--force]
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import text  # noqa: E402

from app.integrations.es import get_es  # noqa: E402
from app.integrations.milvus import get_milvus  # noqa: E402
from app.integrations.mongo import get_mongo_client, get_mongo_db  # noqa: E402
from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.services.indexing import index_summary_vector  # noqa: E402
from app.services.parse.front_matter import extract_front_matter  # noqa: E402


def _authors_empty(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return True
    return not value


async def main(paper_id: int | None, force: bool) -> None:
    session_factory = get_sessionmaker()
    mongo_db = get_mongo_db()

    async with session_factory() as db:
        where = "id=:id" if paper_id else "1=1"
        params = {"id": paper_id} if paper_id else {}
        papers = (
            await db.execute(
                text(f"SELECT id, title, authors, venue FROM papers WHERE {where}"), params
            )
        ).all()

        updated = 0
        for paper in papers:
            need_authors = force or _authors_empty(paper.authors)
            need_venue = force or not paper.venue or paper.venue == "本地导入"
            if not (need_authors or need_venue):
                continue
            doc = await mongo_db["parse_results"].find_one({"paper_id": paper.id})
            if not doc or not doc.get("raw"):
                continue
            front = extract_front_matter(doc["raw"])
            authors = paper.authors
            if need_authors and front.get("authors"):
                authors = json.dumps([{"name": front["authors"]}], ensure_ascii=False)
            venue = paper.venue
            if need_venue and front.get("affiliation"):
                venue = front["affiliation"]
            await db.execute(
                text("UPDATE papers SET authors=:authors, venue=:venue WHERE id=:id"),
                {"authors": authors, "venue": venue, "id": paper.id},
            )
            await db.commit()
            updated += 1
            print(
                f"#{paper.id} {paper.title[:30]} → 作者={front.get('authors', '')[:40] or '-'} "
                f"| 单位={front.get('affiliation', '')[:40] or '-'}"
            )
            try:
                es = get_es()
                await es.update(
                    index="papers",
                    id=str(paper.id),
                    doc={"authors": front.get("authors") or "", "venue": venue},
                    ignore=[404],
                )
            except Exception:  # noqa: BLE001
                pass
        print(f"元数据回填：{updated} 篇")

        # 修复历史审核通过文献的归属（私人库与公共库共存）
        rows = (
            await db.execute(
                text(
                    "SELECT s.paper_id, s.user_id FROM paper_submissions s "
                    "WHERE s.status='approved'"
                )
            )
        ).all()
        for row in rows:
            result = await db.execute(
                text(
                    "UPDATE papers SET owner_id=:uid "
                    "WHERE id=:pid AND visibility='public'"
                ),
                {"uid": row.user_id, "pid": row.paper_id},
            )
            if result.rowcount:
                print(f"恢复归属：paper #{row.paper_id} → user {row.user_id}")
        await db.commit()

        # 公共文献（保留作者归属的）摘要向量 owner 改为 0
        public_papers = (
            await db.execute(
                text(
                    "SELECT id, title, ai_summary FROM papers "
                    "WHERE visibility='public' AND ai_summary IS NOT NULL "
                    "AND owner_id IS NOT NULL"
                )
            )
        ).all()
        for paper in public_papers:
            summary = paper.ai_summary
            if isinstance(summary, str):
                try:
                    summary = json.loads(summary)
                except (TypeError, ValueError):
                    continue
            if not isinstance(summary, dict):
                continue
            summary_text = " ".join(
                filter(None, [summary.get("one_line"), summary.get("contribution"), paper.title])
            )
            if summary_text:
                await index_summary_vector(paper.id, summary_text, owner_id=0)
                print(f"摘要向量转公共：paper #{paper.id}")

    await get_engine().dispose()
    try:
        es = get_es()
        await es.close()
    except Exception:  # noqa: BLE001
        pass
    try:
        get_milvus().close()
    except Exception:  # noqa: BLE001
        pass
    try:
        mongo = get_mongo_client()
        closer = mongo.close()
        if hasattr(closer, "__await__"):
            await closer
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="回填作者/单位与修复评审归属")
    parser.add_argument("--paper", type=int, default=None, help="只处理指定文献")
    parser.add_argument("--force", action="store_true", help="覆盖已有作者/单位")
    args = parser.parse_args()
    asyncio.run(main(args.paper, args.force))
