import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.cart import Cart
    from app.models.user import User


class OrderConfirmation(Base):
    """One-time, expiring, user- and cart-version-bound order confirmation record.

    SECURITY: Store only `confirmation_hash` (SHA-256 hex digest), never raw
    confirmation secrets.

    Two-step high-value approval:
    - `confirmed_at` records the first explicit approval.
    - When `requires_additional_confirmation` is True (total > ₹2,000),
      `additional_confirmed_at` must also be recorded in a separate request.
    - `used_at` is reserved strictly for atomic consumption during order
      placement (Stage 4.5).
    """

    __tablename__ = "order_confirmations"
    __table_args__ = (
        CheckConstraint(
            "cart_version >= 1",
            name="ck_order_confirmations_cart_version_positive",
        ),
        CheckConstraint(
            "preview_total >= 0",
            name="ck_order_confirmations_preview_total_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cart_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cart_version: Mapped[int] = mapped_column(Integer, nullable=False)
    preview_total: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    requires_additional_confirmation: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    confirmation_hash: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    additional_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="confirmations")
    cart: Mapped["Cart"] = relationship("Cart", back_populates="confirmations")
