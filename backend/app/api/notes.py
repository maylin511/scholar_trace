"""文献笔记：个人笔记 + 课题空间共享笔记。

个人笔记 visibility=private，仅作者自己可见；
空间笔记 visibility=shared + space_id，空间成员可见。
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db
from app.models.paper import Paper
from app.models.space import SpaceMember
from app.models.user import User
from app.schemas.notes import NotePayload

router = APIRouter(prefix="/notes", tags=["notes"])


def _parse_json(value, default):
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


async def _linked_papers(db: AsyncSession, paper_ids, user: User | None) -> list[dict]:
    """关联文献：返回当前用户拥有或同空间共享的文献。"""
    ids = [int(x) for x in (paper_ids or []) if isinstance(x, int)][:10]
    if not ids:
        return []
    rows = list(await db.scalars(select(Paper).where(Paper.id.in_(ids))))
    papers: list[dict] = []
    for paper in rows:
        # 自己的文献 或 共享到空间的文献
        if user is not None and (paper.owner_id == user.id or paper.visibility == "shared"):
            papers.append({"id": paper.id, "title": paper.title})
    return papers


def _item(row) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "status": getattr(row, "status", "approved"),
        "visibility": getattr(row, "visibility", "private"),
        "space_id": getattr(row, "space_id", None),
        "tags": _parse_json(getattr(row, "tags", None), []),
        "paper_ids": _parse_json(getattr(row, "paper_ids", None), []),
        "reject_reason": None,
        "username": getattr(row, "username", None),
        "created_at": row.created_at,
        "updated_at": getattr(row, "updated_at", None),
        "excerpt": (getattr(row, "content", "") or "")[:120],
    }


@router.post("")
async def create_note(
    payload: NotePayload,
    space_id: int | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    visibility = "private"
    sid = None
    if space_id:
        member = await db.scalar(
            select(SpaceMember).where(
                SpaceMember.space_id == space_id, SpaceMember.user_id == user.id
            )
        )
        if member is None:
            raise HTTPException(status_code=403, detail="你不是该空间成员")
        visibility = "shared"
        sid = space_id

    result = await db.execute(
        text(
            "INSERT INTO notes (user_id, space_id, title, content, paper_ids, tags, visibility, status) "
            "VALUES (:uid, :sid, :t, :c, :pids, :tags, :vis, 'approved')"
        ),
        {
            "uid": user.id,
            "sid": sid,
            "t": payload.title,
            "c": payload.content,
            "pids": json.dumps(payload.paper_ids[:10]),
            "tags": json.dumps(payload.tags[:10], ensure_ascii=False),
            "vis": visibility,
        },
    )
    await db.commit()
    note_id = result.lastrowid
    return {"id": note_id, "status": "approved", "visibility": visibility, "space_id": sid}


@router.get("")
async def list_notes(
    keyword: str | None = None,
    space_id: int | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """列出笔记：个人笔记 + 空间共享笔记。"""
    if space_id:
        # 空间笔记：验证成员资格
        member = await db.scalar(
            select(SpaceMember).where(
                SpaceMember.space_id == space_id, SpaceMember.user_id == user.id
            )
        )
        if member is None:
            raise HTTPException(status_code=403, detail="你不是该空间成员")
        conditions = ["n.space_id=:sid"]
        params: dict = {"sid": space_id}
    else:
        # 个人笔记 + 用户所在所有空间的共享笔记
        space_ids = list(await db.scalars(
            select(SpaceMember.space_id).where(SpaceMember.user_id == user.id)
        ))
        if space_ids:
            # 安全构造 IN 子句（space_ids 为整数列表，来自数据库）
            id_list = ",".join(str(int(i)) for i in space_ids)
            conditions = [f"(n.user_id=:uid OR n.space_id IN ({id_list}))"]
            params = {"uid": user.id}
        else:
            conditions = ["n.user_id=:uid"]
            params = {"uid": user.id}

    if keyword:
        conditions.append("(n.title LIKE :kw OR n.content LIKE :kw)")
        params["kw"] = f"%{keyword}%"
    where = " AND ".join(conditions)
    total = (
        await db.execute(text(f"SELECT COUNT(*) FROM notes n WHERE {where}"), params)
    ).scalar() or 0
    params.update({"limit": size, "offset": (page - 1) * size})
    rows = (
        await db.execute(
            text(
                "SELECT n.id, n.title, n.content, n.tags, n.paper_ids, n.visibility, n.space_id, "
                "n.status, n.reject_reason, n.created_at, n.updated_at, u.username "
                f"FROM notes n LEFT JOIN users u ON u.id = n.user_id WHERE {where} "
                "ORDER BY n.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).all()
    return {"total": total, "items": [_item(row) for row in rows]}


@router.get("/{note_id}")
async def get_note(
    note_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            text(
                "SELECT n.*, u.username FROM notes n LEFT JOIN users u ON u.id = n.user_id "
                "WHERE n.id=:id"
            ),
            {"id": note_id},
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="笔记不存在")

    # 权限：作者本人 或 同空间成员
    is_owner = row.user_id == user.id
    if not is_owner and row.space_id:
        member = await db.scalar(
            select(SpaceMember).where(
                SpaceMember.space_id == row.space_id, SpaceMember.user_id == user.id
            )
        )
        if member is None:
            raise HTTPException(status_code=404, detail="笔记不存在")
    elif not is_owner:
        raise HTTPException(status_code=404, detail="笔记不存在")

    paper_ids = _parse_json(row.paper_ids, [])
    return {
        "id": row.id,
        "title": row.title,
        "content": row.content,
        "status": "approved",
        "visibility": getattr(row, "visibility", "private"),
        "space_id": getattr(row, "space_id", None),
        "tags": _parse_json(row.tags, []),
        "papers": await _linked_papers(db, paper_ids, user),
        "username": row.username,
        "reject_reason": None,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "is_owner": is_owner,
        "can_edit": is_owner,
    }


@router.patch("/{note_id}")
async def update_note(
    note_id: int,
    payload: NotePayload,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            text("SELECT id, user_id FROM notes WHERE id=:id"),
            {"id": note_id},
        )
    ).first()
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="笔记不存在")

    await db.execute(
        text(
            "UPDATE notes SET title=:t, content=:c, paper_ids=:pids, tags=:tags, "
            "visibility='private', status='approved', reject_reason=NULL, "
            "reviewer_id=NULL, reviewed_at=NULL WHERE id=:id"
        ),
        {
            "t": payload.title,
            "c": payload.content,
            "pids": json.dumps(payload.paper_ids[:10]),
            "tags": json.dumps(payload.tags[:10], ensure_ascii=False),
            "id": note_id,
        },
    )
    await db.commit()
    return {"ok": True, "status": "approved", "visibility": "private"}


@router.delete("/{note_id}")
async def delete_note(
    note_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text("DELETE FROM notes WHERE id=:id AND user_id=:uid"),
        {"id": note_id, "uid": user.id},
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="笔记不存在")
    await db.commit()
    return {"ok": True}
