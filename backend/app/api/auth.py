"""账号接口：注册 / 登录 / 登出 / 当前用户 / 资料与密码 / 头像 / 找回密码。"""
import asyncio
import io
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import COOKIE_NAME, get_current_user, get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.integrations.minio_client import get_minio, presigned_get_url
from app.models.chat import ChatSession
from app.models.paper import Paper
from app.models.password_reset import PasswordReset
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
    ResetPasswordRequest,
    UserOut,
)
from app.services.email_service import send_email

settings = get_settings()
AVATAR_MAX_SIZE = 2 * 1024 * 1024

router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(tags=["auth"])


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.jwt_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=UserOut)
async def register(
    payload: RegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    exists = await db.scalar(select(User.id).where(User.username == payload.username))
    if exists:
        raise HTTPException(status_code=409, detail="用户名已存在")

    if payload.email:
        email_exists = await db.scalar(select(User.id).where(User.email == payload.email))
        if email_exists:
            raise HTTPException(status_code=409, detail="该邮箱已被注册")

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        nickname=payload.nickname or payload.username,
        email=payload.email,
        role="user",
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="用户名已存在") from None
    await db.refresh(user)

    _set_cookie(response, create_access_token(user.id, {"role": user.role}))
    return user


@router.post("/login", response_model=UserOut)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    user = await db.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if user.status != 1:
        raise HTTPException(status_code=403, detail="账号已被禁用")

    _set_cookie(response, create_access_token(user.id, {"role": user.role}))
    return user


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@me_router.get("/me", response_model=UserOut)
async def read_me(user: User = Depends(get_current_user)):
    data = UserOut.model_validate(user).model_dump()
    if user.avatar_key:
        try:
            data["avatar_url"] = await asyncio.to_thread(
                presigned_get_url, settings.minio_bucket_avatars, user.avatar_key
            )
        except Exception:  # noqa: BLE001
            pass
    return data


@me_router.get("/me/stats")
async def my_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """当前用户的个人统计：文献数、笔记数、问答次数、收藏数。"""
    paper_count = int(
        (
            await db.execute(
                select(func.count(Paper.id)).where(Paper.owner_id == user.id)
            )
        ).scalar()
        or 0
    )
    note_count = int(
        (
            await db.execute(
                text("SELECT COUNT(*) FROM notes WHERE user_id=:uid"), {"uid": user.id}
            )
        ).scalar()
        or 0
    )
    chat_count = int(
        (
            await db.execute(
                select(func.count(ChatSession.id)).where(ChatSession.user_id == user.id)
            )
        ).scalar()
        or 0
    )
    favorite_count = int(
        (
            await db.execute(
                text("SELECT COUNT(*) FROM favorites WHERE user_id=:uid"),
                {"uid": user.id},
            )
        ).scalar()
        or 0
    )
    return {
        "paper_count": paper_count,
        "note_count": note_count,
        "chat_count": chat_count,
        "favorite_count": favorite_count,
    }


@me_router.patch("/me/profile", response_model=UserOut)
async def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    changed = False
    if payload.nickname is not None:
        user.nickname = payload.nickname
        changed = True
    if payload.bio is not None:
        user.bio = payload.bio.strip() or None
        changed = True
    if changed:
        await db.commit()
        await db.refresh(user)
    return await read_me(user)


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(payload.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="旧密码不正确")
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return {"ok": True}


# ---- 找回密码 ----

