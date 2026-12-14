"""管理后台接口：看板 / 文献 / 分类 / 审核 / 解析任务 / 用户 / 问答日志 / 设置。

所有接口均要求管理员权限（router 级依赖）。
"""
import asyncio
import csv
import io
import json
import uuid
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_current_admin, get_db
from app.core.runtime_settings import invalidate_runtime_settings
from app.core.security import hash_password
from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.integrations.minio_client import get_minio
from app.integrations.mongo import get_mongo_db
from app.integrations.mysql import get_sessionmaker
from app.models.category import Category
from app.models.paper import Paper
from app.models.user import User
from app.schemas.admin import (
    BadcaseRequest,
    CategoryCreate,
    CategoryUpdate,
    PaperAdminUpdate,
    PasswordReset,
    SettingsUpdate,
    UserStatusUpdate,
)
from app.services.indexing import index_paper_meta, index_summary_vector
from app.services.llm.models import embed_texts
from app.services.llm.summarizer import generate_summary

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_admin)])


async def _audit(
    db: AsyncSession,
    admin: User,
    action: str,
    target_type: str,
    target_id: int | None = None,
    detail: dict | None = None,
) -> None:
    await db.execute(
        text(
            "INSERT INTO admin_logs (admin_id, action, target_type, target_id, detail) "
            "VALUES (:a, :ac, :t, :tid, :d)"
        ),
        {
            "a": admin.id,
            "ac": action,
            "t": target_type,
            "tid": target_id,
            "d": json.dumps(detail, ensure_ascii=False) if detail else None,
        },
    )


async def _reindex_es_paper(paper_id: int) -> None:
    """按 MySQL 事实源重建单篇论文的 ES chunk 文档。"""
    session_factory = get_sessionmaker()
    async with session_factory() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT c.id, c.paper_id, c.content, c.section_title, p.lang, "
                    "p.owner_id, p.visibility "
                    "FROM paper_chunks c JOIN papers p ON p.id = c.paper_id "
                    "WHERE c.paper_id = :pid"
                ),
                {"pid": paper_id},
            )
        ).all()
    es = get_es()
    try:
        await es.delete_by_query(
            index="paper_chunks",
            query={"term": {"paper_id": paper_id}},
            refresh=True,
            conflicts="proceed",
        )
        operations: list[dict] = []
        for row in rows:
            operations.append({"index": {"_index": "paper_chunks", "_id": str(row.id)}})
            operations.append(
                {
                    "chunk_id": row.id,
                    "paper_id": row.paper_id,
                    "owner_id": row.owner_id or 0,
                    "visibility": row.visibility,
                    "lang": row.lang,
                    "section_title": row.section_title,
                    "content": row.content,
                }
            )
        if operations:
            await es.bulk(operations=operations, refresh=True)
    except Exception:  # noqa: BLE001
        pass


async def _reindex_milvus_paper(paper_id: int) -> None:
    """按 MySQL 事实源重建单篇论文的 Milvus chunk 向量。"""
    session_factory = get_sessionmaker()
    async with session_factory() as db:
        rows = (
            await db.execute(
                text("SELECT id, content FROM paper_chunks WHERE paper_id = :pid ORDER BY seq"),
                {"pid": paper_id},
            )
        ).all()
    if not rows:
        return
    vectors = await asyncio.to_thread(embed_texts, [r.content for r in rows])
    data = [
        {"chunk_id": r.id, "paper_id": paper_id, "owner_id": 0, "vector": v}
        for r, v in zip(rows, vectors)
    ]

    def _write() -> None:
        client = get_milvus()
        client.delete(collection_name="chunk_vectors", filter=f"paper_id == {paper_id}")
        client.insert(collection_name="chunk_vectors", data=data)
        client.flush(collection_name="chunk_vectors")

    await asyncio.to_thread(_write)


# ---------- 数据看板 ----------


