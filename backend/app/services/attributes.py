"""Category details: which fields a category has, and cleaning submitted values.

Values are stored as JSON on the listing or product. Only known keys survive; numbers become
numbers, yes/no fields become booleans, and select values must be one of the options. Anything
else is dropped quietly (the AI may suggest a value that doesn't fit; people can fix it later).
"""

import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, CategoryAttribute
from app.models.enums import AttributeKind

MAX_TEXT = 200


def definitions(db: Session, category_id: int | None) -> list[CategoryAttribute]:
    """The category's fields after its parent's (a subcategory inherits the parent's)."""
    if category_id is None:
        return []
    category = db.get(Category, category_id)
    if category is None:
        return []
    ids = [category.parent_id, category.id] if category.parent_id else [category.id]
    rows = db.scalars(select(CategoryAttribute).where(CategoryAttribute.category_id.in_(ids))).all()
    order = {cid: i for i, cid in enumerate(ids)}
    rows = sorted(rows, key=lambda a: (order[a.category_id], a.sort_order, a.id))
    seen: set[str] = set()
    out = []
    for a in reversed(rows):  # a child's field wins over the parent's field with the same key
        if a.key not in seen:
            seen.add(a.key)
            out.append(a)
    return list(reversed(out))


def describe(attr: CategoryAttribute) -> str:
    """One line for the AI: `size (one of: xs, s, m)`, `blouse_included (yes/no)`."""
    if attr.kind == AttributeKind.SELECT:
        return f"{attr.key} (one of: {', '.join(o['value'] for o in attr.options or [])})"
    if attr.kind == AttributeKind.BOOLEAN:
        return f"{attr.key} (yes/no)"
    if attr.kind == AttributeKind.NUMBER:
        return f"{attr.key} (number{', ' + attr.unit if attr.unit else ''})"
    return f"{attr.key} ({attr.label_en.lower()})"


def _clean_value(attr: CategoryAttribute, value: Any) -> Any:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if attr.kind == AttributeKind.BOOLEAN:
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in {"true", "yes", "y", "1"}:
            return True
        if text in {"false", "no", "n", "0"}:
            return False
        return None
    if attr.kind == AttributeKind.NUMBER:
        try:
            number = float(str(value).replace(",", "").strip())
        except ValueError:
            return None
        if not math.isfinite(number) or abs(number) > 1e9:
            return None
        return int(number) if number.is_integer() else round(number, 2)
    if attr.kind == AttributeKind.SELECT:
        allowed = {o["value"] for o in attr.options or []}
        text = str(value).strip().lower()
        if text in allowed:
            return text
        labels = {o["label_en"].lower(): o["value"] for o in attr.options or []}
        return labels.get(text)
    return " ".join(str(value).split())[:MAX_TEXT] or None


def clean(defs: list[CategoryAttribute], raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    by_key = {a.key: a for a in defs}
    out: dict[str, Any] = {}
    for key, value in raw.items():
        attr = by_key.get(key)
        if attr is None:
            continue
        cleaned = _clean_value(attr, value)
        if cleaned is not None:
            out[key] = cleaned
    return out


def clean_for(db: Session, category_id: int | None, raw: dict[str, Any] | None) -> dict[str, Any]:
    return clean(definitions(db, category_id), raw)
