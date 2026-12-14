"""个人管理中心接口：当前用户的数据概览 / 文献管理 / 解析任务 / 问答记录。

所有接口仅需登录（非管理员可用），数据范围限定为当前用户拥有的文献 +
所在课题空间的共享文献。
"""
import asyncio
import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db
from app.integrations.mongo import get_mongo_db
from app.integrations.mysql import get_sessionmaker
from app.models.category import Category
from app.models.paper import Paper
from app.models.space import SpaceMember
from app.models.user import User
from app.services.indexing import index_paper_meta, index_summary_vector
from app.services.llm.summarizer import generate_summary

router = APIRouter(prefix="/me", tags=["me"])


async def _visible_paper_ids(db: AsyncSession, user_id: int) -> list[int]:
    """当前用户可见的文献 ID：自己拥有的 + 空间共享的。"""
    own = list(await db.scalars(select(Paper.id).where(Paper.owner_id == user_id)))
    space_ids = list(await db.scalars(
        select(SpaceMember.space_id).where(SpaceMember.user_id == user_id)
    ))
    shared: list[int] = []
    if space_ids:
        shared = list(await db.scalars(
            select(Paper.id).where(Paper.space_id.in_(space_ids))
        ))
    return list(set(own + shared))


# ---------- 数据概览 ----------


@router.get("/dashboard")
async def my_dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    uid = user.id
    visible_ids = await _visible_paper_ids(db, uid)

    async def scalar(sql: str, params: dict | None = None):
        return (await db.execute(text(sql), params or {})).scalar()

    # 文献统计
    own_count = 0
    shared_count = 0
    if visible_ids:
        id_list = ",".join(str(i) for i in visible_ids)
        papers_total = await scalar(f"SELECT COUNT(*) FROM papers WHERE id IN ({id_list})")
        papers_ready = await scalar(
            f"SELECT COUNT(*) FROM papers WHERE id IN ({id_list}) AND chunk_status='ready'"
        )
        papers_parsing = await scalar(
            f"SELECT COUNT(*) FROM papers WHERE id IN ({id_list}) AND chunk_status IN ('pending','parsing','indexing')"
        )
        papers_failed = await scalar(
            f"SELECT COUNT(*) FROM papers WHERE id IN ({id_list}) AND chunk_status='failed'"
        )
        # 自有 vs 空间共享
        own_count = await scalar(
            f"SELECT COUNT(*) FROM papers WHERE id IN ({id_list}) AND owner_id=:uid",
            {"uid": uid},
        )
        shared_count = papers_total - own_count
        langs_rows = (
            await db.execute(
                text(f"SELECT lang, COUNT(*) AS n FROM papers WHERE id IN ({id_list}) GROUP BY lang")
            )
        ).all()
    else:
        papers_total = papers_ready = papers_parsing = papers_failed = 0
        langs_rows = []

    # 空间统计
    spaces_count = await scalar(
        "SELECT COUNT(*) FROM space_members WHERE user_id=:uid", {"uid": uid}
    )
    space_ids_list = list(await db.scalars(
        select(SpaceMember.space_id).where(SpaceMember.user_id == uid)
    ))

    # 笔记统计
    notes_total = await scalar(
        "SELECT COUNT(*) FROM notes WHERE user_id=:uid", {"uid": uid}
    )
    notes_shared = await scalar(
        "SELECT COUNT(*) FROM notes WHERE user_id=:uid AND visibility='shared'", {"uid": uid}
    )

    # 问答统计
    chat_sessions = await scalar(
        "SELECT COUNT(*) FROM chat_sessions WHERE user_id=:uid", {"uid": uid}
    )
    chat_messages = await scalar(
        "SELECT COUNT(*) FROM chat_messages m JOIN chat_sessions s ON s.id=m.session_id WHERE s.user_id=:uid",
        {"uid": uid},
    )
    today_messages = await scalar(
        "SELECT COUNT(*) FROM chat_messages m JOIN chat_sessions s ON s.id=m.session_id "
        "WHERE s.user_id=:uid AND m.created_at >= CURDATE()",
        {"uid": uid},
    )

    # 意图分布
    intent_rows = (
        await db.execute(
            text(
                "SELECT m.intent, COUNT(*) AS n FROM chat_messages m "
                "JOIN chat_sessions s ON s.id=m.session_id "
                "WHERE s.user_id=:uid AND m.role='assistant' AND m.intent IS NOT NULL "
                "GROUP BY m.intent"
            ),
            {"uid": uid},
        )
    ).all()

    # 解析任务状态
    if visible_ids:
        job_rows = (
            await db.execute(
                text(
                    f"SELECT j.status, COUNT(*) AS n FROM parse_jobs j "
                    f"WHERE j.paper_id IN ({id_list}) GROUP BY j.status"
                )
            )
        ).all()
    else:
        job_rows = []

    # 最近活动
    recent_papers = (
        await db.execute(
            text(
                "SELECT id, title, chunk_status, created_at FROM papers "
                "WHERE owner_id=:uid ORDER BY id DESC LIMIT 5"
            ),
            {"uid": uid},
        )
    ).all()

    recent_notes = (
        await db.execute(
            text(
                "SELECT id, title, updated_at FROM notes WHERE user_id=:uid "
                "ORDER BY id DESC LIMIT 5"
            ),
            {"uid": uid},
        )
    ).all()

    return {
        "papers": {
            "total": papers_total,
            "own": own_count,
            "shared": shared_count,
            "ready": papers_ready,
            "parsing": papers_parsing,
            "failed": papers_failed,
            "langs": {row.lang: row.n for row in langs_rows},
        },
        "spaces": {"count": spaces_count},
        "notes": {"total": notes_total, "shared": notes_shared},
        "chat": {
            "sessions": chat_sessions,
            "messages": chat_messages,
            "today": today_messages,
            "intent_distribution": {row.intent: row.n for row in intent_rows},
        },
        "jobs": {row.status: row.n for row in job_rows},
        "recent_papers": [
            {
                "id": r.id,
                "title": r.title,
                "chunk_status": r.chunk_status,
                "created_at": str(r.created_at) if r.created_at else None,
            }
            for r in recent_papers
        ],
        "recent_notes": [
            {
                "id": r.id,
                "title": r.title,
                "updated_at": str(r.updated_at) if r.updated_at else None,
            }
            for r in recent_notes
        ],
    }


