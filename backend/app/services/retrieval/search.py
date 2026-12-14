"""混合检索：ES（BM25 精确）∥ Milvus（向量语义）→ RRF 融合 → bge-reranker 精排。"""
import asyncio
import json
import re

import httpx
from sqlalchemy import bindparam, text

from app.core.config import get_settings
from app.core.runtime_settings import get_runtime_settings
from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.integrations.mysql import get_sessionmaker
from app.services.llm.models import embed_texts

settings = get_settings()

_TITLE_CLEAN_RE = re.compile(r"[《》“”\"']")


def _json_load(value, default):
    """text() 查询 MySQL 的 JSON 列返回字符串，这里统一反序列化。"""
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _owner_expr(owner_ids: tuple[int, ...] | list[int]) -> str:
    ids = sorted({int(o) for o in owner_ids}) or [0]
    return "owner_id in [" + ",".join(str(o) for o in ids) + "]"


# ---------- 检索 ----------


async def es_chunk_search(query: str, top_k: int, owner_ids: list[int]) -> list[dict]:
    es = get_es()
    prefix = _safe_prefix(query)
    should = [
        {"match_phrase": {"content": {"query": prefix, "slop": 10}}},
        {"match_phrase": {"content.en": {"query": prefix, "slop": 10}}},
        {"match": {"content": {"query": query, "operator": "and"}}},
        {"match": {"content.en": {"query": query, "operator": "and"}}},
    ]
    filter_clause = {
        "bool": {
            "should": [{"term": {"owner_id": oid}} for oid in owner_ids],
            "minimum_should_match": 1,
        }
    }
    resp = await es.search(
        index="paper_chunks",
        query={
            "bool": {
                "should": should,
                "minimum_should_match": 1,
                "filter": [filter_clause],
            }
        },
        size=top_k,
    )
    body = getattr(resp, "body", resp)
    hits = body.get("hits", {}).get("hits", [])
    return [
        {
            "chunk_id": int(hit["_source"]["chunk_id"]),
            "paper_id": int(hit["_source"]["paper_id"]),
            "score": float(hit["_score"]),
        }
        for hit in hits
    ]


def milvus_chunk_search(query_vector: list[float], top_k: int, owner_ids: list[int]) -> list[dict]:
    client = get_milvus()
    results = client.search(
        collection_name="chunk_vectors",
        data=[query_vector],
        filter=_owner_expr(owner_ids),
        limit=top_k,
        output_fields=["chunk_id", "paper_id"],
        search_params={"metric_type": "IP", "params": {"ef": 64}},
    )
    hits = results[0] if results else []
    out = []
    for hit in hits:
        entity = hit.get("entity") or {}
        out.append(
            {
                "chunk_id": int(entity.get("chunk_id", hit.get("id"))),
                "paper_id": int(entity.get("paper_id", 0)),
                "score": float(hit.get("distance", 0.0)),
            }
        )
    return out


def _safe_prefix(query: str, limit: int = 240) -> str:
    """截取到词/句边界的安全前缀，避免半截 token 让 match_phrase 失效。"""
    query = query.strip()
    if len(query) <= limit:
        return query
    cut = query[:limit]
    idx = max(cut.rfind(" "), cut.rfind("。"), cut.rfind("."), cut.rfind("，"), cut.rfind(","))
    return cut[:idx] if idx > 60 else cut


