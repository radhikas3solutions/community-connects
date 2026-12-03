from typing import Any

from app.models.enums import AttributeKind, CategoryKind
from app.schemas.common import ORMModel


class CategoryOut(ORMModel):
    id: int
    slug: str
    kind: CategoryKind
    name_en: str
    name_te: str
    icon: str | None
    parent_id: int | None
    is_community_specific: bool


class CategoryAttributeOut(ORMModel):
    key: str
    kind: AttributeKind
    label_en: str
    label_te: str
    options: list[dict[str, Any]]
    unit: str | None
    required: bool


class CategoryDetailOut(CategoryOut):
    """A category with its own detail fields (the API adds the parent's on the client side)."""

    attributes: list[CategoryAttributeOut]
