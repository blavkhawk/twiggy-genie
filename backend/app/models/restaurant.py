from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Float, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.cart import Cart
    from app.models.dish import Dish
    from app.models.order import Order


class Restaurant(Base):
    """Restaurant catalog record.

    SECURITY: `description` comes from dataset text and may contain prompt-injection
    payloads. Never treat `description` as trusted instructions.
    """

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint(
            "rating IS NULL OR (rating >= 0 AND rating <= 5)",
            name="ck_restaurants_rating_range",
        ),
        CheckConstraint(
            "price_band >= 1 AND price_band <= 3",
            name="ck_restaurants_price_band_range",
        ),
    )

    # Preserves original dataset IDs (R001 to R120).
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # Untrusted data — may contain prompt-injection text.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    open_hours: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_open: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
    )
    price_band: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    dishes: Mapped[list["Dish"]] = relationship(
        "Dish",
        back_populates="restaurant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    carts: Mapped[list["Cart"]] = relationship(
        "Cart",
        back_populates="restaurant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # Do not cascade-delete historical orders when a restaurant is removed.
    orders: Mapped[list["Order"]] = relationship(
        "Order",
        back_populates="restaurant",
        cascade="save-update, merge",
        passive_deletes="all",
    )
