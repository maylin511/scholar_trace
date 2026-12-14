"""收藏接口：添加 / 取消 / 我的收藏列表。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.papers import _cover_url, _to_card
from app.core.deps import get_current_user, get_db
from app.models.category import Category
from app.models.paper import Paper
from app.models.user import User
from app.schemas.papers import PaperCardOut

router = APIRouter(prefix="/favorites", tags=["favorites"])


def _accessible(paper: Paper, user: User) -> bool:
    return paper.status == "online" and (
        paper.visibility == "public" or paper.owner_id == user.id
    )


@router.post("/{paper_id}")
async def add_favorite(
    paper_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None or not _accessible(paper, user):
        raise HTTPException(status_code=404, detail="文献不存在")

    exists = await db.scalar(
        text("SELECT id FROM favorites WHERE user_id=:u AND paper_id=:p LIMIT 1"),
        {"u": user.id, "p": paper_id},
    )
    if exists is None:
        await db.execute(
            text("INSERT INTO favorites (user_id, paper_id) VALUES (:u, :p)"),
            {"u": user.id, "p": paper_id},
        )
        await db.execute(
            text("UPDATE papers SET favorite_count = favorite_count + 1 WHERE id=:p"),
            {"p": paper_id},
        )
        await db.commit()

    count = await db.scalar(
        text("SELECT favorite_count FROM papers WHERE id=:p"), {"p": paper_id}
    )
    return {"favorited": True, "favorite_count": count or 0}


@router.delete("/{paper_id}")
async def remove_favorite(
    paper_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text("DELETE FROM favorites WHERE user_id=:u AND paper_id=:p"),
        {"u": user.id, "p": paper_id},
    )
    if result.rowcount:
        await db.execute(
            text(
                "UPDATE papers SET favorite_count = GREATEST(favorite_count - 1, 0) "
                "WHERE id=:p"
            ),
            {"p": paper_id},
        )
    await db.commit()

    count = await db.scalar(
        text("SELECT favorite_count FROM papers WHERE id=:p"), {"p": paper_id}
    )
    return {"favorited": False, "favorite_count": count or 0}


@router.get("", response_model=list[PaperCardOut])
async def list_favorites(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    id_rows = (
        await db.execute(
            text(
                "SELECT paper_id FROM favorites WHERE user_id=:u "
                "ORDER BY created_at DESC LIMIT 200"
            ),
            {"u": user.id},
        )
    ).all()
    paper_ids = [row.paper_id for row in id_rows]
    if not paper_ids:
        return []

    papers = list(await db.scalars(select(Paper).where(Paper.id.in_(paper_ids))))
    by_id = {paper.id: paper for paper in papers}
    cats = {c.id: c.name for c in await db.scalars(select(Category))}

    items: list[PaperCardOut] = []
    for paper_id in paper_ids:
        paper = by_id.get(paper_id)
        if paper is None or not _accessible(paper, user):
            continue
        items.append(_to_card(paper, cats.get(paper.category_id), await _cover_url(paper)))
    return items
