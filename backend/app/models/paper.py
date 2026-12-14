from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Paper(Base):
    """文献（对应 scripts/init_mysql.sql 中的 papers）。"""

    __tablename__ = "papers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    authors: Mapped[list] = mapped_column(JSON, nullable=False)
    venue: Mapped[str | None] = mapped_column(String(200))
    year: Mapped[int | None] = mapped_column(SmallInteger)
    arxiv_id: Mapped[str | None] = mapped_column(String(50))
    doi: Mapped[str | None] = mapped_column(String(100))
    lang: Mapped[str] = mapped_column(
        Enum("zh", "en", "mixed"), nullable=False, default="en", server_default="en"
    )
    abstract: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list | None] = mapped_column(JSON)
    category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL")
    )
    pdf_key: Mapped[str] = mapped_column(String(255), nullable=False)
    cover_key: Mapped[str | None] = mapped_column(String(255))
    ai_summary: Mapped[dict | None] = mapped_column(JSON)
    owner_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id")
    )
    space_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("spaces.id", ondelete="SET NULL")
    )
    visibility: Mapped[str] = mapped_column(
        Enum("public", "private", "shared"), nullable=False, default="private", server_default="private"
    )
    status: Mapped[str] = mapped_column(
        Enum("online", "offline"), nullable=False, default="online", server_default="online"
    )
    chunk_status: Mapped[str] = mapped_column(
        Enum("pending", "parsing", "indexing", "ready", "failed"),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    favorite_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    read_status: Mapped[str] = mapped_column(
        Enum("unread", "reading", "read"),
        nullable=False,
        default="unread",
        server_default="unread",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