@router.get("/dashboard")
async def dashboard(db: AsyncSession = Depends(get_db)):
    async def scalar(sql: str, params: dict | None = None):
        return (await db.execute(text(sql), params or {})).scalar()

    papers_total = await scalar("SELECT COUNT(*) FROM papers")
    papers_online = await scalar("SELECT COUNT(*) FROM papers WHERE status='online'")
    ready = await scalar("SELECT COUNT(*) FROM papers WHERE chunk_status='ready'")
    langs = {
        row.lang: row.n
        for row in (
            await db.execute(text("SELECT lang, COUNT(*) AS n FROM papers GROUP BY lang"))
        ).all()
    }
    users_total = await scalar("SELECT COUNT(*) FROM users")
    admins = await scalar("SELECT COUNT(*) FROM users WHERE role='admin'")
    sessions = await scalar("SELECT COUNT(*) FROM chat_sessions")
    messages = await scalar("SELECT COUNT(*) FROM chat_messages")
    today_messages = await scalar(
        "SELECT COUNT(*) FROM chat_messages WHERE created_at >= CURDATE()"
    )
    intent_rows = (
        await db.execute(
            text(
                "SELECT intent, COUNT(*) AS n FROM chat_messages "
                "WHERE role='assistant' AND intent IS NOT NULL GROUP BY intent"
            )
        )
    ).all()
    job_rows = (
        await db.execute(text("SELECT status, COUNT(*) AS n FROM parse_jobs GROUP BY status"))
    ).all()
    top_papers = (
        await db.execute(
            text(
                "SELECT id, title, view_count, favorite_count, hit_count FROM papers "
                "ORDER BY view_count DESC, id DESC LIMIT 10"
            )
        )
    ).all()

    return {
        "papers": {
            "total": papers_total,
            "online": papers_online,
            "ready": ready,
            "langs": langs,
        },
        "users": {"total": users_total, "admins": admins},
        "chat": {
            "sessions": sessions,
            "messages": messages,
            "today": today_messages,
            "intent_distribution": {row.intent: row.n for row in intent_rows},
        },
        "jobs": {row.status: row.n for row in job_rows},
        "top_papers": [
            {
                "id": row.id,
                "title": row.title,
                "view_count": row.view_count,
                "favorite_count": row.favorite_count,
                "hit_count": row.hit_count,
            }
            for row in top_papers
        ],
    }


# ---------- 文献管理 ----------


@router.get("/papers")
async def admin_list_papers(
    keyword: str | None = None,
    status: str | None = Query(default=None, pattern="^(online|offline)$"),
    chunk_status: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    conditions = ["1=1"]
    params: dict = {}
    if keyword:
        conditions.append("(p.title LIKE :kw OR p.abstract LIKE :kw)")
        params["kw"] = f"%{keyword}%"
    if status:
        conditions.append("p.status = :status")
        params["status"] = status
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
                "p.chunk_status, p.owner_id, p.view_count, p.favorite_count, c.name AS category "
                f"FROM papers p LEFT JOIN categories c ON c.id = p.category_id "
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


@router.patch("/papers/{paper_id}")
async def admin_update_paper(
    paper_id: int,
    payload: PaperAdminUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="文献不存在")

    updates: dict = {}
    data = payload.model_dump(exclude_unset=True)
    for field in ("title", "venue", "year", "lang", "category_id", "status", "abstract"):
        if field in data and data[field] is not None:
            updates[field] = data[field]
    if "keywords" in data and data["keywords"] is not None:
        updates["keywords"] = json.dumps(data["keywords"], ensure_ascii=False)

    if updates:
        set_sql = ", ".join(f"{key} = :{key}" for key in updates)
        await db.execute(
            text(f"UPDATE papers SET {set_sql} WHERE id = :pid"), {**updates, "pid": paper_id}
        )
        await _audit(db, admin, "update", "paper", paper_id, updates)
        await db.commit()
        paper = await db.get(Paper, paper_id)
        category = await db.get(Category, paper.category_id) if paper.category_id else None
        try:
            await index_paper_meta(
                paper, category.slug if category else None, category.name if category else None
            )
        except Exception:  # noqa: BLE001
            pass

    return {"ok": True}


@router.post("/papers/{paper_id}/reparse")
async def admin_reparse_paper(
    paper_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="文献不存在")

    # 删除 Mongo 缓存以强制重新调用 MinerU
    try:
        await get_mongo_db()["parse_results"].delete_one({"paper_id": paper_id})
    except Exception:  # noqa: BLE001
        pass

    await db.execute(
        text("UPDATE papers SET chunk_status='pending' WHERE id=:pid"), {"pid": paper_id}
    )
    await db.execute(
        text("INSERT INTO parse_jobs (paper_id, status) VALUES (:pid, 'queued')"),
        {"pid": paper_id},
    )
    await _audit(db, admin, "reparse", "paper", paper_id)
    await db.commit()
    return {"ok": True, "message": "已加入解析队列"}


@router.post("/papers/{paper_id}/regenerate-summary")
async def admin_regenerate_summary(
    paper_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="文献不存在")

    rows = (
        await db.execute(
            text(
                "SELECT content FROM paper_chunks WHERE paper_id=:pid ORDER BY seq LIMIT 6"
            ),
            {"pid": paper_id},
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=409, detail="该文献尚无切片，请先解析")

    excerpt = "\n\n".join(row.content for row in rows)
    summary = await asyncio.to_thread(
        generate_summary, paper.title, paper.abstract, excerpt
    )
    if not summary:
        raise HTTPException(status_code=502, detail="摘要生成失败（可能触发限流），请稍后重试")

    await db.execute(
        text("UPDATE papers SET ai_summary=:s WHERE id=:pid"),
        {"s": json.dumps(summary, ensure_ascii=False), "pid": paper_id},
    )
    await _audit(db, admin, "regenerate_summary", "paper", paper_id)
    await db.commit()

    paper = await db.get(Paper, paper_id)
    category = await db.get(Category, paper.category_id) if paper.category_id else None
    try:
        await index_paper_meta(
            paper, category.slug if category else None, category.name if category else None
        )
        summary_text = " ".join(
            filter(None, [summary.get("one_line"), summary.get("contribution"), paper.title])
        )
        await index_summary_vector(paper_id, summary_text)
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "ai_summary": summary}


@router.delete("/papers/{paper_id}")
async def admin_delete_paper(
    paper_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="文献不存在")

    # 软删除：下架并移出检索索引（MySQL 数据保留）
    await db.execute(
        text("UPDATE papers SET status='offline' WHERE id=:pid"), {"pid": paper_id}
    )
    await _audit(db, admin, "offline", "paper", paper_id)
    await db.commit()

    try:
        es = get_es()
        await es.delete_by_query(
            index="paper_chunks",
            query={"term": {"paper_id": paper_id}},
            refresh=True,
            conflicts="proceed",
        )
    except Exception:  # noqa: BLE001
        pass
    try:
        client = get_milvus()
        client.delete(collection_name="chunk_vectors", filter=f"paper_id == {paper_id}")
        client.delete(collection_name="paper_summary_vectors", filter=f"paper_id == {paper_id}")
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True}


