from pydantic import BaseModel, Field


class TitleUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=500)


class PaperMetaUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    authors: list[str] | None = None
    venue: str | None = Field(default=None, max_length=200)
    year: int | None = Field(default=None, ge=1900, le=2100)
    abstract: str | None = None
    keywords: list[str] | None = None
    lang: str | None = Field(default=None, pattern="^(zh|en|mixed)$")
    doi: str | None = Field(default=None, max_length=200)
    category_id: int | None = None
