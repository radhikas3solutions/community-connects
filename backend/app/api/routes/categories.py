from collections.abc import Sequence

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.session import get_db
from app.models import Category
from app.models.enums import CategoryKind
from app.schemas.category import CategoryDetailOut

router = APIRouter(prefix="/categories", tags=["categories"])


def category_labels(categories: Sequence[Category]) -> dict[int, str]:
    """English names with their parent for subcategories: "Clothing & Sarees › Sarees"."""
    names = {c.id: c.name_en for c in categories}
    return {
        c.id: f"{names[c.parent_id]} › {c.name_en}" if c.parent_id in names else c.name_en
        for c in categories
    }


@router.get("", response_model=list[CategoryDetailOut])
def list_categories(
    response: Response,
    kind: CategoryKind | None = None,
    db: Session = Depends(get_db),
) -> list[Category]:
    stmt = (
        select(Category)
        .where(Category.is_active.is_(True))
        .options(selectinload(Category.attributes))
    )
    if kind:
        stmt = stmt.where(Category.kind == kind)
    stmt = stmt.order_by(Category.kind, Category.sort_order, Category.name_en)
    response.headers["Cache-Control"] = "public, max-age=300"
    return list(db.scalars(stmt))
