from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import AttributeKind, CategoryKind, str_enum


class Category(TimestampMixin, Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[CategoryKind] = mapped_column(str_enum(CategoryKind, "category_kind"), index=True)
    name_en: Mapped[str] = mapped_column(String(80))
    name_te: Mapped[str] = mapped_column(String(120))
    icon: Mapped[str | None] = mapped_column(String(16))  # emoji for now; swap for icon keys later
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    # Highlights Indian / Telugu community-specific categories in the UI
    is_community_specific: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    # Not loaded unless asked for (selectinload): listings embed categories without them.
    attributes: Mapped[list["CategoryAttribute"]] = relationship(
        order_by="CategoryAttribute.sort_order", lazy="raise_on_sql", viewonly=True
    )


class CategoryAttribute(TimestampMixin, Base):
    """A detail an item in this category can have (size, brand, ISBN…). Subcategories also get
    their parent's attributes. Values live in `listings.attributes` / `products.attributes`."""

    __tablename__ = "category_attributes"
    __table_args__ = (UniqueConstraint("category_id", "key", name="uq_category_attributes_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(40))
    kind: Mapped[AttributeKind] = mapped_column(str_enum(AttributeKind, "attribute_kind"))
    label_en: Mapped[str] = mapped_column(String(80))
    label_te: Mapped[str] = mapped_column(String(160))
    # select only: [{"value": "silk", "label_en": "Silk", "label_te": "పట్టు"}, …]
    options: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list, server_default="[]")
    unit: Mapped[str | None] = mapped_column(String(16))
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