@router.post("/papers/upload")
async def admin_upload_paper(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    category_id: int | None = Form(default=None),
    lang: str = Form(default="mixed"),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """管理员直接上传文献到自己的私人库。"""
    settings = get_settings()
    filename = file.filename or "untitled.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="仅支持 PDF 文件")

    data = await file.read()
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件不能超过 50MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="文件不是有效的 PDF")

    minio = get_minio()
    pdf_key = f"papers/{uuid.uuid4().hex}.pdf"
    await asyncio.to_thread(
        minio.put_object,
        settings.minio_bucket_pdfs,
        pdf_key,
        io.BytesIO(data),
        len(data),
        content_type="application/pdf",
    )

    cover_key = None
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        pix = doc.load_page(0).get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4))
        cover_bytes = pix.tobytes("png")
        doc.close()
        cover_key = f"papers/{uuid.uuid4().hex}.png"
        await asyncio.to_thread(
            minio.put_object,
            settings.minio_bucket_covers,
            cover_key,
            io.BytesIO(cover_bytes),
            len(cover_bytes),
            content_type="image/png",
        )
    except Exception:  # noqa: BLE001
        cover_key = None

    final_title = (title or "").strip() or Path(filename).stem or "未命名文献"
    paper = Paper(
        title=final_title[:500],
        authors=[],
        venue=None,
        lang=lang if lang in ("zh", "en", "mixed") else "mixed",
        keywords=[],
        category_id=category_id,
        pdf_key=pdf_key,
        cover_key=cover_key,
        owner_id=admin.id,
        visibility="private",
        status="online",
        chunk_status="pending",
    )
    db.add(paper)
    await db.flush()
    await db.execute(
        text("INSERT INTO parse_jobs (paper_id, status) VALUES (:pid, 'queued')"),
        {"pid": paper.id},
    )
    await _audit(db, admin, "upload", "paper", paper.id, {"title": final_title})
    await db.commit()
    return {
        "id": paper.id,
        "title": paper.title,
        "message": "已上传并加入解析队列",
    }


# ---------- 分类管理 ----------


@router.get("/categories")
async def admin_list_categories(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            text(
                "SELECT c.id, c.name, c.slug, c.sort, COUNT(p.id) AS papers "
                "FROM categories c LEFT JOIN papers p ON p.category_id = c.id "
                "GROUP BY c.id ORDER BY c.sort, c.id"
            )
        )
    ).all()
    return [dict(row._mapping) for row in rows]


