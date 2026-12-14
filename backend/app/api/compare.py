"""双文献结构化对比：基于两篇论文的摘要 + AI 摘要生成五维对比表。"""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user_optional, get_db
from app.models.paper import Paper
from app.models.user import User
from app.schemas.compare import CompareRequest
from app.services.llm.answers import compose_compare

router = APIRouter(tags=["compare"])


def _paper_dict(paper: Paper) -> dict:
    summary = paper.ai_summary if isinstance(paper.ai_summary, dict) else None
    return {
        "id": paper.id,
        "title": paper.title,
        "abstract": paper.abstract,
        "ai_summary": summary,
        "authors": paper.authors or [],
        "year": paper.year,
        "venue": paper.venue,
    }


def _paper_basic(paper: Paper) -> dict:
    return {
        "id": paper.id,
        "title": paper.title,
        "authors": paper.authors or [],
        "year": paper.year,
        "venue": paper.venue,
        "lang": paper.lang,
    }


@router.post("/compare")
async def compare_papers(
    payload: CompareRequest,
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    if len(set(payload.paper_ids)) != 2:
        raise HTTPException(status_code=400, detail="请选择两篇不同的文献")

    papers: list[Paper] = []
    for paper_id in payload.paper_ids:
        paper = await db.get(Paper, paper_id)
        if paper is None or paper.status != "online":
            raise HTTPException(status_code=404, detail=f"文献 {paper_id} 不存在")
        if paper.visibility != "public" and (user is None or paper.owner_id != user.id):
            raise HTTPException(status_code=404, detail=f"文献 {paper_id} 不存在")
        papers.append(paper)

    table, summary = await asyncio.to_thread(
        compose_compare, _paper_dict(papers[0]), _paper_dict(papers[1])
    )
    return {
        "paper_a": _paper_basic(papers[0]),
        "paper_b": _paper_basic(papers[1]),
        "table": table,
        "summary": summary,
    }
