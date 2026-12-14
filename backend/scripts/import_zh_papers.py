"""导入中文种子论文：扫描 data/seed_zh/pdfs/*.pdf。

用法（backend 目录）：
    .venv/bin/python scripts/import_zh_papers.py
    .venv/bin/python scripts/import_zh_papers.py --metadata ../data/seed_zh/metadata.json

元数据优先级：metadata.json（按 pdf_file 匹配）> PDF 首页自动提取 > 文件名。
导入后自动创建 parse_jobs；运行解析 worker 完成切片/索引/AI 摘要：
    .venv/bin/python -m app.worker.parse_worker

自动提取为启发式（标题/摘要/关键词/年份），中文期刊排版差异较大，
建议对质量要求高的论文用 metadata.json 指定元数据。
"""
import argparse
import asyncio
import json
import re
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
from app.services.paper_meta import guess_category  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT.parent / "data" / "seed_zh"
PDF_DIR = DATA_DIR / "pdfs"
DEFAULT_METADATA = DATA_DIR / "metadata.json"

_CJK_RE = re.compile(r"[一-鿿]")


def detect_lang(text: str) -> str:
    cjk = len(_CJK_RE.findall(text))
    if cjk >= 40:
        return "zh"
    if cjk > 0:
        return "mixed"
    return "en"


def extract_first_page(pdf_path: Path) -> dict:
    """从首页启发式提取标题/摘要/关键词/年份。"""
    try:
        doc = pymupdf.open(pdf_path)
        page_text = doc.load_page(0).get_text("text")
        doc.close()
    except Exception:  # noqa: BLE001
        return {"title": "", "abstract": None, "keywords": [], "year": None}

    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    title = ""
    pre: list[str] = []
    for line in lines:
        if re.search(r"摘\s*要|Abstract|abstract", line):
            break
        pre.append(line)
        if len(pre) >= 3:
            break
    if pre:
        title = pre[0]
        if len(title) < 20 and len(pre) >= 2 and not re.search(
            r"作者|单位|大学|学院|研究所|University|Institute", pre[1]
        ):
            title = f"{pre[0]} {pre[1]}"

    abstract_match = re.search(
        r"摘\s*要[:：]?\s*(.+?)(?:关\s*键\s*词|关键词|Abstract|中图分类号)", page_text, re.S
    )
    abstract = (
        re.sub(r"\s+", " ", abstract_match.group(1)).strip()[:4000]
        if abstract_match
        else None
    )

    keywords: list[str] = []
    keyword_match = re.search(
        r"关\s*键\s*词[:：]?\s*(.+?)(?:中图分类号|Abstract|DOI|\n\n)", page_text, re.S
    )
    if keyword_match:
        raw = re.sub(r"\s+", " ", keyword_match.group(1))
        keywords = [item.strip() for item in re.split(r"[；;，,、]", raw) if item.strip()][:10]

    year_match = re.search(r"(20\d{2})", page_text)
    year = int(year_match.group(1)) if year_match else None

    return {"title": title, "abstract": abstract, "keywords": keywords, "year": year}


def make_cover(pdf_path: Path) -> bytes | None:
    try:
        doc = pymupdf.open(pdf_path)
        page = doc.load_page(0)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4))
        data = pix.tobytes("png")
        doc.close()
        return data
    except Exception:  # noqa: BLE001
        return None


def load_metadata(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = [data]
    return {item.get("pdf_file"): item for item in data if isinstance(item, dict)}


async def import_all(metadata_path: Path) -> None:
    settings = get_settings()
    minio = get_minio()
    ensure_buckets(settings, minio)

    if not PDF_DIR.exists():
        print(f"找不到目录：{PDF_DIR}\n请把中文 PDF 放到该目录后重试。")
        return

    pdfs = sorted(PDF_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"{PDF_DIR} 下没有 PDF 文件。")
        return

    metadata_map = load_metadata(metadata_path)
    async with get_sessionmaker()() as db:
        cats = {c.slug: c.id for c in await db.scalars(select(Category))}
        existing_titles = set(
            (await db.scalars(select(Paper.title))).all()
        )

        imported = 0
        skipped = 0
        for index, pdf_path in enumerate(pdfs, 1):
            print(f"[{index}/{len(pdfs)}] {pdf_path.name}")
            meta = metadata_map.get(pdf_path.name, {})
            extracted = extract_first_page(pdf_path)

            title = (meta.get("title") or extracted["title"] or pdf_path.stem).strip()
            if title in existing_titles:
                print("  标题已存在，跳过")
                skipped += 1
                continue

            abstract = meta.get("abstract") or extracted["abstract"]
            keywords = meta.get("keywords") or extracted["keywords"]
            year = meta.get("year") or extracted["year"]
            venue = meta.get("venue") or "本地导入"
            category_slug = meta.get("category_slug") or guess_category(
                f"{title} {abstract or ''} {' '.join(keywords)}"
            )
            lang = meta.get("lang") or detect_lang(f"{title} {abstract or ''}")
            authors = [
                {"name": name if isinstance(name, str) else str(name)}
                for name in (meta.get("authors") or [])
            ]

            pdf_key = f"papers/{uuid.uuid4().hex}.pdf"
            await asyncio.to_thread(
                minio.fput_object,
                settings.minio_bucket_pdfs,
                pdf_key,
                str(pdf_path),
                content_type="application/pdf",
            )

            cover_key = None
            cover_bytes = make_cover(pdf_path)
            if cover_bytes:
                import io

                cover_key = f"papers/{uuid.uuid4().hex}.png"
                await asyncio.to_thread(
                    minio.put_object,
                    settings.minio_bucket_covers,
                    cover_key,
                    io.BytesIO(cover_bytes),
                    len(cover_bytes),
                    content_type="image/png",
                )

            paper = Paper(
                title=title[:500],
                authors=authors,
                venue=venue,
                year=year,
                lang=lang,
                abstract=abstract,
                keywords=keywords,
                category_id=cats.get(category_slug),
                pdf_key=pdf_key,
                cover_key=cover_key,
                visibility="public",
                status="online",
                chunk_status="pending",
            )
            db.add(paper)
            await db.flush()
            await db.execute(
                text("INSERT INTO parse_jobs (paper_id, status) VALUES (:pid, 'queued')"),
                {"pid": paper.id},
            )
            await db.commit()
            existing_titles.add(title)
            imported += 1
            print(
                f"  已导入 #{paper.id} | 语言 {lang} | 分类 {category_slug} | 标题 {title[:40]}"
            )

    await get_engine().dispose()
    print(f"\n完成：导入 {imported} 篇，跳过 {skipped} 篇。")
    print("下一步：.venv/bin/python -m app.worker.parse_worker（或 --limit N）")


def main() -> None:
    parser = argparse.ArgumentParser(description="导入中文种子论文")
    parser.add_argument(
        "--metadata",
        default=str(DEFAULT_METADATA),
        help="metadata.json 路径（可选，按 pdf_file 匹配）",
    )
    args = parser.parse_args()
    asyncio.run(import_all(Path(args.metadata)))


if __name__ == "__main__":
    main()
