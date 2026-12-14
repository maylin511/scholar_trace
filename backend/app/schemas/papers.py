from datetime import datetime

from pydantic import BaseModel


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str
    paper_count: int = 0

    model_config = {"from_attributes": True}


class PaperCardOut(BaseModel):
    id: int
    title: str
    authors: list[dict] = []
    venue: str | None = None
    year: int | None = None
    lang: str
    category: str | None = None
    category_id: int | None = None
    tags: list[dict] = []
    summary: str | None = None
    cover_url: str | None = None
    favorite_count: int = 0
    view_count: int = 0
    chunk_status: str = "ready"
    read_status: str = "unread"


class PaperDetailOut(PaperCardOut):
    arxiv_id: str | None = None
    doi: str | None = None
    abstract: str | None = None
    keywords: list | None = None
    ai_summary: dict | None = None
    chunk_status: str
    status: str
    created_at: datetime | None = None
    is_favorited: bool = False


class PageOut(BaseModel):
    items: list[PaperCardOut]
    total: int
    page: int
    size: int


class TagOut(BaseModel):
    tag: str
    count: int