# ---------- 文献管理 ----------


@router.get("/papers")
async def my_papers(
    keyword: str | None = None,
    chunk_status: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    visible_ids = await _visible_paper_ids(db, user.id)
    if not visible_ids:
        return {"total": 0, "page": page, "size": size, "items": []}

    id_list = ",".join(str(i) for i in visible_ids)
    conditions = [f"p.id IN ({id_list})"]
    params: dict = {}
    if keyword:
        conditions.append("(p.title LIKE :kw OR p.venue LIKE :kw)")
        params["kw"] = f"%{keyword}%"
    if chunk_status:
        conditions.append("p.chunk_status = :cs")
        params["cs"] = chunk_status
    where = " AND ".join(conditions)

    total = (
        await db.execute(text(f"SELECT COUNT(*) FROM papers p WHERE {where}"), params)
    ).scalar() or 0
    params.update({"limit": size, "offset": (page - 1) * size})
    rows = (
        await db.execute(
            text(
                "SELECT p.id, p.title, p.venue, p.year, p.lang, p.visibility, p.status, "
                "p.chunk_status, p.owner_id, p.space_id, p.view_count, p.favorite_count, "
                "p.doi, p.keywords, c.name AS category, "
                "u.username AS owner_name "
                f"FROM papers p LEFT JOIN categories c ON c.id = p.category_id "
                f"LEFT JOIN users u ON u.id = p.owner_id "
                f"WHERE {where} ORDER BY p.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).all()
    return {
        "total": total,
        "page": page,
        "size": size,
        "items": [dict(row._mapping) for row in rows],
    }


async def _check_paper_owner(db: AsyncSession, paper_id: int, user_id: int) -> Paper:
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user_id:
        raise HTTPException(status_code=404, detail="文献不存在或无权操作")
    return paper


@router.post("/papers/{paper_id}/reparse")
async def my_reparse_paper(
    paper_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """重新解析文献（仅限自己拥有的文献）。"""
    await _check_paper_owner(db, paper_id, user.id)
    await db.execute(
        text(
            "UPDATE parse_jobs SET status='queued', error=NULL, attempts=0 "
            "WHERE paper_id=:pid"
        ),
        {"pid": paper_id},
    )
    await db.execute(
        text("UPDATE papers SET chunk_status='pending' WHERE id=:pid"),
        {"pid": paper_id},
    )
    await db.commit()
    return {"ok": True, "message": "已加入解析队列"}


@router.post("/papers/{paper_id}/regenerate-summary")
async def my_regenerate_summary(
    paper_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """重新生成文献摘要向量（仅限自己拥有的文献）。"""
    paper = await _check_paper_owner(db, paper_id, user.id)
    mongo_db = get_mongo_db()
    doc = await mongo_db["parse_results"].find_one({"paper_id": paper_id})
    if not doc or "content_list" not in doc:
        raise HTTPException(status_code=400, detail="文献尚未解析完成，无法生成摘要")

    content_list = doc["content_list"]
    full_text = "\n".join(
        item.get("text", "") for item in content_list if item.get("type") == "text"
    )[:8000]
    if not full_text.strip():
        raise HTTPException(status_code=400, detail="文献内容为空")

    try:
        summary = await asyncio.to_thread(generate_summary, full_text, paper.title, paper.lang or "mixed")
        await index_summary_vector(paper_id, summary)
        await db.execute(
            text("UPDATE papers SET summary=:s WHERE id=:pid"),
            {"s": summary, "pid": paper_id},
        )
        await db.commit()
        return {"ok": True, "summary": summary[:200]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败: {e}")


# ---------- 解析任务 ----------


@router.get("/jobs")
async def my_jobs(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    visible_ids = await _visible_paper_ids(db, user.id)
    if not visible_ids:
        return {"total": 0, "items": []}

    id_list = ",".join(str(i) for i in visible_ids)
    conditions = [f"j.paper_id IN ({id_list})"]
    params: dict = {}
    if status:
        conditions.append("j.status = :status")
        params["status"] = status
    where = " AND ".join(conditions)

    total = (
        await db.execute(text(f"SELECT COUNT(*) FROM parse_jobs j WHERE {where}"), params)
    ).scalar() or 0
    params.update({"limit": size, "offset": (page - 1) * size})
    rows = (
        await db.execute(
            text(
                "SELECT j.id, j.paper_id, j.status, j.attempts, j.error, j.started_at, "
                "j.finished_at, j.created_at, p.title AS paper_title "
                "FROM parse_jobs j LEFT JOIN papers p ON p.id=j.paper_id "
                f"WHERE {where} ORDER BY j.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).all()
    return {"total": total, "items": [dict(row._mapping) for row in rows]}


# ---------- 问答记录 ----------


@router.get("/chat-logs")
async def my_chat_logs(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    total = (
        await db.execute(
            text("SELECT COUNT(*) FROM chat_sessions WHERE user_id=:uid"), {"uid": user.id}
        )
    ).scalar() or 0
    rows = (
        await db.execute(
            text(
                "SELECT s.id, s.title, s.scope, s.space_id, s.created_at, "
                "(SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=s.id) AS msg_count, "
                "(SELECT m.content FROM chat_messages m WHERE m.session_id=s.id "
                " ORDER BY m.id DESC LIMIT 1) AS last_message "
                "FROM chat_sessions s WHERE s.user_id=:uid "
                "ORDER BY s.id DESC LIMIT :limit OFFSET :offset"
            ),
            {"uid": user.id, "limit": size, "offset": (page - 1) * size},
        )
    ).all()
    return {"total": total, "items": [dict(row._mapping) for row in rows]}


@router.get("/chat-logs/{session_id}")
async def my_chat_session_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.execute(
        text("SELECT user_id FROM chat_sessions WHERE id=:id"), {"id": session_id}
    )
    row = session.first()
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    rows = (
        await db.execute(
            text(
                "SELECT id, role, content, intent, latency_ms, feedback, created_at "
                "FROM chat_messages WHERE session_id=:sid ORDER BY id"
            ),
            {"sid": session_id},
        )
    ).all()
    return {"items": [dict(row._mapping) for row in rows]}


@router.get("/chat-logs/export")
async def export_my_chat_logs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            text(
                "SELECT m.id, m.session_id, m.role, m.intent, m.content, "
                "m.latency_ms, m.feedback, m.created_at "
                "FROM chat_messages m JOIN chat_sessions s ON s.id = m.session_id "
                "WHERE s.user_id=:uid ORDER BY m.id"
            ),
            {"uid": user.id},
        )
    ).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["message_id", "session_id", "role", "intent", "content", "latency_ms", "feedback", "created_at"]
    )
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.session_id,
                row.role,
                row.intent or "",
                (row.content or "").replace("\n", " "),
                row.latency_ms or "",
                row.feedback or "",
                row.created_at,
            ]
        )
    data = "﻿" + buffer.getvalue()
    return StreamingResponse(
        iter([data]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="my_chat_logs.csv"'},
    )
