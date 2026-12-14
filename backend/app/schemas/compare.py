from pydantic import BaseModel, Field


class CompareRequest(BaseModel):
    paper_ids: list[int] = Field(min_length=2, max_length=2)
