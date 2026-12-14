"""个人私有库：上传 PDF / 我的文献 / 编辑 / 删除。

私有库隔离：papers.owner_id = 用户 id，visibility='private'；
检索层通过 owner_id 标量过滤（Milvus/ES）与 SQL 条件，管理员也不可见内容。
"""
import asyncio
import io
import uuid
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_current_user, get_db
from app.core.ratelimit import upload_limiter
from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.integrations.minio_client import get_minio, presigned_get_url
from app.integrations.mongo import get_mongo_db
from app.models.paper import Paper
from app.models.user import User
from app.models.user_tag import PaperTag, UserTag
from app.schemas.uploads import PaperMetaUpdate, TitleUpdate

router = APIRouter(prefix="/uploads", tags=["uploads"])
settings = get_settings()
MAX_SIZE = 50 * 1024 * 1024


def _render_cover(pdf_bytes: bytes) -> bytes | None:
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        page = doc.load_page(0)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4))
        data = pix.tobytes("png")
        doc.close()
        return data
    except Exception:  # noqa: BLE001
        return None


async def _create_paper_from_upload(
    file: UploadFile, user: User, db: AsyncSession, tag_ids: list[int] | None = None,
    space_id: int | None = None, category_id: int | None = None,
) -> Paper:
    """校验 PDF、上传 MinIO、生成封面、写入私有库并创建解析任务。"""
    filename = file.filename or "untitled.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="仅支持 PDF 文件")

    data = await file.read()
    if len(data) > MAX_SIZE:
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
    cover_bytes = await asyncio.to_thread(_render_cover, data)
    if cover_bytes:
        cover_key = f"papers/{uuid.uuid4().hex}.png"
        await asyncio.to_thread(
            minio.put_object,
            settings.minio_bucket_covers,
            cover_key,
            io.BytesIO(cover_bytes),
            len(cover_bytes),
            content_type="image/png",
        )

    title = Path(filename).stem[:500].strip() or "未命名文献"
    # 验证空间成员资格
    visibility = "private"
    if space_id:
        from app.models.space import SpaceMember
        member = await db.scalar(
            select(SpaceMember).where(
                SpaceMember.space_id == space_id, SpaceMember.user_id == user.id
            )
        )
        if member is None:
            raise HTTPException(status_code=403, detail="你不是该空间成员")
        visibility = "shared"
    paper = Paper(
        title=title,
        authors=[],
        lang="mixed",
        keywords=[],
        pdf_key=pdf_key,
        cover_key=cover_key,
        owner_id=user.id,
        space_id=space_id,
        visibility=visibility,
        status="online",
        chunk_status="pending",
        category_id=category_id,
    )
    db.add(paper)
    await db.flush()
    await db.execute(
        text("INSERT INTO parse_jobs (paper_id, status) VALUES (:pid, 'queued')"),
        {"pid": paper.id},
    )
    # 关联标签
    if tag_ids:
        valid_tags = list(
            await db.scalars(
                select(UserTag).where(
                    UserTag.id.in_(tag_ids),
                    UserTag.user_id == user.id,
                )
            )
        )
        for tag in valid_tags:
            db.add(PaperTag(paper_id=paper.id, tag_id=tag.id))
    await db.commit()
    return paper


