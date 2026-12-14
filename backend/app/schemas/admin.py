from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    slug: str = Field(min_length=1, max_length=50, pattern=r"^[a-z0-9\-]+$")
    sort: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    slug: str | None = Field(default=None, min_length=1, max_length=50, pattern=r"^[a-z0-9\-]+$")
    sort: int | None = None


class PaperAdminUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    venue: str | None = Field(default=None, max_length=200)
    year: int | None = None
    lang: str | None = Field(default=None, pattern="^(zh|en|mixed)$")
    category_id: int | None = None
    status: str | None = Field(default=None, pattern="^(online|offline)$")
    keywords: list[str] | None = None
    abstract: str | None = None


class UserStatusUpdate(BaseModel):
    status: int = Field(ge=0, le=1)


class PasswordReset(BaseModel):
    password: str = Field(min_length=6, max_length=64)


class SettingsUpdate(BaseModel):
    items: dict[str, object] = Field(default_factory=dict)


class BadcaseRequest(BaseModel):
    badcase: bool = True
