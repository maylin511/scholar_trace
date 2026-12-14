"""文献浏览接口：分类 / 列表（筛选+分页+搜索）/ 详情 / PDF 预签名地址。"""
import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_current_user, get_current_user_optional, get_db
from app.integrations.milvus import get_milvus
from app.integrations.minio_client import presigned_get_url
from app.models.category import Category
from app.models.paper import Paper
from app.models.user import User
from app.models.user_tag import PaperTag, UserTag
from app.schemas.papers import CategoryOut, PageOut, PaperCardOut, PaperDetailOut
from app.services.llm.models import embed_texts
from app.services.retrieval.search import recommend_papers

router = APIRouter(tags=["papers"])
settings = get_settings()


def _summary(paper: Paper) -> str | None:
    if paper.ai_summary and isinstance(paper.ai_summary, dict):
        line = paper.ai_summary.get("one_line") or paper.ai_summary.get("summary")
        if line:
            return line
    if paper.abstract:
        text = paper.abstract.strip().replace("\n", " ")
        return text[:160] + ("…" if len(text) > 160 else "")
    return None


async def _cover_url(paper: Paper) -> str | None:
    if not paper.cover_key:
        return None
    try:
        return await asyncio.to_thread(
            presigned_get_url, settings.minio_bucket_covers, paper.cover_key
        )
    except Exception:
        return None


def _to_card(paper: Paper, cat_name: str | None, cover_url: str | None, tags: list[dict] | None = None) -> PaperCardOut:
    return PaperCardOut(
        id=paper.id,
        title=paper.title,
        authors=paper.authors or [],
        venue=paper.venue,
        year=paper.year,
        lang=paper.lang,
        category=cat_name,
        category_id=paper.category_id,
        tags=tags or [],
        summary=_summary(paper),
        cover_url=cover_url,
        favorite_count=paper.favorite_count,
        view_count=paper.view_count,
        chunk_status=paper.chunk_status,
        read_status=paper.read_status,
    )


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    if user is None:
        return []
    rows = await db.scalars(
        select(Category)
        .where(Category.owner_id == user.id)
        .order_by(Category.sort, Category.id)
    )
    cats = list(rows)
    # 统计当前用户可见文献中各分类的文献数
    counts: dict[int, int] = {}
    if user:
        from app.models.space import SpaceMember
        space_ids = list(await db.scalars(
            select(SpaceMember.space_id).where(SpaceMember.user_id == user.id)
        ))
        conditions = [Paper.owner_id == user.id]
        if space_ids:
            conditions.append(Paper.space_id.in_(space_ids))
        count_rows = await db.execute(
            select(Paper.category_id, func.count(Paper.id))
            .where(Paper.category_id.is_not(None), or_(*conditions))
            .group_by(Paper.category_id)
        )
        counts = {row[0]: row[1] for row in count_rows}
    return [
        CategoryOut(id=c.id, name=c.name, slug=c.slug, paper_count=counts.get(c.id, 0))
        for c in cats
    ]


