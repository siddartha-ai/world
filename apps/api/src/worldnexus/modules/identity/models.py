"""Identity module tables. Private to the module."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from worldnexus.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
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


class ApiKey(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A key for the public API (ADR-0034): a higher rate limit and usage reported per key.

    Only a SHA-256 hash of the key is stored; the key itself is shown once, when it
    is created. ``prefix`` is the short public part (``wnx_<prefix>_...``) used to find
    the row and to name the key in logs and usage reports. No owner column: keys are
    issued by operators and labelled with ``name``, so no personal data is kept.
    """

    __tablename__ = "identity_api_key"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(non_blank("name"), name="name_not_blank"),
        CheckConstraint("prefix ~ '^[a-z0-9]{8,16}$'", name="prefix_format"),
        CheckConstraint("key_hash ~ '^[0-9a-f]{64}$'", name="key_hash_format"),
        CheckConstraint(
            "rate_limit_per_minute IS NULL OR rate_limit_per_minute >= 0",
            name="rate_limit_not_negative",
        ),
    )
