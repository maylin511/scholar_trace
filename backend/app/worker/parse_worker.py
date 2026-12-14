"""解析 worker：parse_jobs → MinerU → 切片 → Milvus/ES 索引 → AI 摘要。

用法（backend 目录、venv 已激活）：
    python -m app.worker.parse_worker --limit 1    # 处理 1 个任务后退出（推荐先这样试）
    python -m app.worker.parse_worker              # 常驻循环，空闲每 10 秒轮询
"""
import argparse
import asyncio
import json
import re
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from app.core.config import get_settings
from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.integrations.minio_client import get_minio
from app.integrations.mongo import get_mongo_db
from app.integrations.mysql import get_engine, get_sessionmaker
from app.models.category import Category
from app.models.paper import Paper
from app.services.indexing import index_chunks, index_paper_meta, index_summary_vector
from app.services.llm.summarizer import generate_summary
from app.services.parse.chunker import (
    build_chunks,
    extract_abstract,
    extract_abstract_from_content_list,
    extract_doi_from_content_list,
    extract_header_info,
    extract_keywords_from_content_list,
)
from app.services.parse.front_matter import extract_front_matter, split_authors
from app.services.parse.mineru import MinerUClient

_CJK_RE = re.compile(r"[一-鿿]")


def _detect_lang(title: str, chunks: list[dict]) -> str:
    """按标题 + 前几个切片检测语言：zh / en / mixed。"""
    text = (title or "") + " " + " ".join(chunk["content"][:500] for chunk in chunks[:3])
    cjk = len(_CJK_RE.findall(text))
    letters = sum(1 for ch in text if ch.isalpha())
    if cjk >= 60 and cjk >= letters * 0.3:
        return "zh"
    if cjk >= 10:
        return "mixed"
    return "en"


async def claim_job():
    session_factory = get_sessionmaker()
    async with session_factory() as db:
        row = (
            await db.execute(
                text(
                    "SELECT id, paper_id FROM parse_jobs WHERE status = 'queued' "
                    "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
                )
            )
        ).first()
        if row is None:
            return None
        await db.execute(
            text(
                "UPDATE parse_jobs SET status='parsing', started_at=NOW(), attempts=attempts+1 "
                "WHERE id=:id"
            ),
            {"id": row.id},
        )
        await db.commit()
        return row.id, row.paper_id