def rrf_fuse(result_lists: list[list[dict]], k: int) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for results in result_lists:
        for rank, item in enumerate(results):
            chunk_id = item["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)


def rerank_scores(query: str, documents: list[str], top_n: int) -> list[tuple[int, float]]:
    url = settings.rerank_base_url.rstrip("/") + "/rerank"
    payload = {
        "model": settings.rerank_model,
        "query": query,
        "documents": documents,
        "top_n": top_n,
    }
    headers = {"Authorization": f"Bearer {settings.rerank_api_key}"}
    resp = httpx.post(url, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return [
        (int(item["index"]), float(item.get("relevance_score", 0.0)))
        for item in data.get("results", [])
    ]


async def fetch_chunk_details(chunk_ids: list[int]) -> list[dict]:
    if not chunk_ids:
        return []
    session_factory = get_sessionmaker()
    stmt = text(
        "SELECT c.id, c.paper_id, c.content, c.page_from, c.page_to, c.section_title, "
        "p.title AS paper_title, p.year, p.authors, p.lang "
        "FROM paper_chunks c JOIN papers p ON p.id = c.paper_id "
        "WHERE c.id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    async with session_factory() as db:
        rows = (await db.execute(stmt, {"ids": chunk_ids})).all()
    order = {chunk_id: index for index, chunk_id in enumerate(chunk_ids)}
    docs = []
    for row in sorted(rows, key=lambda r: order.get(r.id, 10_000)):
        docs.append(
            {
                "id": row.id,
                "paper_id": row.paper_id,
                "content": row.content,
                "page_from": row.page_from,
                "page_to": row.page_to,
                "section_title": row.section_title,
                "paper_title": row.paper_title,
                "year": row.year,
                "authors": _json_load(row.authors, []),
                "lang": row.lang,
            }
        )
    return docs


async def hybrid_search_chunks(
    query: str,
    owner_ids: tuple[int, ...] = (0,),
    top_k: int = 30,
    rerank_top_n: int = 20,
    keep: int | None = None,
    skip_rerank: bool = False,
) -> tuple[list[dict], dict]:
    """双路召回 + RRF + 重排。

    skip_rerank=True 时（原文照抄场景）跳过 bge-reranker——
    该模型面向“短查询找长文档”，对长原文查询打分不可靠，此时按 ES 精确分排序。
    """
    # 管理端可热更新检索参数（settings 表，30 秒缓存）
    runtime = await get_runtime_settings()
    top_k = int(runtime.get("retrieval_top_k") or top_k)
    rrf_k = int(runtime.get("rrf_k") or settings.rrf_k)
    rerank_top_n = int(runtime.get("rerank_top_n") or rerank_top_n)

    keep = keep or settings.rerank_keep
    keep = int(runtime.get("rerank_keep") or keep)
    query_vector = (await asyncio.to_thread(embed_texts, [query]))[0]

    es_results, milvus_results = await asyncio.gather(
        es_chunk_search(query, top_k, list(owner_ids)),
        asyncio.to_thread(milvus_chunk_search, query_vector, top_k, list(owner_ids)),
    )

    fused = rrf_fuse([es_results, milvus_results], rrf_k)
    candidate_ids = [chunk_id for chunk_id, _ in fused[:rerank_top_n]]
    chunks = await fetch_chunk_details(candidate_ids)
    stats = {"es": len(es_results), "milvus": len(milvus_results), "fused": len(fused)}
    if not chunks:
        return [], stats

    if skip_rerank:
        es_scores = {hit["chunk_id"]: hit["score"] for hit in es_results}
        order_map = {chunk_id: index for index, chunk_id in enumerate(candidate_ids)}
        ordered = sorted(
            chunks,
            key=lambda c: (-es_scores.get(c["id"], 0.0), order_map.get(c["id"], 10_000)),
        )
        results = []
        for item in ordered[:keep]:
            data = dict(item)
            data["rerank_score"] = es_scores.get(item["id"])
            results.append(data)
        return results, stats

    order = await asyncio.to_thread(
        rerank_scores, query, [chunk["content"] for chunk in chunks], min(keep, len(chunks))
    )
    results = []
    for index, score in order:
        if index < 0 or index >= len(chunks):
            continue
        item = dict(chunks[index])
        item["rerank_score"] = score
        results.append(item)
    return results, stats


# ---------- 文献推荐 ----------


async def fetch_paper_cards(
    paper_ids: list[int], owner_ids: tuple[int, ...] = (0,)
) -> list[dict]:
    if not paper_ids:
        return []
    session_factory = get_sessionmaker()
    stmt = text(
        "SELECT id, title, authors, year, venue, lang, abstract, ai_summary "
        "FROM papers WHERE id IN :ids AND status='online' "
        "AND (visibility='public' OR owner_id IN :owners)"
    ).bindparams(bindparam("ids", expanding=True), bindparam("owners", expanding=True))
    async with session_factory() as db:
        rows = (await db.execute(stmt, {"ids": paper_ids, "owners": list(owner_ids)})).all()
    by_id = {row.id: row for row in rows}
    cards = []
    for paper_id in paper_ids:
        row = by_id.get(paper_id)
        if row is None:
            continue
        ai_summary = _json_load(row.ai_summary, None)
        summary = None
        if isinstance(ai_summary, dict):
            summary = ai_summary.get("one_line")
        if not summary and row.abstract:
            summary = row.abstract.strip().replace("\n", " ")[:160]
        cards.append(
            {
                "paper_id": row.id,
                "title": row.title,
                "authors": _json_load(row.authors, []),
                "year": row.year,
                "venue": row.venue,
                "lang": row.lang,
                "summary": summary,
            }
        )
    return cards


async def _es_paper_search(
    query: str, top_k: int, owner_ids: tuple[int, ...] = (0,)
) -> list[int]:
    es = get_es()
    resp = await es.search(
        index="papers",
        query={
            "bool": {
                "should": [
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^3", "title.en^3", "abstract", "keywords", "authors^1.5"],
                        }
                    }
                ],
                "minimum_should_match": 1,
                "filter": [{"terms": {"owner_id": list(owner_ids)}}],
            }
        },
        size=top_k,
    )
    body = getattr(resp, "body", resp)
    return [int(hit["_source"]["paper_id"]) for hit in body.get("hits", {}).get("hits", [])]


async def recommend_papers(
    query: str, top_k: int = 5, owner_ids: tuple[int, ...] = (0,)
) -> list[dict]:
    query_vector = (await asyncio.to_thread(embed_texts, [query]))[0]

    def _search() -> list[int]:
        client = get_milvus()
        results = client.search(
            collection_name="paper_summary_vectors",
            data=[query_vector],
            filter=_owner_expr(owner_ids),
            limit=top_k,
            output_fields=["paper_id"],
            search_params={"metric_type": "IP", "params": {"ef": 64}},
        )
        hits = results[0] if results else []
        return [int(hit.get("entity", {}).get("paper_id", hit.get("id"))) for hit in hits]

    paper_ids = await asyncio.to_thread(_search)
    if not paper_ids:
        paper_ids = await _es_paper_search(query, top_k, owner_ids)
    return await fetch_paper_cards(paper_ids, owner_ids)


# ---------- 单篇论文内检索 / 按标题定位论文 ----------


async def search_chunks_in_paper(
    query: str, paper_id: int, owner_ids: tuple[int, ...] = (0,), top_k: int = 8, keep: int = 4
) -> list[dict]:
    query_vector = (await asyncio.to_thread(embed_texts, [query]))[0]

    def _search() -> list[int]:
        client = get_milvus()
        results = client.search(
            collection_name="chunk_vectors",
            data=[query_vector],
            filter=f"paper_id == {paper_id} and {_owner_expr(owner_ids)}",
            limit=top_k,
            output_fields=["chunk_id"],
            search_params={"metric_type": "IP", "params": {"ef": 64}},
        )
        hits = results[0] if results else []
        return [int(hit.get("entity", {}).get("chunk_id", hit.get("id"))) for hit in hits]

    chunk_ids = await asyncio.to_thread(_search)
    chunks = await fetch_chunk_details(chunk_ids)
    if not chunks:
        return []
    order = await asyncio.to_thread(
        rerank_scores, query, [chunk["content"] for chunk in chunks], min(keep, len(chunks))
    )
    results = []
    for index, score in order:
        if 0 <= index < len(chunks):
            item = dict(chunks[index])
            item["rerank_score"] = score
            results.append(item)
    return results


async def find_paper_by_title(
    title_hint: str, owner_ids: tuple[int, ...] = (0,)
) -> dict | None:
    """按用户/LLM 给出的标题定位论文（LIKE 模糊匹配，两轮放宽）。

    owner_ids 决定可见范围：当前用户的私有文献。
    """
    cleaned = _TITLE_CLEAN_RE.sub("", title_hint or "").strip()
    if not cleaned:
        return None

    session_factory = get_sessionmaker()
    async with session_factory() as db:
        for pattern in (f"%{cleaned[:80]}%", f"%{' '.join(cleaned.split()[:6])}%"):
            row = (
                await db.execute(
                    text(
                        "SELECT id, title, ai_summary, abstract, authors, year, venue, lang "
                        "FROM papers WHERE status='online' "
                        "AND (visibility='public' OR owner_id IN :owners) "
                        "AND title LIKE :t ORDER BY id LIMIT 1"
                    ).bindparams(bindparam("owners", expanding=True)),
                    {"t": pattern, "owners": list(owner_ids)},
                )
            ).first()
            if row is not None:
                return {
                    "id": row.id,
                    "title": row.title,
                    "ai_summary": _json_load(row.ai_summary, None),
                    "abstract": row.abstract,
                    "authors": _json_load(row.authors, []),
                    "year": row.year,
                    "venue": row.venue,
                    "lang": row.lang,
                }
    return None
