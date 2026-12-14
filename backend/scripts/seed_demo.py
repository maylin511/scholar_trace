"""创建 / 重置演示账号（登录页「使用演示账号体验」使用）。

运行（backend 目录、venv 已激活）：
    python scripts/seed_demo.py
    python scripts/seed_demo.py --force   # 已存在时重置密码与资料

默认：demo / demo123456，昵称「演示读者」。同时补一条私密演示笔记，
让演示账号登录后「我的笔记」不是空的。
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from sqlalchemy import select, text  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.integrations.mysql import get_engine, get_sessionmaker  # noqa: E402
from app.models.user import User  # noqa: E402

DEMO_NOTE_TITLE = "RAG 综述阅读笔记（演示）"
DEMO_NOTE_CONTENT = (
    "这是一条演示用的私密笔记，只有演示账号自己可见，不需要管理员审核。\n\n"
    "记录要点：\n"
    "1. 检索增强生成通过外部知识检索缓解幻觉与知识时效性问题；\n"
    "2. 关键环节：检索 → 重排 → 生成，评测关注忠实度与引用准确率；\n"
    "3. 写综述时可以用「溯源」反查原文页码，再用对比页整理 Related Work。\n\n"
    "在「我的笔记」里可以把它一键发布到笔记广场（发布后才需要审核）。"
)


async def upsert_demo(
    username: str, password: str, nickname: str, bio: str, force: bool
) -> None:
    async with get_sessionmaker()() as db:
        user = await db.scalar(select(User).where(User.username == username))
        if user is not None:
            if not force:
                print(f"演示账号 {username} 已存在。如需重置密码/资料请加 --force")
                return
            user.password_hash = hash_password(password)
            user.nickname = nickname
            user.bio = bio
            user.status = 1
            await db.commit()
            print(f"已重置演示账号：{username} / {password}")
        else:
            user = User(
                username=username,
                password_hash=hash_password(password),
                nickname=nickname,
                bio=bio,
                role="user",
            )
            db.add(user)
            await db.commit()
            print(f"已创建演示账号：{username} / {password}")

        await db.refresh(user)

        # 补一条私密演示笔记（按标题去重）
        try:
            exists = await db.scalar(
                text(
                    "SELECT id FROM notes WHERE user_id=:uid AND title=:t LIMIT 1"
                ),
                {"uid": user.id, "t": DEMO_NOTE_TITLE},
            )
            if exists is None:
                await db.execute(
                    text(
                        "INSERT INTO notes (user_id, title, content, paper_ids, tags, "
                        "visibility, status) VALUES (:uid, :t, :c, :pids, :tags, "
                        "'private', 'approved')"
                    ),
                    {
                        "uid": user.id,
                        "t": DEMO_NOTE_TITLE,
                        "c": DEMO_NOTE_CONTENT,
                        "pids": json.dumps([]),
                        "tags": json.dumps(["演示", "RAG"], ensure_ascii=False),
                    },
                )
                await db.commit()
                print("已添加演示私密笔记")
        except Exception as exc:  # noqa: BLE001
            print(f"跳过演示笔记（notes 表可能尚未初始化）：{exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="创建/重置演示账号")
    parser.add_argument("--username", default="demo")
    parser.add_argument("--password", default="demo123456")
    parser.add_argument("--nickname", default="演示读者")
    parser.add_argument("--bio", default="爱读综述的研一学生，正在用 AI 帮忙找文献出处。")
    parser.add_argument("--force", action="store_true", help="已存在时重置密码与资料")
    args = parser.parse_args()

    async def run() -> None:
        try:
            await upsert_demo(args.username, args.password, args.nickname, args.bio, args.force)
        finally:
            await get_engine().dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
