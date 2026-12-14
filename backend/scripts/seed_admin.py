"""创建 / 重置初始管理员账号。

运行（backend 目录、venv 已激活）：
    python scripts/seed_admin.py --username admin --password '你的密码'
    # 不传密码则自动生成随机密码并打印
    # 已存在时加 --force 重置密码并确保 role=admin
"""
import argparse
import asyncio
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.models.user import User  # noqa: E402


async def upsert_admin(username: str, password: str, force: bool) -> None:
    async with get_sessionmaker()() as db:
        user = await db.scalar(select(User).where(User.username == username))
        if user is not None:
            if not force:
                print(f"用户 {username} 已存在（role={user.role}）。如需重置密码请加 --force")
                return
            user.role = "admin"
            user.status = 1
            user.password_hash = hash_password(password)
            await db.commit()
            print(f"已重置管理员：{username} / {password}")
            return

        db.add(
            User(
                username=username,
                password_hash=hash_password(password),
                nickname=username,
                role="admin",
            )
        )
        await db.commit()
        print(f"已创建管理员：{username} / {password}")


def main() -> None:
    parser = argparse.ArgumentParser(description="创建/重置管理员账号")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default=None)
    parser.add_argument("--force", action="store_true", help="已存在时重置密码并确保为管理员")
    args = parser.parse_args()

    password = args.password or secrets.token_urlsafe(12)

    async def run() -> None:
        try:
            await upsert_admin(args.username, password, args.force)
        finally:
            await get_engine().dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