@router.post("")
async def upload_paper(
    request: Request,
    file: UploadFile = File(...),
    tag_ids: str = Form(default=""),
    space_id: int | None = Form(default=None),
    category_id: int | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    upload_limiter.check(f"user:{user.id}")
    # 解析 tag_ids（逗号分隔的字符串，如 "1,3,5"）
    parsed_tag_ids: list[int] = []
    if tag_ids.strip():
        for part in tag_ids.split(","):
            part = part.strip()
            if part.isdigit():
                parsed_tag_ids.append(int(part))
    paper = await _create_paper_from_upload(
        file, user, db, tag_ids=parsed_tag_ids or None, space_id=space_id,
        category_id=category_id,
    )
    return {
        "id": paper.id,
        "title": paper.title,
        "chunk_status": "pending",
        "message": "上传成功，已加入解析队列（约 1-2 分钟）",
    }


@router.get("/my")
async def my_uploads(
    page: int = 1,
    size: int = 20,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    page = max(1, page)
    size = max(1, min(size, 100))
    offset = (page - 1) * size

    # 总数
    total = await db.scalar(
        select(func.count(Paper.id)).where(Paper.owner_id == user.id)
    ) or 0

    rows = (
        await db.execute(
            text(
                "SELECT p.id, p.title, p.chunk_status, p.status, p.created_at, p.cover_key, "
                "p.category_id "
                "FROM papers p WHERE p.owner_id = :uid ORDER BY p.id DESC LIMIT :lim OFFSET :off"
            ),
            {"uid": user.id, "lim": size, "off": offset},
        )
    ).all()

    # 批量查询每篇文献的标签
    paper_ids = [row.id for row in rows]
    tag_map: dict[int, list[dict]] = {}
    if paper_ids:
        tag_rows = await db.execute(
            select(PaperTag.paper_id, UserTag.id, UserTag.name, UserTag.color)
            .join(UserTag, UserTag.id == PaperTag.tag_id)
            .where(PaperTag.paper_id.in_(paper_ids))
            .order_by(UserTag.sort, UserTag.id)
        )
        for pid, tid, tname, tcolor in tag_rows:
            tag_map.setdefault(pid, []).append({"id": tid, "name": tname, "color": tcolor})

    # 批量查询分类名称
    cat_ids = {row.category_id for row in rows if row.category_id}
    cat_map: dict[int, str] = {}
    if cat_ids:
        from app.models.category import Category
        cats = list(await db.scalars(select(Category).where(Category.id.in_(cat_ids))))
        cat_map = {c.id: c.name for c in cats}

    items = []
    for row in rows:
        item = dict(row._mapping)
        cover_key = item.pop("cover_key", None)
        if cover_key:
            try:
                item["cover_url"] = await asyncio.to_thread(
                    presigned_get_url, settings.minio_bucket_covers, cover_key
                )
            except Exception:  # noqa: BLE001
                item["cover_url"] = None
        else:
            item["cover_url"] = None
        item["tags"] = tag_map.get(row.id, [])
        item["category_id"] = row.category_id
        item["category_name"] = cat_map.get(row.category_id) if row.category_id else None
        items.append(item)
    return {"items": items, "total": total, "page": page, "size": size}


@router.patch("/{paper_id}")
async def update_upload(
    paper_id: int,
    payload: TitleUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")
    paper.title = payload.title
    await db.commit()
    return {"ok": True}


@router.put("/{paper_id}/meta")
async def update_paper_meta(
    paper_id: int,
    payload: PaperMetaUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新文献元数据（标题 / 作者 / 期刊 / 年份 / 摘要 / 关键词 / 语言 / 分类）。"""
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")
    data = payload.model_dump(exclude_unset=True)
    # authors 从前端传来的是 list[str]，DB 存的是 list[dict]
    if "authors" in data and isinstance(data["authors"], list):
        data["authors"] = [{"name": n} for n in data["authors"] if n and n.strip()]
    # category_id 可以显式设为 None（取消分类）
    if "category_id" in data:
        paper.category_id = data["category_id"]
        data.pop("category_id")
    for key, value in data.items():
        if value is not None:
            setattr(paper, key, value)
    await db.commit()
    return {"ok": True}


@router.delete("/{paper_id}")
async def delete_upload(
    paper_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")

    pdf_key, cover_key = paper.pdf_key, paper.cover_key
    await db.delete(paper)  # chunks / parse_jobs 由外键级联删除
    await db.commit()

    # 清理外部存储与索引（尽力而为）
    try:
        minio = get_minio()
        await asyncio.to_thread(minio.remove_object, settings.minio_bucket_pdfs, pdf_key)
        if cover_key:
            await asyncio.to_thread(
                minio.remove_object, settings.minio_bucket_covers, cover_key
            )
    except Exception:  # noqa: BLE001
        pass
    try:
        es = get_es()
        await es.delete_by_query(
            index="paper_chunks",
            query={"term": {"paper_id": paper_id}},
            refresh=True,
            conflicts="proceed",
        )
        await es.delete(index="papers", id=str(paper_id), ignore=[404])
    except Exception:  # noqa: BLE001
        pass
    try:
        client = get_milvus()
        client.delete(collection_name="chunk_vectors", filter=f"paper_id == {paper_id}")
        client.delete(collection_name="paper_summary_vectors", filter=f"paper_id == {paper_id}")
    except Exception:  # noqa: BLE001
        pass
    try:
        await get_mongo_db()["parse_results"].delete_one({"paper_id": paper_id})
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True}
