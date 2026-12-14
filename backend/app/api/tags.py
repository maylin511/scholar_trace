"""用户自定义标签管理 + 文献-标签关联。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db
from app.models.paper import Paper
from app.models.user import User
from app.models.user_tag import PaperTag, UserTag
from app.schemas.tags import PaperTagUpdate, TagCreate, TagOut, TagUpdate

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagOut])
async def list_tags(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """列出当前用户的所有标签（含每个标签下的文献数量）。"""
    tags = list(
        await db.scalars(
            select(UserTag).where(UserTag.user_id == user.id).order_by(UserTag.sort, UserTag.id)
        )
    )
    if not tags:
        return []
    # 批量统计每个标签的文献数
    counts_rows = await db.execute(
        select(PaperTag.tag_id, func.count(PaperTag.paper_id))
        .where(PaperTag.tag_id.in_([t.id for t in tags]))
        .group_by(PaperTag.tag_id)
    )
    counts = {tid: cnt for tid, cnt in counts_rows}
    return [
        TagOut(
            id=t.id,
            name=t.name,
            color=t.color,
            sort=t.sort,
            paper_count=counts.get(t.id, 0),
            created_at=t.created_at,
        )
        for t in tags
    ]


@router.post("", response_model=TagOut, status_code=201)
async def create_tag(
    payload: TagCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建新标签。"""
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="标签名不能为空")
    # 检查重名
    existing = await db.scalar(
        select(UserTag).where(UserTag.user_id == user.id, UserTag.name == name)
    )
    if existing:
        raise HTTPException(status_code=409, detail="标签名已存在")
    tag = UserTag(user_id=user.id, name=name, color=payload.color)
    db.add(tag)
    await db.commit()
    await db.refresh(tag)
    return TagOut(id=tag.id, name=tag.name, color=tag.color, sort=tag.sort, paper_count=0, created_at=tag.created_at)


@router.patch("/{tag_id}", response_model=TagOut)
async def update_tag(
    tag_id: int,
    payload: TagUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """修改标签（名称/颜色/排序）。"""
    tag = await db.scalar(
        select(UserTag).where(UserTag.id == tag_id, UserTag.user_id == user.id)
    )
    if tag is None:
        raise HTTPException(status_code=404, detail="标签不存在")
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="标签名不能为空")
        # 检查重名（排除自己）
        dup = await db.scalar(
            select(UserTag).where(
                UserTag.user_id == user.id,
                UserTag.name == name,
                UserTag.id != tag_id,
            )
        )
        if dup:
            raise HTTPException(status_code=409, detail="标签名已存在")
        tag.name = name
    if payload.color is not None:
        tag.color = payload.color
    if payload.sort is not None:
        tag.sort = payload.sort
    await db.commit()
    await db.refresh(tag)
    # 统计文献数
    cnt = await db.scalar(select(func.count(PaperTag.paper_id)).where(PaperTag.tag_id == tag.id)) or 0
    return TagOut(id=tag.id, name=tag.name, color=tag.color, sort=tag.sort, paper_count=cnt, created_at=tag.created_at)


@router.delete("/{tag_id}")
async def delete_tag(
    tag_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除标签（同时解除与文献的关联）。"""
    tag = await db.scalar(
        select(UserTag).where(UserTag.id == tag_id, UserTag.user_id == user.id)
    )
    if tag is None:
        raise HTTPException(status_code=404, detail="标签不存在")
    await db.delete(tag)  # paper_tags 通过 ON DELETE CASCADE 自动清理
    await db.commit()
    return {"ok": True}


# ---- 文献-标签关联 ----

@router.get("/papers/{paper_id}")
async def get_paper_tags(
    paper_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取某篇文献的标签列表（仅限自己的文献）。"""
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")
    rows = await db.execute(
        select(UserTag)
        .join(PaperTag, PaperTag.tag_id == UserTag.id)
        .where(PaperTag.paper_id == paper_id)
        .order_by(UserTag.sort, UserTag.id)
    )
    tags = list(rows.scalars())
    return {
        "tags": [
            {"id": t.id, "name": t.name, "color": t.color}
            for t in tags
        ]
    }


@router.put("/papers/{paper_id}")
async def set_paper_tags(
    paper_id: int,
    payload: PaperTagUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """设置文献的标签（完全替换）。仅限自己的文献。"""
    paper = await db.get(Paper, paper_id)
    if paper is None or paper.owner_id != user.id:
        raise HTTPException(status_code=404, detail="文献不存在")
    # 清除旧关联
    await db.execute(
        delete(PaperTag).where(PaperTag.paper_id == paper_id)
    )
    # 验证 tag_ids 都属于当前用户
    if payload.tag_ids:
        valid_tags = list(
            await db.scalars(
                select(UserTag).where(
                    UserTag.id.in_(payload.tag_ids),
                    UserTag.user_id == user.id,
                )
            )
        )
        for tag in valid_tags:
            db.add(PaperTag(paper_id=paper_id, tag_id=tag.id))
    await db.commit()
    return {"ok": True}
