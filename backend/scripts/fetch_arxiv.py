"""从 arXiv 抓取论文元数据并下载 PDF（英文种子数据）。

用法（backend 目录）：
    .venv/bin/python scripts/fetch_arxiv.py                          # 默认约 60 篇
    .venv/bin/python scripts/fetch_arxiv.py --counts '{"rag": 2}'    # 自定义数量（测试用）

产物：
    data/seed_en/manifest.json         # 元数据清单
    data/seed_en/pdfs/{arxiv_id}.pdf   # PDF 文件

注意：arXiv 使用规范要求访问间隔 >= 3 秒，脚本已内置限速。
"""
import argparse
import json
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]        # backend/
DATA_DIR = ROOT.parent / "data" / "seed_en"       # 项目根 data/seed_en
PDF_DIR = DATA_DIR / "pdfs"

ATOM = {"a": "http://www.w3.org/2005/Atom"}
API = "https://export.arxiv.org/api/query"

TOPICS = {
    "rag": {
        "query": 'all:"retrieval augmented generation" OR all:"retrieval-augmented generation"',
        "count": 20,
    },
    "agent": {"query": 'all:"LLM agent" OR all:"language model agent"', "count": 12},
    "multimodal": {"query": 'all:"multimodal large language model"', "count": 9},
    "evaluation": {"query": 'all:"large language model evaluation"', "count": 9},
    "finetune": {
        "query": 'all:"instruction tuning" OR all:"parameter-efficient fine-tuning"',
        "count": 6,
    },
    "misc": {"query": 'ti:survey AND all:"large language model"', "count": 4},
}


def fetch_topic(client: httpx.Client, slug: str, query: str, need: int, seen: set[str]) -> list[dict]:
    entries: list[dict] = []
    start = 0
    while len(entries) < need and start < need * 3:
        params = {
            "search_query": query,
            "start": start,
            "max_results": 50,
            "sortBy": "relevance",
        }
        resp = client.get(API, params=params, timeout=60)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        batch = root.findall("a:entry", ATOM)
        if not batch:
            break
        for e in batch:
            eid = (e.findtext("a:id", default="", namespaces=ATOM) or "").strip()
            arxiv_id = eid.rsplit("/abs/", 1)[-1] if "/abs/" in eid else eid
            base_id = arxiv_id.split("v")[0] if "v" in arxiv_id else arxiv_id
            if not arxiv_id or base_id in seen:
                continue
            seen.add(base_id)
            title = " ".join((e.findtext("a:title", default="", namespaces=ATOM) or "").split())
            abstract = " ".join((e.findtext("a:summary", default="", namespaces=ATOM) or "").split())
            published = e.findtext("a:published", default="", namespaces=ATOM) or ""
            authors = [
                {"name": (a.findtext("a:name", default="", namespaces=ATOM) or "").strip()}
                for a in e.findall("a:author", ATOM)
            ]
            entries.append(
                {
                    "arxiv_id": arxiv_id,
                    "title": title,
                    "authors": authors,
                    "year": int(published[:4]) if published[:4].isdigit() else None,
                    "venue": "arXiv",
                    "lang": "en",
                    "abstract": abstract,
                    "category_slug": slug,
                    "pdf_file": f"pdfs/{arxiv_id}.pdf",
                }
            )
            if len(entries) >= need:
                break
        start += 50
        time.sleep(3)  # arXiv 限速
    return entries


def download_pdf(client: httpx.Client, entry: dict) -> bool:
    pdf_path = DATA_DIR / entry["pdf_file"]
    if pdf_path.exists() and pdf_path.stat().st_size > 10_000:
        print("  已存在，跳过 PDF")
        return True
    url = f"https://arxiv.org/pdf/{entry['arxiv_id']}"
    try:
        with client.stream("GET", url, timeout=120, follow_redirects=True) as r:
            r.raise_for_status()
            with open(pdf_path, "wb") as f:
                for chunk in r.iter_bytes(65536):
                    f.write(chunk)
        print(f"  下载完成（{pdf_path.stat().st_size // 1024} KB）")
        return True
    except Exception as exc:
        print(f"  下载失败：{type(exc).__name__}: {exc}")
        pdf_path.unlink(missing_ok=True)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取 arXiv 种子论文")
    parser.add_argument("--counts", default=None, help='各主题数量 JSON，如 {"rag": 2}')
    args = parser.parse_args()

    counts = {slug: info["count"] for slug, info in TOPICS.items()}
    if args.counts:
        counts.update(json.loads(args.counts))

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    all_entries: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(
        headers={"User-Agent": "ScholarTrace/0.1 (seed script; contact: local-dev)"}
    ) as client:
        for slug, info in TOPICS.items():
            need = int(counts.get(slug, 0))
            if need <= 0:
                continue
            print(f"[{slug}] 抓取元数据（目标 {need} 篇）…")
            entries = fetch_topic(client, slug, info["query"], need, seen)
            print(f"[{slug}] 获得 {len(entries)} 篇")
            all_entries.extend(entries)
            time.sleep(3)

        print(f"\n共 {len(all_entries)} 篇，开始下载 PDF（间隔 2 秒）…")
        kept: list[dict] = []
        for i, entry in enumerate(all_entries, 1):
            print(f"[{i}/{len(all_entries)}] {entry['arxiv_id']} {entry['title'][:60]}")
            if download_pdf(client, entry):
                kept.append(entry)
            if i < len(all_entries):
                time.sleep(2)

    manifest_path = DATA_DIR / "manifest.json"
    if manifest_path.exists():
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        merged = {e["arxiv_id"]: e for e in old}
        for e in kept:
            merged[e["arxiv_id"]] = e
        kept = list(merged.values())
    manifest_path.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完成：{len(kept)} 篇写入 {manifest_path}")


if __name__ == "__main__":
    main()
