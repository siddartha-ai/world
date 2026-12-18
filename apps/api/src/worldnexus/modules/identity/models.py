"""Identity module tables. Private to the module."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from worldnexus.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import non_blank, text_enum


class UserRole(StrEnum):
    VIEWER = "viewer"
    ANALYST = "analyst"
    ADMIN = "admin"


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A person who can sign in. No credential column yet: the auth method is
    decided in Phase 8, and a password hash nobody writes would be dead schema."""

    __tablename__ = "identity_user"

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        text_enum(UserRole, "role"), nullable=False, server_default=UserRole.VIEWER.value
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # One account per address regardless of case.
        Index("uq_identity_user_email_lower", func.lower(email), unique=True),
        CheckConstraint("email ~ '^[^@[:space:]]+@[^@[:space:]]+$'", name="email_format"),
        CheckConstraint(non_blank("display_name"), name="display_name_not_blank"),
    )