@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """发起密码重置：按用户名或邮箱查找用户，生成令牌，发邮件（或开发模式返回链接）。"""
    identifier = payload.username_or_email.strip()
    # 按用户名或邮箱查找
    user = await db.scalar(
        select(User).where(
            (User.username == identifier) | (User.email == identifier)
        )
    )

    # 无论是否找到都返回相同响应，防止枚举用户
    if user is None:
        return {"ok": True, "message": "如果该账号存在，重置链接已发送"}

    # 生成令牌
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.reset_token_expire_minutes)
    reset = PasswordReset(
        user_id=user.id,
        token=token,
        expires_at=expires_at,
        used=False,
    )
    db.add(reset)
    await db.commit()

    reset_link = f"{settings.frontend_base_url}/reset-password?token={token}"

    # 尝试发邮件
    if user.email:
        sent = await asyncio.to_thread(
            send_email,
            user.email,
            "ScholarTrace 密码重置",
            f"您正在重置 ScholarTrace 账号 {user.username} 的密码。\n\n"
            f"请点击以下链接重置密码（{settings.reset_token_expire_minutes} 分钟内有效）：\n"
            f"{reset_link}\n\n"
            f"如果这不是您本人的操作，请忽略此邮件。",
        )
        if sent:
            return {"ok": True, "message": "重置链接已发送到您的邮箱"}
        # SMTP 未配置 → 开发模式返回链接
        return {
            "ok": True,
            "message": "邮件服务未配置，请使用下方链接重置密码",
            "dev_reset_link": reset_link,
        }

    # 没有绑定邮箱 → 开发模式返回链接
    return {
        "ok": True,
        "message": "该账号未绑定邮箱，请使用下方链接重置密码",
        "dev_reset_link": reset_link,
    }


@router.get("/reset-password/verify")
async def verify_reset_token(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    """验证重置令牌是否有效。"""
    reset = await db.scalar(select(PasswordReset).where(PasswordReset.token == token))
    if reset is None or reset.used:
        raise HTTPException(status_code=400, detail="重置链接无效或已使用")
    if datetime.now(timezone.utc) > reset.expires_at.replace(tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="重置链接已过期，请重新申请")
    user = await db.scalar(select(User).where(User.id == reset.user_id))
    if user is None:
        raise HTTPException(status_code=400, detail="账号不存在")
    return {"ok": True, "username": user.username}


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """使用令牌重置密码。"""
    reset = await db.scalar(select(PasswordReset).where(PasswordReset.token == payload.token))
    if reset is None or reset.used:
        raise HTTPException(status_code=400, detail="重置链接无效或已使用")
    if datetime.now(timezone.utc) > reset.expires_at.replace(tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="重置链接已过期，请重新申请")

    user = await db.scalar(select(User).where(User.id == reset.user_id))
    if user is None:
        raise HTTPException(status_code=400, detail="账号不存在")

    user.password_hash = hash_password(payload.new_password)
    reset.used = True
    await db.commit()
    return {"ok": True, "message": "密码已重置，请使用新密码登录"}


@me_router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filename = (file.filename or "").lower()
    ext = ""
    if filename.endswith(".png"):
        ext = ".png"
    elif filename.endswith(".jpg") or filename.endswith(".jpeg"):
        ext = ".jpg"
    elif filename.endswith(".webp"):
        ext = ".webp"
    if not ext:
        raise HTTPException(status_code=400, detail="仅支持 PNG / JPG / WEBP 图片")

    data = await file.read()
    if len(data) > AVATAR_MAX_SIZE:
        raise HTTPException(status_code=413, detail="头像不能超过 2MB")
    is_png = data.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpeg = data.startswith(b"\xff\xd8\xff")
    is_webp = data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if not (is_png or is_jpeg or is_webp):
        raise HTTPException(status_code=400, detail="文件不是有效的图片")

    content_type = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}[ext]
    minio = get_minio()
    key = f"users/{user.id}/{uuid.uuid4().hex}{ext}"
    old_key = user.avatar_key
    await asyncio.to_thread(
        minio.put_object,
        settings.minio_bucket_avatars,
        key,
        io.BytesIO(data),
        len(data),
        content_type=content_type,
    )
    user.avatar_key = key
    await db.commit()
    if old_key:
        try:
            await asyncio.to_thread(minio.remove_object, settings.minio_bucket_avatars, old_key)
        except Exception:  # noqa: BLE001
            pass

    url = await asyncio.to_thread(
        presigned_get_url, settings.minio_bucket_avatars, key, 24 * 60
    )
    return {"avatar_url": url}
