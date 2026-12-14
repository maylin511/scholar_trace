"""导入种子论文：PDF/封面上传 MinIO，写入 papers，创建 parse_jobs（queued）。

前置：先运行 fetch_arxiv.py 生成 data/seed_en/manifest.json。
用法（backend 目录）：
    .venv/bin/python scripts/import_papers.py
"""
import asyncio
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

import pymupdf  # PyMuPDF  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.integrations.minio_client import ensure_buckets, get_minio  # noqa: E402
from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.models.category import Category  # noqa: E402
from app.models.paper import Paper  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT.parent / "data" / "seed_en" / "manifest.json"


def make_cover(pdf_path: Path, out_path: Path) -> bool:
    try:
        doc = pymupdf.open(pdf_path)
        page = doc.load_page(0)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4))
        pix.save(out_path)
        doc.close()
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  封面生成失败：{type(exc).__name__}: {exc}")
        return False


async def import_one(settings, minio, db, cats: dict[str, int], entry: dict) -> bool:
    pdf_path = MANIFEST.parent / entry["pdf_file"]
    if not pdf_path.exists():
        print(f"  缺少 PDF，跳过：{pdf_path}")
        return False

    exists = await db.scalar(select(Paper.id).where(Paper.arxiv_id == entry["arxiv_id"]))
    if exists:
        print(f"  已导入，跳过")
        return False

    pdf_key = f"papers/{uuid.uuid4().hex}.pdf"
    minio.fput_object(
        settings.minio_bucket_pdfs, pdf_key, str(pdf_path), content_type="application/pdf"
    )

    cover_key = None
    cover_tmp = pdf_path.with_suffix(".cover.png")
    if make_cover(pdf_path, cover_tmp):
        cover_key = f"papers/{uuid.uuid4().hex}.png"
        minio.fput_object(
            settings.minio_bucket_covers, cover_key, str(cover_tmp), content_type="image/png"
        )
        cover_tmp.unlink(missing_ok=True)

    paper = Paper(
        title=entry["title"],
        authors=entry.get("authors") or [],
        venue=entry.get("venue"),
        year=entry.get("year"),
        arxiv_id=entry["arxiv_id"],
        lang=entry.get("lang", "en"),
        abstract=entry.get("abstract"),
        keywords=[],
        category_id=cats.get(entry.get("category_slug")),
        pdf_key=pdf_key,
        cover_key=cover_key,
        visibility="public",
        status="online",
        chunk_status="pending",
    )
    db.add(paper)
    await db.flush()  # 拿到 paper.id
    await db.execute(
        text("INSERT INTO parse_jobs (paper_id, status) VALUES (:pid, 'queued')"),
        {"pid": paper.id},
    )
    await db.commit()
    print(f"  已导入 #{paper.id}")
    return True


async def main() -> None:
    if not MANIFEST.exists():
        print(f"找不到 {MANIFEST}\n请先运行：.venv/bin/python scripts/fetch_arxiv.py")
        return

    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    settings = get_settings()
    minio = get_minio()
    ensure_buckets(settings, minio)

    imported = 0
    async with get_sessionmaker()() as db:
        cats = {c.slug: c.id for c in await db.scalars(select(Category))}
        if not cats:
            print("提示：还没有分类，请先运行 scripts/seed_categories.py")

        for i, entry in enumerate(entries, 1):
            print(f"[{i}/{len(entries)}] {entry.get('arxiv_id')} {entry.get('title', '')[:60]}")
            try:
                if await import_one(settings, minio, db, cats, entry):
                    imported += 1
            except Exception as exc:  # noqa: BLE001
                await db.rollback()
                print(f"  导入失败：{type(exc).__name__}: {exc}")

    await get_engine().dispose()
    print(f"\n完成：本次导入 {imported} 篇")


if __name__ == "__main__":
    asyncio.run(main())
