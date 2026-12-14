from datetime import datetime

from pydantic import BaseModel, Field


class SpaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class SpaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class SpaceOut(BaseModel):
    id: int
    name: str
    description: str | None
    owner_id: int
    member_count: int = 0
    paper_count: int = 0
    note_count: int = 0
    my_role: str = "member"
    created_at: datetime

    model_config = {"from_attributes": True}


class SpaceDetailOut(SpaceOut):
    members: list["MemberOut"] = []


class MemberOut(BaseModel):
    user_id: int
    username: str
    nickname: str | None
    role: str
    joined_at: datetime

    model_config = {"from_attributes": True}


class MemberAdd(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    role: str = Field(default="member", pattern="^(admin|member)$")


class MemberRoleUpdate(BaseModel):
    role: str = Field(pattern="^(admin|member)$")


SpaceDetailOut.model_rebuild()
