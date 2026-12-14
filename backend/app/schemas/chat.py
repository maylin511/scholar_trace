from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: int | None = None
    message: str = Field(min_length=1, max_length=4000)
    scope: str = Field(default="private", pattern="^(private|space)$")
    space_id: int | None = Field(default=None, description="空间 ID（scope=space 时必填）")
    paper_id: int | None = Field(
        default=None, description="选中的论文上下文（从详情页「问问这篇论文」带入）"
    )


class ChatFeedback(BaseModel):
    value: Literal[1, -1]


class SessionRename(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class HydrateRequest(BaseModel):
    """历史会话回放时按引用 id 补全出处卡片 / 文献卡片。"""

    chunk_ids: list[int] = Field(default_factory=list)
    paper_ids: list[int] = Field(default_factory=list)
