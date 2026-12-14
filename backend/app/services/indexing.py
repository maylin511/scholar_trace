"""索引写入：chunk 向量（Milvus）、chunk 全文（ES）、文献元数据（ES）、摘要向量（Milvus）。

owner_id：私有文献使用上传者 user_id。
"""
import asyncio

from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.services.llm.models import embed_texts


def _es_body(resp):
    return getattr(resp, "body", resp)


def _milvus_delete_chunks(paper_id: int) -> None:
    client = get_milvus()
    client.delete(collection_name="chunk_vectors", filter=f"paper_id == {paper_id}")
    client.flush(collection_name="chunk_vectors")


def _milvus_insert_chunks(rows: list[dict]) -> None:
    if not rows:
        return
    client = get_milvus()
    client.insert(collection_name="chunk_vectors", data=rows)
    client.flush(collection_name="chunk_vectors")


def _milvus_upsert_summary(paper_id: int, owner_id: int, vector: list[float]) -> None:
    client = get_milvus()
    client.upsert(
        collection_name="paper_summary_vectors",
        data=[{"paper_id": paper_id, "owner_id": owner_id, "vector": vector}],
    )
    client.flush(collection_name="paper_summary_vectors")


async def index_chunks(
    paper_id: int,
    chunks: list[dict],
    owner_id: int = 0,
    visibility: str = "public",
) -> None:
    """chunks: [{id, content, section_title, lang}] → 向量化写 Milvus + bulk 写 ES。"""
    if not chunks:
        return

    await asyncio.to_thread(_milvus_delete_chunks, paper_id)

    texts = [c["content"] for c in chunks]
    vectors = await asyncio.to_thread(embed_texts, texts)

    rows = [
        {"chunk_id": c["id"], "paper_id": paper_id, "owner_id": owner_id, "vector": vector}
        for c, vector in zip(chunks, vectors)
    ]
    await asyncio.to_thread(_milvus_insert_chunks, rows)

    operations: list[dict] = []
    for chunk in chunks:
        operations.append({"index": {"_index": "paper_chunks", "_id": str(chunk["id"])}})
        operations.append(
            {
                "chunk_id": chunk["id"],
                "paper_id": paper_id,
                "owner_id": owner_id,
                "visibility": visibility,
                "lang": chunk.get("lang", "en"),
                "section_title": chunk.get("section_title"),
                "content": chunk["content"],
            }
        )
    es = get_es()
    # 先清理该论文的旧 chunk 文档，避免重试/重新解析后遗留重复数据
    try:
        await es.delete_by_query(
            index="paper_chunks",
            query={"term": {"paper_id": paper_id}},
            refresh=True,
            conflicts="proceed",
        )
    except Exception:  # noqa: BLE001
        pass
    resp = _es_body(await es.bulk(operations=operations, refresh=True))
    if resp.get("errors"):
        failed = [item for item in resp.get("items", []) if item.get("index", {}).get("error")]
        raise RuntimeError(f"ES bulk 写入失败 {len(failed)} 条：{failed[:1]}")


async def index_paper_meta(paper, category_slug: str | None, category_name: str | None) -> None:
    """写 papers 索引（供列表搜索 / 推荐候选过滤）。

    公共文献的 ES owner_id 一律为 0（即使保留了作者归属），
    保证公共检索过滤条件 owner_id=0 能命中。
    """
    authors = " ".join((a or {}).get("name", "") for a in (paper.authors or []))
    keywords = paper.keywords if isinstance(paper.keywords, list) else []
    owner_id = 0 if paper.visibility == "public" else (paper.owner_id or 0)
    es = get_es()
    await es.index(
        index="papers",
        id=str(paper.id),
        document={
            "paper_id": paper.id,
            "title": paper.title,
            "abstract": paper.abstract,
            "authors": authors,
            "venue": paper.venue,
            "year": paper.year,
            "lang": paper.lang,
            "category": category_slug,
            "keywords": " ".join(str(k) for k in keywords),
            "owner_id": owner_id,
            "visibility": paper.visibility,
        },
        refresh="wait_for",
    )


async def index_summary_vector(paper_id: int, text: str, owner_id: int = 0) -> None:
    vectors = await asyncio.to_thread(embed_texts, [text])
    if vectors:
        await asyncio.to_thread(_milvus_upsert_summary, paper_id, owner_id, vectors[0])
