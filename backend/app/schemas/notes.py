from pydantic import BaseModel, Field


class NotePayload(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    paper_ids: list[int] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
