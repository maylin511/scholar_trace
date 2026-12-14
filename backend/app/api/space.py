"""课题空间接口：创建 / 列表 / 详情 / 成员管理。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db
from app.models.paper import Paper
from app.models.space import Space, SpaceMember
from app.models.user import User
from app.schemas.space import (
    MemberAdd,
    MemberOut,
    MemberRoleUpdate,
    SpaceCreate,
    SpaceDetailOut,
    SpaceOut,
    SpaceUpdate,
)

router = APIRouter(prefix="/spaces", tags=["spaces"])


async def _check_space_member(db: AsyncSession, space_id: int, user_id: int) -> SpaceMember:
    member = await db.scalar(
        select(SpaceMember).where(
            SpaceMember.space_id == space_id, SpaceMember.user_id == user_id
        )
    )
    if member is None:
        raise HTTPException(status_code=403, detail="你不是该空间成员")
    return member


async def _check_space_admin(db: AsyncSession, space_id: int, user_id: int) -> SpaceMember:
    member = await _check_space_member(db, space_id, user_id)
    if member.role != "admin":
        raise HTTPException(status_code=403, detail="需要空间管理员权限")
    return member


async def _member_count(db: AsyncSession, space_id: int) -> int:
    return await db.scalar(
        select(func.count(SpaceMember.id)).where(SpaceMember.space_id == space_id)
    ) or 0


async def _paper_count(db: AsyncSession, space_id: int) -> int:
    return await db.scalar(
        select(func.count(Paper.id)).where(Paper.space_id == space_id)
    ) or 0


async def _note_count(db: AsyncSession, space_id: int) -> int:
    result = await db.execute(
        text("SELECT COUNT(*) FROM notes WHERE space_id = :sid"), {"sid": space_id}
    )
    return result.scalar() or 0


@router.post("", response_model=SpaceOut, status_code=201)
async def create_space(
    payload: SpaceCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    space = Space(name=payload.name, description=payload.description, owner_id=user.id)
    db.add(space)
    await db.flush()
    db.add(SpaceMember(space_id=space.id, user_id=user.id, role="admin"))
    await db.commit()
    await db.refresh(space)
    return SpaceOut(
        id=space.id,
        name=space.name,
        description=space.description,
        owner_id=space.owner_id,
        member_count=1,
        paper_count=0,
        note_count=0,
        my_role="admin",
        created_at=space.created_at,
    )


@router.get("", response_model=list[SpaceOut])
async def list_my_spaces(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """列出当前用户加入的所有空间。"""
    rows = (
        await db.execute(
            select(Space, SpaceMember.role)
            .join(SpaceMember, SpaceMember.space_id == Space.id)
            .where(SpaceMember.user_id == user.id)
            .order_by(Space.created_at.desc())
        )
    ).all()

    results = []
    for space, my_role in rows:
        results.append(
            SpaceOut(
                id=space.id,
                name=space.name,
                description=space.description,
                owner_id=space.owner_id,
                member_count=await _member_count(db, space.id),
                paper_count=await _paper_count(db, space.id),
                note_count=await _note_count(db, space.id),
                my_role=my_role,
                created_at=space.created_at,
            )
        )
    return results


@router.get("/{space_id}", response_model=SpaceDetailOut)
async def get_space_detail(
    space_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    space = await db.get(Space, space_id)
    if space is None:
        raise HTTPException(status_code=404, detail="空间不存在")
    await _check_space_member(db, space_id, user.id)

    member_rows = (
        await db.execute(
            select(SpaceMember, User)
            .join(User, User.id == SpaceMember.user_id)
            .where(SpaceMember.space_id == space_id)
            .order_by(SpaceMember.joined_at)
        )
    ).all()
    members = [
        MemberOut(
            user_id=m.user_id,
            username=u.username,
            nickname=u.nickname,
            role=m.role,
            joined_at=m.joined_at,
        )
        for m, u in member_rows
    ]

    my_member = next((m for m, _ in member_rows if m.user_id == user.id), None)

    return SpaceDetailOut(
        id=space.id,
        name=space.name,
        description=space.description,
        owner_id=space.owner_id,
        member_count=len(members),
        paper_count=await _paper_count(db, space_id),
        note_count=await _note_count(db, space_id),
        my_role=my_member.role if my_member else "member",
        created_at=space.created_at,
        members=members,
    )


@router.patch("/{space_id}", response_model=SpaceOut)
async def update_space(
    space_id: int,
    payload: SpaceUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    space = await db.get(Space, space_id)
    if space is None:
        raise HTTPException(status_code=404, detail="空间不存在")
    await _check_space_admin(db, space_id, user.id)

    if payload.name is not None:
        space.name = payload.name
    if payload.description is not None:
        space.description = payload.description
    await db.commit()
    await db.refresh(space)

    return SpaceOut(
        id=space.id,
        name=space.name,
        description=space.description,
        owner_id=space.owner_id,
        member_count=await _member_count(db, space_id),
        paper_count=await _paper_count(db, space_id),
        note_count=await _note_count(db, space_id),
        my_role="admin",
        created_at=space.created_at,
    )


@router.delete("/{space_id}")
async def delete_space(
    space_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    space = await db.get(Space, space_id)
    if space is None:
        raise HTTPException(status_code=404, detail="空间不存在")
    if space.owner_id != user.id:
        raise HTTPException(status_code=403, detail="仅空间创建者可删除空间")

    # 解除空间内文献的关联（不删除文献本身）
    papers = await db.scalars(select(Paper).where(Paper.space_id == space_id))
    for p in papers:
        p.space_id = None
        if p.visibility == "shared":
            p.visibility = "private"

    await db.execute(text("DELETE FROM space_members WHERE space_id=:sid"), {"sid": space_id})
    await db.delete(space)
    await db.commit()
    return {"ok": True}


# ---------- 成员管理 ----------


@router.post("/{space_id}/members", status_code=201)
async def add_member(
    space_id: int,
    payload: MemberAdd,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    space = await db.get(Space, space_id)
    if space is None:
        raise HTTPException(status_code=404, detail="空间不存在")
    await _check_space_admin(db, space_id, user.id)

    target = await db.scalar(select(User).where(User.username == payload.username))
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")

    existing = await db.scalar(
        select(SpaceMember).where(
            SpaceMember.space_id == space_id, SpaceMember.user_id == target.id
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="该用户已是空间成员")

    db.add(SpaceMember(space_id=space_id, user_id=target.id, role=payload.role))
    await db.commit()
    return {"ok": True, "user_id": target.id, "username": target.username, "role": payload.role}


@router.delete("/{space_id}/members/{member_user_id}")
async def remove_member(
    space_id: int,
    member_user_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    space = await db.get(Space, space_id)
    if space is None:
        raise HTTPException(status_code=404, detail="空间不存在")

    if space.owner_id == member_user_id:
        raise HTTPException(status_code=400, detail="不能移除空间创建者")

    if member_user_id != user.id:
        await _check_space_admin(db, space_id, user.id)

    member = await db.scalar(
        select(SpaceMember).where(
            SpaceMember.space_id == space_id, SpaceMember.user_id == member_user_id
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    await db.delete(member)
    await db.commit()
    return {"ok": True}


@router.patch("/{space_id}/members/{member_user_id}")
async def update_member_role(
    space_id: int,
    member_user_id: int,
    payload: MemberRoleUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _check_space_admin(db, space_id, user.id)
    member = await db.scalar(
        select(SpaceMember).where(
            SpaceMember.space_id == space_id, SpaceMember.user_id == member_user_id
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    member.role = payload.role
    await db.commit()
    return {"ok": True, "role": payload.role}
