"""ORM 模型统一注册。

注意：各模型的所有外键目标表必须在这里都被 import 到，
否则 SQLAlchemy 解析外键时会报 NoReferencedTableError。
"""
from app.models.category import Category
from app.models.chat import ChatMessage, ChatSession
from app.models.paper import Paper
from app.models.password_reset import PasswordReset
from app.models.space import Space, SpaceMember
from app.models.user import User
from app.models.user_tag import PaperTag, UserTag

__all__ = [
    "Category",
    "ChatMessage",
    "ChatSession",
    "Paper",
    "PaperTag",
    "PasswordReset",
    "Space",
    "SpaceMember",
    "User",
    "UserTag",
]
