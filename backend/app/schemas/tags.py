"""用户自定义标签的请求/响应模型。"""
from datetime import datetime

from pydantic import BaseModel, Field


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    color: str = Field(default="brand", max_length=20)


class TagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    color: str | None = Field(default=None, max_length=20)
    sort: int | None = None


class TagOut(BaseModel):
    id: int
    name: str
    color: str
    sort: int
    paper_count: int = 0
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class PaperTagUpdate(BaseModel):
    """给文献设置标签（完全替换）。"""
    tag_ids: list[int] = Field(default_factory=list)