@router.post("/categories")
async def create_category(
    payload: dict,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建个人分类。"""
    import re
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="分类名称不能为空")
    # 自动生成 slug
    slug = (payload.get("slug") or "").strip()
    if not slug:
        slug = re.sub(r'[^a-zA-Z0-9\u4e00-\u9fff]+', '-', name).strip('-').lower() or f"cat-{name[:10]}"
    sort = payload.get("sort", 0)
    category = Category(name=name, slug=slug, sort=sort, owner_id=user.id)
    db.add(category)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=409, detail="分类标识已存在")
    await db.refresh(category)
    return {"id": category.id, "name": category.name, "slug": category.slug}


@router.patch("/categories/{category_id}")
async def update_category(
    category_id: int,
    payload: dict,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新个人分类。"""
    category = await db.get(Category, category_id)
    if category is None or category.owner_id != user.id:
        raise HTTPException(status_code=404, detail="分类不存在")
    if "name" in payload and payload["name"]:
        category.name = payload["name"]
    if "sort" in payload:
        category.sort = payload["sort"]
    await db.commit()
    return {"ok": True}


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: int,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除个人分类（文献的 category_id 置空）。"""
    category = await db.get(Category, category_id)
    if category is None or category.owner_id != user.id:
        raise HTTPException(status_code=404, detail="分类不存在")
    # 解除文献关联
    await db.execute(
        text("UPDATE papers SET category_id=NULL WHERE category_id=:cid"),
        {"cid": category_id},
    )
    await db.delete(category)
    await db.commit()
    return {"ok": True}


@router.get("/papers", response_model=PageOut)
async def list_papers(
    category: str | None = Query(default=None, description="分类 slug，如 rag"),
    year_from: int | None = None,
    year_to: int | None = None,
    lang: str | None = Query(default=None, pattern="^(zh|en|mixed)$"),
    keyword: str | None = Query(default=None, max_length=100),
    sort: str = Query(default="latest", pattern="^(latest|favorites)$"),
    scope: str = Query(default="mine", pattern="^(mine|space)$"),
    space_id: int | None = Query(default=None, description="空间 ID（scope=space 时必填）"),
    tag_id: int | None = Query(default=None, description="用户自定义标签 ID"),
    chunk_status: str | None = Query(
        default=None, pattern="^(pending|parsing|indexing|ready|failed)$"
    ),
    read_status: str | None = Query(
        default=None, pattern="^(unread|reading|read)$"
    ),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=12, ge=1, le=50),
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    if user is None:
        raise HTTPException(status_code=401, detail="登录后可浏览文献库")

    if scope == "space":
        if space_id is None:
            raise HTTPException(status_code=400, detail="scope=space 时需提供 space_id")
        # 验证用户是否为空间成员
        from app.models.space import SpaceMember
        member = await db.scalar(
            select(SpaceMember).where(
                SpaceMember.space_id == space_id, SpaceMember.user_id == user.id
            )
        )
        if member is None:
            raise HTTPException(status_code=403, detail="你不是该空间成员")
        conditions = [Paper.space_id == space_id]
    else:
        conditions = [Paper.owner_id == user.id]
    if chunk_status:
        conditions.append(Paper.chunk_status == chunk_status)
    if read_status:
        conditions.append(Paper.read_status == read_status)
    join_category = bool(category)
    if category:
        conditions.append(Category.slug == category)
    if year_from:
        conditions.append(Paper.year >= year_from)
    if year_to:
        conditions.append(Paper.year <= year_to)
    if lang:
        conditions.append(Paper.lang == lang)
    if keyword:
        like = f"%{keyword.strip()}%"
        # 数据量小先用 MySQL LIKE；后续检索模块接入 ES multi_match
        conditions.append(or_(Paper.title.like(like), Paper.abstract.like(like)))

    # 标签筛选：通过 paper_tags 关联表过滤
    join_paper_tags = False
    if tag_id:
        if user is None:
            raise HTTPException(status_code=401, detail="登录后可按标签筛选")
        # 确保标签属于当前用户
        tag = await db.scalar(
            select(UserTag).where(UserTag.id == tag_id, UserTag.user_id == user.id)
        )
        if tag is None:
            raise HTTPException(status_code=404, detail="标签不存在")
        join_paper_tags = True
        conditions.append(PaperTag.tag_id == tag_id)

    stmt = select(Paper)
    count_stmt = select(func.count(Paper.id))
    if join_category:
        stmt = stmt.join(Category, Paper.category_id == Category.id)
        count_stmt = count_stmt.join(Category, Paper.category_id == Category.id)
    if join_paper_tags:
        stmt = stmt.join(PaperTag, PaperTag.paper_id == Paper.id)
        count_stmt = count_stmt.join(PaperTag, PaperTag.paper_id == Paper.id)
    stmt = stmt.where(*conditions)
    count_stmt = count_stmt.where(*conditions)

    total = await db.scalar(count_stmt) or 0
    order = Paper.favorite_count.desc() if sort == "favorites" else Paper.created_at.desc()
    stmt = stmt.order_by(order, Paper.id.desc()).offset((page - 1) * size).limit(size)
    papers = list(await db.scalars(stmt))

    cats = {c.id: c.name for c in await db.scalars(select(Category))}
    # 批量加载标签
    paper_ids = [p.id for p in papers]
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
    items = []
    for paper in papers:
        cover = await _cover_url(paper)
        items.append(_to_card(paper, cats.get(paper.category_id), cover, tag_map.get(paper.id)))

    return PageOut(items=items, total=total, page=page, size=size)


@router.get("/papers/search", response_model=PageOut)
async def semantic_search_papers(
    q: str = Query(min_length=1, max_length=200, description="自然语言查询"),
    size: int = Query(default=12, ge=1, le=50),
    user: User = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    """语义搜索：用 Milvus 向量 + ES 关键词混合检索个人文献库。"""
    if user is None:
        raise HTTPException(status_code=401, detail="登录后可搜索文献库")
    cards = await recommend_papers(q.strip(), top_k=size, owner_ids=(user.id,))
    cats = {c.id: c.name for c in await db.scalars(select(Category))}
    items = []
    valid_papers: list[Paper] = []
    for card in cards[:size]:
        paper = await db.get(Paper, card["paper_id"])
        if paper is None or paper.status != "online":
            continue
        valid_papers.append(paper)
    # 批量加载标签
    paper_ids = [p.id for p in valid_papers]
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
    for paper in valid_papers:
        cover = await _cover_url(paper)
        items.append(_to_card(paper, cats.get(paper.category_id), cover, tag_map.get(paper.id)))
    return PageOut(items=items, total=len(items), page=1, size=size)


@router.patch("/papers/{paper_id}/read-status")
async def update_read_status(
    paper_id: int,
    status: str = Query(pattern="^(unread|reading|read)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")
    paper.read_status = status
    await db.commit()
    return {"ok": True, "read_status": status}


@router.get("/papers/{paper_id}", response_model=PaperDetailOut)
async def get_paper(
    paper_id: int,
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.status != "online":
        raise HTTPException(status_code=404, detail="文献不存在")
    # 私有文献仅所有者可见
    if user is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")

    paper.view_count += 1
    await db.commit()

    cats = {c.id: c.name for c in await db.scalars(select(Category))}
    cover = await _cover_url(paper)
    # 加载标签
    tag_rows = await db.execute(
        select(PaperTag.paper_id, UserTag.id, UserTag.name, UserTag.color)
        .join(UserTag, UserTag.id == PaperTag.tag_id)
        .where(PaperTag.paper_id == paper.id)
        .order_by(UserTag.sort, UserTag.id)
    )
    tags = [{"id": tid, "name": tname, "color": tcolor} for _, tid, tname, tcolor in tag_rows]
    card = _to_card(paper, cats.get(paper.category_id), cover, tags)
    detail = card.model_dump()
    detail.update(
        {
            "arxiv_id": paper.arxiv_id,
            "doi": paper.doi,
            "abstract": paper.abstract,
            "keywords": paper.keywords,
            "ai_summary": paper.ai_summary,
            "chunk_status": paper.chunk_status,
            "status": paper.status,
            "created_at": paper.created_at,
        }
    )
    if user is not None:
        favorite = await db.scalar(
            text(
                "SELECT 1 FROM favorites WHERE user_id=:u AND paper_id=:p LIMIT 1"
            ),
            {"u": user.id, "p": paper_id},
        )
        detail["is_favorited"] = bool(favorite)
    return PaperDetailOut(**detail)


@router.get("/papers/{paper_id}/similar", response_model=list[PaperCardOut])
async def similar_papers(
    paper_id: int,
    limit: int = Query(default=4, ge=1, le=8),
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.status != "online":
        raise HTTPException(status_code=404, detail="文献不存在")
    if user is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")

    ai_summary = paper.ai_summary if isinstance(paper.ai_summary, dict) else None
    # 与 parse_worker 索引时的文本保持一致：one_line + contribution + title
    seed_text = " ".join(
        filter(
            None,
            [
                (ai_summary or {}).get("one_line"),
                (ai_summary or {}).get("contribution"),
                paper.title,
            ]
        )
    ).strip() or paper.title
    vectors = await asyncio.to_thread(embed_texts, [seed_text])
    if not vectors:
        return []

    # 同时搜索用户的私有文献(owner_id=user.id)和公共文献(owner_id=0)
    owner_ids: tuple[int, ...] = (user.id, 0)
    expr = (
        "owner_id in ["
        + ",".join(str(o) for o in sorted(set(owner_ids)))
        + f"] and paper_id != {paper_id}"
    )

    def _search() -> list[int]:
        client = get_milvus()
        # 多搜一些候选，防止离线文献被过滤后不足 limit 条
        result = client.search(
            collection_name="paper_summary_vectors",
            data=[vectors[0]],
            filter=expr,
            limit=limit * 3,
            output_fields=["paper_id"],
            search_params={"metric_type": "IP", "params": {"ef": 64}},
        )
        hits = result[0] if result else []
        return [
            int(hit.get("entity", {}).get("paper_id", hit.get("id"))) for hit in hits
        ]

    paper_ids = await asyncio.to_thread(_search)
    if not paper_ids:
        return []

    papers = list(await db.scalars(select(Paper).where(Paper.id.in_(paper_ids))))
    by_id = {paper.id: paper for paper in papers}
    cats = {c.id: c.name for c in await db.scalars(select(Category))}
    cards: list[PaperCardOut] = []
    for related_id in paper_ids:
        related = by_id.get(related_id)
        if related is None or related.status != "online":
            continue
        # 只显示用户自己的文献或公共文献
        if user is not None and related.owner_id != user.id and related.visibility != "public":
            continue
        cards.append(
            _to_card(related, cats.get(related.category_id), await _cover_url(related))
        )
    return cards[:limit]


@router.get("/papers/{paper_id}/pdf-url")
async def get_pdf_url(
    paper_id: int,
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or not paper.pdf_key or paper.status != "online":
        raise HTTPException(status_code=404, detail="文献不存在")
    if user is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")
    url = await asyncio.to_thread(
        presigned_get_url, settings.minio_bucket_pdfs, paper.pdf_key, 60
    )
    return {"url": url, "expires_in": 3600}