async def run_job(job_id: int, paper_id: int) -> None:
    settings = get_settings()
    session_factory = get_sessionmaker()
    pdf_path: Path | None = None

    try:
        # 0) 读取文献快照
        async with session_factory() as db:
            paper = await db.get(Paper, paper_id)
            if paper is None:
                raise RuntimeError(f"paper {paper_id} 不存在")
            snapshot = {
                "id": paper.id,
                "title": paper.title,
                "abstract": paper.abstract,
                "lang": paper.lang,
                "category_id": paper.category_id,
                "visibility": paper.visibility,
                "owner_id": paper.owner_id,
                "authors": paper.authors or [],
                "venue": paper.venue,
                "year": paper.year,
                "keywords": paper.keywords or [],
                "doi": paper.doi,
                "pdf_key": paper.pdf_key,
            }
            await db.execute(
                text("UPDATE papers SET chunk_status='parsing' WHERE id=:id"), {"id": paper_id}
            )
            await db.commit()

        # 1) 优先复用 Mongo 中的解析产物（重试时跳过 MinerU，也省去 PDF 下载）
        collection = get_mongo_db()["parse_results"]
        cached = await collection.find_one({"paper_id": paper_id})
        if cached and cached.get("raw"):
            print("  [缓存] 复用 Mongo 解析产物，跳过 MinerU")
            content_list = cached["raw"]
        else:
            # 2) 从 MinIO 下载 PDF
            minio = get_minio()
            tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            tmp.close()
            pdf_path = Path(tmp.name)
            await asyncio.to_thread(
                minio.fget_object, settings.minio_bucket_pdfs, snapshot["pdf_key"], str(pdf_path)
            )

            # 3) MinerU 解析并落 Mongo（便于重新切片，无需重解析）
            print(f"  [MinerU] 解析中：{snapshot['title'][:60]}")
            result = await asyncio.to_thread(MinerUClient().extract_pdf, pdf_path)
            content_list = result["content_list"]
            await collection.update_one(
                {"paper_id": paper_id},
                {
                    "$set": {
                        "paper_id": paper_id,
                        "raw": content_list,
                        "markdown": result.get("markdown"),
                        "meta": {
                            "blocks": len(content_list),
                            "parsed_at": datetime.now(timezone.utc),
                        },
                    }
                },
                upsert=True,
            )

        # 4) 切片
        chunks = build_chunks(content_list)
        if not chunks:
            raise RuntimeError("切片结果为空（可能是扫描件或解析异常）")
        # 中文/英文/混合语言检测（用于列表筛选与双语文档）
        snapshot["lang"] = _detect_lang(snapshot["title"], chunks)
        print(f"  [切片] {len(chunks)} 个 chunk（语言：{snapshot['lang']}）")

        # 首页页眉提取：标题上方的期刊名 / 年份 / DOI（仅补充缺失的元数据）
        header = extract_header_info(content_list)

        # 首页版面提取：作者 / 单位（仅补充缺失的元数据）
        front = extract_front_matter(content_list)
        if front.get("authors"):
            name_list = split_authors(front["authors"])
            parsed_authors = [{"name": n} for n in name_list] if name_list else []
        else:
            parsed_authors = []
        effective_authors = snapshot["authors"] or parsed_authors
        effective_venue = snapshot["venue"]
        if (not effective_venue or effective_venue == "本地导入") and front.get("affiliation"):
            effective_venue = front["affiliation"]
        # 页眉中的期刊名优先级高于单位
        if (not effective_venue or effective_venue == "本地导入") and header.get("venue"):
            effective_venue = header["venue"]
        if parsed_authors and not snapshot["authors"]:
            print(f"  [作者] 从首页提取：{', '.join(a['name'] for a in parsed_authors[:5])}")
        if front.get("affiliation") and (not snapshot["venue"] or snapshot["venue"] == "本地导入"):
            print(f"  [单位] {front['affiliation'][:60]}")
        if header.get("venue") and effective_venue == header["venue"]:
            print(f"  [页眉] 期刊：{header['venue'][:60]}")
        if header.get("year"):
            print(f"  [页眉] 年份：{header['year']}")

        # 年份：优先用已有值，其次从页眉提取
        effective_year = snapshot.get("year")
        if not effective_year and header.get("year"):
            effective_year = header["year"]

        # 论文自身摘要：优先按块提取（兼容 "Abstract" 单独成块的版式），再退回 chunk 规则
        if not (snapshot.get("abstract") or "").strip():
            extracted = extract_abstract_from_content_list(content_list) or extract_abstract(chunks)
            if extracted:
                snapshot["abstract"] = extracted
                print(f"  [摘要] 从正文提取论文摘要（{len(extracted)} 字）")

        # 关键词提取（从首页 "关键词/Keywords" 块）
        effective_keywords = snapshot.get("keywords") or []
        if not effective_keywords:
            extracted_kw = extract_keywords_from_content_list(content_list)
            if extracted_kw:
                effective_keywords = extracted_kw
                print(f"  [关键词] 提取到 {len(extracted_kw)} 个：{', '.join(extracted_kw[:5])}")

        # DOI 提取（从首页文本块，含标题上方的页眉区域）
        effective_doi = snapshot.get("doi")
        if not effective_doi:
            extracted_doi = extract_doi_from_content_list(content_list)
            if extracted_doi:
                effective_doi = extracted_doi
                print(f"  [DOI] {extracted_doi}")

        # 5) 写 MySQL（先清旧数据）
        async with session_factory() as db:
            await db.execute(
                text("UPDATE papers SET chunk_status='indexing' WHERE id=:id"), {"id": paper_id}
            )
            await db.execute(
                text("DELETE FROM paper_chunks WHERE paper_id=:pid"), {"pid": paper_id}
            )
            for seq, chunk in enumerate(chunks):
                await db.execute(
                    text(
                        "INSERT INTO paper_chunks "
                        "(paper_id, seq, content, page_from, page_to, section_title, token_len) "
                        "VALUES (:pid, :seq, :content, :pf, :pt, :st, :tl)"
                    ),
                    {
                        "pid": paper_id,
                        "seq": seq,
                        "content": chunk["content"],
                        "pf": chunk["page_from"],
                        "pt": chunk["page_to"],
                        "st": chunk["section_title"],
                        "tl": chunk["token_len"],
                    },
                )
            await db.commit()
            rows = (
                await db.execute(
                    text("SELECT id, seq FROM paper_chunks WHERE paper_id=:pid ORDER BY seq"),
                    {"pid": paper_id},
                )
            ).all()
            seq_to_id = {row.seq: row.id for row in rows}

        chunk_docs = [
            {
                "id": seq_to_id[seq],
                "content": chunk["content"],
                "section_title": chunk["section_title"],
                "lang": snapshot["lang"],
            }
            for seq, chunk in enumerate(chunks)
        ]

        # 6) 向量 + 全文索引（按 owner 隔离：私有库 user_id）
        owner_id = snapshot["owner_id"] or 0
        print(f"  [索引] {len(chunk_docs)} 个 chunk → Milvus + ES（owner_id={owner_id}）")
        await index_chunks(
            paper_id,
            chunk_docs,
            owner_id=owner_id,
            visibility=snapshot["visibility"],
        )

        # 7) AI 结构化摘要（失败不阻塞索引，仅缺摘要）
        print("  [LLM] 生成结构化摘要…")
        excerpt = "\n\n".join(chunk["content"] for chunk in chunk_docs[:6])
        summary = None
        try:
            summary = await asyncio.to_thread(
                generate_summary, snapshot["title"], snapshot["abstract"], excerpt
            )
        except Exception as exc:  # noqa: BLE001
            print(f"  [警告] 摘要生成失败（跳过，可后续重新生成）：{type(exc).__name__}")

        # 8) 更新文献状态 + ES 元数据 + 摘要向量
        async with session_factory() as db:
            await db.execute(
                text(
                    "UPDATE papers SET chunk_status='ready', ai_summary=:s, lang=:lang, "
                    "abstract=COALESCE(NULLIF(abstract, ''), :abs), "
                    "authors=:authors, venue=COALESCE(NULLIF(venue, ''), :venue), "
                    "year=COALESCE(year, :year), "
                    "keywords=COALESCE(NULLIF(keywords, '[]'), :kw), "
                    "doi=COALESCE(NULLIF(doi, ''), :doi) WHERE id=:id"
                ),
                {
                    "s": json.dumps(summary, ensure_ascii=False) if summary else None,
                    "id": paper_id,
                    "lang": snapshot["lang"],
                    "abs": snapshot.get("abstract"),
                    "authors": json.dumps(effective_authors, ensure_ascii=False),
                    "venue": effective_venue,
                    "year": effective_year,
                    "kw": json.dumps(effective_keywords, ensure_ascii=False) if effective_keywords else None,
                    "doi": effective_doi,
                },
            )
            await db.commit()
            paper = await db.get(Paper, paper_id)
            category = await db.get(Category, paper.category_id) if paper.category_id else None
            await index_paper_meta(
                paper, category.slug if category else None, category.name if category else None
            )

        if summary:
            summary_text = " ".join(
                filter(
                    None,
                    [summary.get("one_line"), summary.get("contribution"), snapshot["title"]],
                )
            )
            await index_summary_vector(paper_id, summary_text, owner_id=owner_id)

        # 9) 任务完成
        async with session_factory() as db:
            await db.execute(
                text("UPDATE parse_jobs SET status='done', finished_at=NOW() WHERE id=:id"),
                {"id": job_id},
            )
            await db.commit()

        print(f"  [完成] paper #{paper_id}：{len(chunk_docs)} chunks，摘要={'✓' if summary else '✗'}")

    except Exception as exc:  # noqa: BLE001
        print(f"  [失败] paper #{paper_id}：{type(exc).__name__}: {exc}")
        traceback.print_exc(limit=3)
        async with session_factory() as db:
            await db.execute(
                text(
                    "UPDATE parse_jobs SET status='failed', error=:e, finished_at=NOW() WHERE id=:id"
                ),
                {"e": f"{type(exc).__name__}: {exc}"[:1000], "id": job_id},
            )
            await db.execute(
                text("UPDATE papers SET chunk_status='failed' WHERE id=:id"), {"id": paper_id}
            )
            await db.commit()
    finally:
        if pdf_path is not None:
            pdf_path.unlink(missing_ok=True)


async def worker_loop(limit: int | None, interval: float) -> None:
    processed = 0
    try:
        while True:
            job = await claim_job()
            if job is None:
                if limit is not None:
                    print("没有待处理任务，退出")
                    break
                await asyncio.sleep(interval)
                continue
            job_id, paper_id = job
            print(f"\n处理任务 #{job_id}（paper #{paper_id}）")
            await run_job(job_id, paper_id)
            processed += 1
            if limit is not None and processed >= limit:
                print(f"已处理 {processed} 个任务，退出")
                break
    finally:
        await get_engine().dispose()
        try:
            await get_es().close()
        except Exception:
            pass
        try:
            get_milvus().close()
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="解析 worker")
    parser.add_argument("--limit", type=int, default=None, help="处理 N 个任务后退出")
    parser.add_argument("--interval", type=float, default=10.0, help="空闲轮询间隔（秒）")
    args = parser.parse_args()
    asyncio.run(worker_loop(args.limit, args.interval))


if __name__ == "__main__":
    main()