@router.post("/categories")
async def admin_create_category(
    payload: CategoryCreate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    exists = await db.scalar(select(Category.id).where(Category.slug == payload.slug))
    if exists:
        raise HTTPException(status_code=409, detail="slug 已存在")
    category = Category(name=payload.name, slug=payload.slug, sort=payload.sort)
    db.add(category)
    await _audit(db, admin, "create", "category", None, payload.model_dump())
    await db.commit()
    await db.refresh(category)
    return {"id": category.id}


@router.patch("/categories/{category_id}")
async def admin_update_category(
    category_id: int,
    payload: CategoryUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    category = await db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="分类不存在")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is not None:
            setattr(category, key, value)
    await _audit(db, admin, "update", "category", category_id, data)
    await db.commit()
    return {"ok": True}


@router.delete("/categories/{category_id}")
async def admin_delete_category(
    category_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    category = await db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="分类不存在")
    count = (
        await db.execute(
            text("SELECT COUNT(*) FROM papers WHERE category_id=:cid"), {"cid": category_id}
        )
    ).scalar()
    if count:
        raise HTTPException(status_code=409, detail=f"该分类下还有 {count} 篇文献，无法删除")
    await db.delete(category)
    await _audit(db, admin, "delete", "category", category_id)
    await db.commit()
    return {"ok": True}


# ---------- 解析任务 ----------


@router.get("/jobs")
async def admin_list_jobs(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    conditions = ["1=1"]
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


@router.post("/jobs/{job_id}/retry")
async def admin_retry_job(
    job_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            text("SELECT paper_id FROM parse_jobs WHERE id=:id"), {"id": job_id}
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    await db.execute(
        text(
            "UPDATE parse_jobs SET status='queued', attempts=0, error=NULL, started_at=NULL, "
            "finished_at=NULL WHERE id=:id"
        ),
        {"id": job_id},
    )
    await db.execute(
        text("UPDATE papers SET chunk_status='pending' WHERE id=:pid"), {"pid": row.paper_id}
    )
    await _audit(db, admin, "retry", "job", job_id)
    await db.commit()
    return {"ok": True}


# ---------- 用户管理 ----------


@router.get("/users")
async def admin_list_users(
    keyword: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    conditions = ["1=1"]
    params: dict = {}
    if keyword:
        conditions.append("username LIKE :kw")
        params["kw"] = f"%{keyword}%"
    where = " AND ".join(conditions)
    total = (
        await db.execute(text(f"SELECT COUNT(*) FROM users WHERE {where}"), params)
    ).scalar() or 0
    params.update({"limit": size, "offset": (page - 1) * size})
    rows = (
        await db.execute(
            text(
                "SELECT id, username, nickname, role, status, created_at FROM users "
                f"WHERE {where} ORDER BY id LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).all()
    return {"total": total, "items": [dict(row._mapping) for row in rows]}


@router.patch("/users/{user_id}/status")
async def admin_set_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    if user_id == admin.id:
        raise HTTPException(status_code=409, detail="不能修改自己的状态")
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    user.status = payload.status
    await _audit(db, admin, "update_status", "user", user_id, {"status": payload.status})
    await db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/reset-password")
async def admin_reset_password(
    user_id: int,
    payload: PasswordReset,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    user.password_hash = hash_password(payload.password)
    await _audit(db, admin, "reset_password", "user", user_id)
    await db.commit()
    return {"ok": True}


@router.delete("/users/{user_id}")
async def admin_delete_user(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """彻底删除用户及其所有关联数据（论文、分类、标签、笔记、收藏、问答、向量索引）。"""
    if user_id == admin.id:
        raise HTTPException(status_code=409, detail="不能删除自己")

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.role == "admin":
        raise HTTPException(status_code=409, detail="不能删除管理员账号")

    # 1. 收集该用户的论文 ID（用于清理 Milvus / ES）
    paper_ids = [
        r[0]
        for r in (
            await db.execute(
                text("SELECT id FROM papers WHERE owner_id=:uid"), {"uid": user_id}
            )
        ).all()
    ]

    # 2. 清理 Milvus 向量
    if paper_ids:
        pid_list = ",".join(str(p) for p in paper_ids)
        try:
            client = get_milvus()
            client.delete(
                collection_name="chunk_vectors", filter=f"paper_id in [{pid_list}]"
            )
            client.delete(
                collection_name="paper_summary_vectors",
                filter=f"paper_id in [{pid_list}]",
            )
        except Exception:  # noqa: BLE001
            pass

    # 3. 清理 ES 索引
    if paper_ids:
        try:
            es = get_es()
            await es.delete_by_query(
                index="paper_chunks",
                query={"terms": {"paper_id": paper_ids}},
                refresh=True,
                conflicts="proceed",
            )
        except Exception:  # noqa: BLE001
            pass

    # 4. 清理 MinIO 中的 PDF / 封面文件
    if paper_ids:
        try:
            mc = get_minio()
            settings = get_settings()
            for pid in paper_ids:
                # PDF
                try:
                    objs = mc.list_objects(
                        settings.minio_bucket_pdfs, prefix=f"{pid}/", recursive=True
                    )
                    for obj in objs:
                        mc.remove_object(settings.minio_bucket_pdfs, obj.object_name)
                except Exception:  # noqa: BLE001
                    pass
                # 封面
                try:
                    mc.remove_object(settings.minio_bucket_covers, f"{pid}.png")
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass

    # 5. 清理 MongoDB（解析结果）
    if paper_ids:
        try:
            mongo_db = get_mongo_db()
            await mongo_db["parse_results"].delete_many(
                {"paper_id": {"$in": paper_ids}}
            )
        except Exception:  # noqa: BLE001
            pass

    # 6. 清理 MySQL 中无 FK 级联的表
    await db.execute(text("DELETE FROM notes WHERE user_id=:uid"), {"uid": user_id})
    await db.execute(
        text("DELETE FROM favorites WHERE user_id=:uid"), {"uid": user_id}
    )
    await db.execute(
        text("DELETE FROM chat_messages WHERE session_id IN "
             "(SELECT id FROM chat_sessions WHERE user_id=:uid)"),
        {"uid": user_id},
    )
    await db.execute(
        text("DELETE FROM chat_sessions WHERE user_id=:uid"), {"uid": user_id}
    )
    await db.execute(
        text("DELETE FROM password_resets WHERE user_id=:uid"), {"uid": user_id}
    )

    # 7. 删除论文（categories / user_tags / paper_tags / space_members 由 FK CASCADE 自动清理）
    if paper_ids:
        pid_list = ",".join(str(p) for p in paper_ids)
        await db.execute(text(f"DELETE FROM paper_tags WHERE paper_id IN ({pid_list})"))
        await db.execute(text(f"DELETE FROM papers WHERE id IN ({pid_list})"))

    # 8. 清理用户创建的空间（owner_id 无 ondelete）
    await db.execute(
        text("DELETE FROM space_members WHERE space_id IN "
             "(SELECT id FROM spaces WHERE owner_id=:uid)"),
        {"uid": user_id},
    )
    await db.execute(text("DELETE FROM spaces WHERE owner_id=:uid"), {"uid": user_id})

    # 9. 删除用户本身（categories / user_tags 由 FK CASCADE 自动清理）
    await db.delete(user)

    await _audit(db, admin, "delete", "user", user_id, {"username": user.username})
    await db.commit()

    return {"ok": True, "deleted_papers": len(paper_ids)}


# ---------- 问答日志 ----------


@router.get("/chat-logs")
async def admin_list_chat_logs(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    total = (await db.execute(text("SELECT COUNT(*) FROM chat_sessions"))).scalar() or 0
    rows = (
        await db.execute(
            text(
                "SELECT s.id, s.title, s.scope, s.user_id, u.username, s.created_at, "
                "(SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=s.id) AS msg_count "
                "FROM chat_sessions s LEFT JOIN users u ON u.id=s.user_id "
                "ORDER BY s.id DESC LIMIT :limit OFFSET :offset"
            ),
            {"limit": size, "offset": (page - 1) * size},
        )
    ).all()
    return {"total": total, "items": [dict(row._mapping) for row in rows]}


@router.get("/chat-logs/export")
async def export_chat_logs(
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            text(
                "SELECT m.id, m.session_id, u.username, m.role, m.intent, m.content, "
                "m.latency_ms, m.feedback, m.created_at "
                "FROM chat_messages m JOIN chat_sessions s ON s.id = m.session_id "
                "LEFT JOIN users u ON u.id = s.user_id ORDER BY m.id"
            )
        )
    ).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "message_id",
            "session_id",
            "user",
            "role",
            "intent",
            "content",
            "latency_ms",
            "feedback",
            "badcase",
            "created_at",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.session_id,
                row.username or "",
                row.role,
                row.intent or "",
                (row.content or "").replace("\n", " "),
                row.latency_ms or "",
                row.feedback or "",
                "1" if row.feedback == -1 else "",
                row.created_at,
            ]
        )
    data = "﻿" + buffer.getvalue()
    return StreamingResponse(
        iter([data]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="chat_logs.csv"'},
    )


@router.post("/chat-logs/messages/{message_id}/badcase")
async def mark_message_badcase(
    message_id: int,
    payload: BadcaseRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    value = -1 if payload.badcase else None
    result = await db.execute(
        text("UPDATE chat_messages SET feedback=:v WHERE id=:id"),
        {"v": value, "id": message_id},
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="消息不存在")
    await _audit(
        db, admin, "mark_badcase", "message", message_id, {"badcase": payload.badcase}
    )
    await db.commit()
    return {"ok": True, "feedback": value}


@router.get("/chat-logs/{session_id}")
async def admin_chat_session_messages(
    session_id: int,
    db: AsyncSession = Depends(get_db),
):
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


# ---------- 索引管理 ----------


def _milvus_count(collection_name: str) -> int:
    client = get_milvus()
    try:
        stats = client.get_collection_stats(collection_name=collection_name)
        return int(stats.get("row_count", 0))
    except Exception:  # noqa: BLE001
        pass
    try:
        result = client.query(
            collection_name=collection_name, filter="", output_fields=["count(*)"]
        )
        if result:
            return int(result[0].get("count(*)", 0))
    except Exception:  # noqa: BLE001
        pass
    return 0


@router.get("/index/overview")
async def index_overview(db: AsyncSession = Depends(get_db)):
    mysql_chunks = (
        await db.execute(text("SELECT COUNT(*) FROM paper_chunks"))
    ).scalar() or 0
    papers_ready = (
        await db.execute(
            text("SELECT COUNT(*) FROM papers WHERE chunk_status='ready'")
        )
    ).scalar() or 0

    es = get_es()
    es_chunks = (await es.count(index="paper_chunks"))["count"]
    es_papers = (await es.count(index="papers"))["count"]

    milvus_chunks = await asyncio.to_thread(_milvus_count, "chunk_vectors")
    milvus_summary = await asyncio.to_thread(_milvus_count, "paper_summary_vectors")

    samples = (
        await db.execute(
            text(
                "SELECT c.id, c.paper_id, LEFT(c.content, 160) AS content, "
                "c.page_from, c.page_to, c.section_title, p.title AS paper_title "
                "FROM paper_chunks c JOIN papers p ON p.id = c.paper_id "
                "ORDER BY RAND() LIMIT 10"
            )
        )
    ).all()

    return {
        "mysql_chunks": mysql_chunks,
        "papers_ready": papers_ready,
        "es_chunks": es_chunks,
        "es_papers": es_papers,
        "milvus_chunk_vectors": milvus_chunks,
        "milvus_summary_vectors": milvus_summary,
        "sample_chunks": [dict(row._mapping) for row in samples],
    }


@router.post("/index/rebuild-es")
async def rebuild_es_index(
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            text(
                "SELECT c.id, c.paper_id, c.content, c.section_title, "
                "p.lang, p.owner_id, p.visibility "
                "FROM paper_chunks c JOIN papers p ON p.id = c.paper_id"
            )
        )
    ).all()

    es = get_es()
    await es.delete_by_query(
        index="paper_chunks", query={"match_all": {}}, refresh=True, conflicts="proceed"
    )
    operations: list[dict] = []
    for row in rows:
        owner_id = 0 if row.visibility == "public" else (row.owner_id or 0)
        operations.append({"index": {"_index": "paper_chunks", "_id": str(row.id)}})
        operations.append(
            {
                "chunk_id": row.id,
                "paper_id": row.paper_id,
                "owner_id": owner_id,
                "visibility": row.visibility,
                "lang": row.lang,
                "section_title": row.section_title,
                "content": row.content,
            }
        )
    for index in range(0, len(operations), 1000):
        await es.bulk(operations=operations[index : index + 1000], refresh=False)
    await es.indices.refresh(index="paper_chunks")

    # 重建 papers 索引
    await es.delete_by_query(
        index="papers", query={"match_all": {}}, refresh=True, conflicts="proceed"
    )
    papers = list(await db.scalars(select(Paper).where(Paper.status == "online")))
    cats = {c.id: c for c in await db.scalars(select(Category))}
    for paper in papers:
        category = cats.get(paper.category_id)
        await index_paper_meta(
            paper, category.slug if category else None, category.name if category else None
        )

    await _audit(
        db, admin, "rebuild_index", "index", None,
        {"chunks": len(rows), "papers": len(papers)},
    )
    await db.commit()
    return {"ok": True, "chunks": len(rows), "papers": len(papers)}


@router.post("/index/rebuild-milvus")
async def rebuild_milvus_index(
    paper_id: int | None = None,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """按 MySQL 事实源重建 Milvus 切片向量与摘要向量。

    全量重建需要重新调用 embedding（约 1-3 分钟）；可用 paper_id 只重建单篇。
    """
    if paper_id:
        ids = [paper_id]
    else:
        ids = [
            row.paper_id
            for row in (
                await db.execute(
                    text("SELECT DISTINCT paper_id FROM paper_chunks ORDER BY paper_id")
                )
            ).all()
        ]

    rebuilt = 0
    for pid in ids:
        try:
            await _reindex_milvus_paper(pid)
            rebuilt += 1
        except Exception:  # noqa: BLE001
            pass

    summary_filter = "" if paper_id is None else f" AND id={paper_id}"
    rows = (
        await db.execute(
            text(
                "SELECT id, title, ai_summary, visibility, owner_id FROM papers "
                "WHERE ai_summary IS NOT NULL" + summary_filter
            )
        )
    ).all()
    summaries = 0
    for row in rows:
        summary = row.ai_summary
        if isinstance(summary, str):
            try:
                summary = json.loads(summary)
            except (TypeError, ValueError):
                summary = None
        if not isinstance(summary, dict):
            continue
        summary_text = " ".join(
            filter(None, [summary.get("one_line"), summary.get("contribution"), row.title])
        )
        if not summary_text:
            continue
        owner = 0 if row.visibility == "public" else (row.owner_id or 0)
        try:
            await index_summary_vector(row.id, summary_text, owner_id=owner)
            summaries += 1
        except Exception:  # noqa: BLE001
            pass

    await _audit(
        db,
        admin,
        "rebuild_milvus",
        "index",
        paper_id,
        {"papers": rebuilt, "summaries": summaries},
    )
    await db.commit()
    return {"ok": True, "papers": rebuilt, "summaries": summaries}


# ---------- 系统设置 ----------


def _mask_secret(value: str) -> str:
    """模型 API Key 脱敏：前 4 位 + 星号 + 后 2 位。"""
    if not value:
        return ""
    if len(value) <= 6:
        return "****"
    return value[:4] + "*" * 6 + value[-2:]


def _mask_storage_secret(value: str) -> str:
    """存储密码脱敏：仅暴漏前 2 位，其余用星号替代。"""
    if not value:
        return ""
    if len(value) <= 2:
        return "****"
    return value[:2] + "******"


def _mask_host(raw: str) -> str:
    """将连接地址中的内网 IP 替换为 localhost。"""
    if not raw:
        return ""
    import re
    return re.sub(
        r"(://)(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
        lambda m: m.group(1) + "localhost",
        raw,
    )


def _ci(label: str) -> bool:
    """判断是否为敏感字段。"""
    k = label.lower()
    return "key" in k or "密码" in k or "token" in k or "secret" in k


@router.get("/config")
async def admin_get_config(admin: User = Depends(get_current_admin)):
    """返回系统配置（分「模型配置」和「存储服务」），每项带 env_key 供编辑回写。"""
    s = get_settings()

    def item(label, value, env_key, secret=False):
        if value in ("", None):
            return None
        return {"label": label, "value": str(value), "env_key": env_key, "secret": secret}

    def build(items):
        return [x for x in items if x]

    # ---- 模型配置 ----
    models = [
        {"name": "LLM 大语言模型", "items": build([
            item("Base URL", _mask_host(s.llm_base_url), "LLM_BASE_URL"),
            item("API Key", _mask_secret(s.llm_api_key), "LLM_API_KEY", secret=True),
            item("模型", s.llm_model, "LLM_MODEL"),
            item("Temperature", s.llm_temperature, "LLM_TEMPERATURE"),
        ])},
        {"name": "Embedding 向量模型", "items": build([
            item("Base URL", _mask_host(s.embedding_base_url), "EMBEDDING_BASE_URL"),
            item("API Key", _mask_secret(s.embedding_api_key), "EMBEDDING_API_KEY", secret=True),
            item("模型", s.embedding_model, "EMBEDDING_MODEL"),
            item("向量维度", s.embedding_dim, "EMBEDDING_DIM"),
        ])},
        {"name": "Rerank 重排模型", "items": build([
            item("Base URL", _mask_host(s.rerank_base_url), "RERANK_BASE_URL"),
            item("API Key", _mask_secret(s.rerank_api_key), "RERANK_API_KEY", secret=True),
            item("模型", s.rerank_model, "RERANK_MODEL"),
        ])},
        {"name": "MinerU 文档解析", "items": build([
            item("API Base", _mask_host(s.mineru_api_base), "MINERU_API_BASE"),
            item("API Key", _mask_secret(s.mineru_api_key), "MINERU_API_KEY", secret=True),
        ])},
    ]

    # ---- 存储服务 ----
    minio_port = s.minio_endpoint.split(":")[-1] if ":" in s.minio_endpoint else "9000"
    storage = [
        {"name": "MySQL 关系数据库", "items": build([
            item("地址", f"localhost:{s.mysql_port}", "MYSQL_HOST"),
            item("用户名", s.mysql_user, "MYSQL_USER"),
            item("密码", _mask_storage_secret(s.mysql_password), "MYSQL_PASSWORD", secret=True),
            item("数据库", s.mysql_db, "MYSQL_DB"),
        ])},
        {"name": "Milvus 向量数据库", "items": build([
            item("地址", _mask_host(s.milvus_uri), "MILVUS_URI"),
            item("Token", _mask_storage_secret(s.milvus_token), "MILVUS_TOKEN", secret=True),
            item("集合 · 文档向量", "chunk_vectors", None),
            item("集合 · 摘要向量", "paper_summary_vectors", None),
        ])},
        {"name": "Elasticsearch 全文检索", "items": build([
            item("地址", _mask_host(s.es_url), "ES_URL"),
            item("索引 · 文档切片", "paper_chunks", None),
            item("索引 · 文献元数据", "papers", None),
        ])},
        {"name": "MongoDB", "items": build([
            item("地址", _mask_host(s.mongo_uri), "MONGO_URI"),
            item("数据库", s.mongo_db, "MONGO_DB"),
            item("集合 · 解析产物", "parse_results", None),
            item("集合 · 问答日志", "qa_logs", None),
        ])},
        {"name": "MinIO 对象存储", "items": build([
            item("地址", f"localhost:{minio_port}", "MINIO_ENDPOINT"),
            item("Access Key", _mask_storage_secret(s.minio_access_key), "MINIO_ACCESS_KEY", secret=True),
            item("Secret Key", _mask_storage_secret(s.minio_secret_key), "MINIO_SECRET_KEY", secret=True),
            item("HTTPS", "是" if s.minio_secure else "否", "MINIO_SECURE"),
            item("桶 · PDF 文件", s.minio_bucket_pdfs, "MINIO_BUCKET_PDFS"),
            item("桶 · 封面图片", s.minio_bucket_covers, "MINIO_BUCKET_COVERS"),
            item("桶 · 用户头像", s.minio_bucket_avatars, "MINIO_BUCKET_AVATARS"),
        ])},
    ]

    return {"models": models, "storage": storage}


# 允许通过 /admin/config 编辑的 env_key 白名单
_EDITABLE_KEYS = {
    "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "LLM_TEMPERATURE",
    "EMBEDDING_BASE_URL", "EMBEDDING_API_KEY", "EMBEDDING_MODEL", "EMBEDDING_DIM",
    "RERANK_BASE_URL", "RERANK_API_KEY", "RERANK_MODEL",
    "MINERU_API_BASE", "MINERU_API_KEY",
    "MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DB",
    "MILVUS_URI", "MILVUS_TOKEN",
    "ES_URL", "ES_USERNAME", "ES_PASSWORD",
    "MONGO_URI", "MONGO_DB",
    "MINIO_ENDPOINT", "MINIO_ACCESS_KEY", "MINIO_SECRET_KEY", "MINIO_SECURE",
    "MINIO_BUCKET_PDFS", "MINIO_BUCKET_COVERS", "MINIO_BUCKET_AVATARS",
}


@router.put("/config")
async def admin_update_config(
    payload: dict,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """编辑系统配置并同步写入 .env 文件，然后热重载配置。"""
    updates = payload.get("updates", {})
    if not updates:
        raise HTTPException(status_code=400, detail="未提供任何更新")

    # 过滤白名单
    safe = {k: str(v) for k, v in updates.items() if k in _EDITABLE_KEYS}
    if not safe:
        raise HTTPException(status_code=400, detail="没有可更新的配置项")

    from app.core.config import PROJECT_ROOT
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        raise HTTPException(status_code=500, detail=".env 文件不存在")

    # 读取 .env 内容
    lines = env_path.read_text(encoding="utf-8").splitlines()
    updated_keys = set()

    # 更新已存在的行
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        if key in safe:
            lines[i] = f"{key}={safe[key]}"
            updated_keys.add(key)

    # 追加不存在的 key
    for key, value in safe.items():
        if key not in updated_keys:
            lines.append(f"{key}={value}")

    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 清除 settings 缓存，使新配置生效
    get_settings.cache_clear()

    await _audit(db, admin, "update_config", "config", None, safe)
    await db.commit()
    return {"ok": True, "updated": list(safe.keys())}



@router.get("/settings")
async def admin_get_settings(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(text("SELECT k, v FROM settings ORDER BY k"))).all()
    items = {}
    for row in rows:
        try:
            items[row.k] = json.loads(row.v) if isinstance(row.v, str) else row.v
        except (TypeError, ValueError):
            items[row.k] = row.v
    return {"items": items}


@router.put("/settings")
async def admin_update_settings(
    payload: SettingsUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    for key, value in payload.items.items():
        await db.execute(
            text(
                "INSERT INTO settings (k, v) VALUES (:k, :v) "
                "ON DUPLICATE KEY UPDATE v = VALUES(v)"
            ),
            {"k": key, "v": json.dumps(value, ensure_ascii=False)},
        )
    await _audit(db, admin, "update_settings", "settings", None, payload.items)
    await db.commit()
    invalidate_runtime_settings()
    return {"ok": True}
