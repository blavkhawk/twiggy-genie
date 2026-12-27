from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.cart import CartItem
    from app.models.order import OrderItem
    from app.models.restaurant import Restaurant


class Dish(Base):
    """Canonical dish record identified by dataset `id` (D0001 to D3000).

    SAFETY: An empty `allergens` array does NOT mean the dish is medically
    verified allergen-free. Evaluate `jain_friendly` and `allergens` independently.
    """

    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint(
            "spice_level >= 0 AND spice_level <= 5",
            name="ck_dishes_spice_level_range",
        ),
        CheckConstraint(
            "price >= 0",
            name="ck_dishes_price_non_negative",
        ),
        CheckConstraint(
            "prep_minutes >= 0",
            name="ck_dishes_prep_minutes_non_negative",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 0 AND rating <= 5)",
            name="ck_dishes_rating_range",
        ),
    )

    # Preserves original dataset IDs (D0001 to D3000).
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    veg_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    jain_friendly: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        index=True,
    )
    # Dataset includes spice level 0 despite README documenting 1-5.
    spice_level: Mapped[int] = mapped_column(Integer, nullable=False)
    # Empty list must NOT be treated as medically verified allergen-free.
    allergens: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, index=True)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)

    restaurant: Mapped["Restaurant"] = relationship(
        "Restaurant", back_populates="dishes"
    )
    cart_items: Mapped[list["CartItem"]] = relationship(
        "CartItem",
        back_populates="dish",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # Historical order items retain snapshots and nullify dish_id if dish is deleted.
    order_items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem",
        back_populates="dish",
        cascade="save-update, merge",
        passive_deletes="all",
    )
