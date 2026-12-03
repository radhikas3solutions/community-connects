"""Product variants: cleaning options, readable labels, saving a whole list, and generating
every combination of a few option values (sizes × colours).

Variation keys are the product category's text/choice detail fields (size, colour, material…),
plus a free-form "option" for anything else ("Pack of 6", "With stand").
"""

import itertools
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CategoryAttribute, Product, ProductVariant
from app.models.enums import AttributeKind
from app.services import attributes

MAX_VARIANTS = 100
MAX_AXES = 3
FREE_FORM = "option"
_AXIS_KINDS = (AttributeKind.TEXT, AttributeKind.SELECT)


def axes(db: Session, product: Product) -> list[CategoryAttribute]:
    """The detail fields a product can vary by."""
    return [a for a in attributes.definitions(db, product.category_id) if a.kind in _AXIS_KINDS]


def _free_form() -> CategoryAttribute:
    return CategoryAttribute(
        key=FREE_FORM, kind=AttributeKind.TEXT, label_en="Option", label_te="ఆప్షన్", options=[]
    )


def clean_options(defs: list[CategoryAttribute], raw: dict[str, Any]) -> dict[str, Any]:
    allowed = [*defs, _free_form()]
    cleaned = attributes.clean(allowed, raw)
    if not cleaned:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Each option needs at least one value, such as a size or a colour",
        )
    unknown = set(raw) - {a.key for a in allowed}
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"This item can't vary by: {', '.join(sorted(unknown))}",
        )
    return cleaned


def label(defs: list[CategoryAttribute], options: dict[str, Any]) -> str:
    """ "M / Red": values in the category's field order, choice values by their English label."""
    parts = []
    for a in [*defs, _free_form()]:
        if a.key not in options:
            continue
        value = options[a.key]
        if a.kind == AttributeKind.SELECT:
            value = next((o["label_en"] for o in a.options or [] if o["value"] == value), value)
        parts.append(str(value))
    return " / ".join(parts)[:120]


def _clean_sku(value: str | None) -> str | None:
    text = (value or "").strip()
    return text[:64] or None


def replace(db: Session, product: Product, items: list[dict[str, Any]]) -> None:
    """Make the product's variants exactly `items` (ids keep existing rows; the rest are new;
    variants not listed are deleted). The caller commits."""
    if len(items) > MAX_VARIANTS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"At most {MAX_VARIANTS} options per item"
        )
    defs = axes(db, product)
    existing = {v.id: v for v in product.variants}
    seen_labels: set[str] = set()
    seen_skus: set[str] = set()
    keep: list[ProductVariant] = []
    for position, item in enumerate(items):
        options = clean_options(defs, item.get("options") or {})
        name = label(defs, options)
        if name.lower() in seen_labels:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f'"{name}" is listed twice')
        seen_labels.add(name.lower())
        sku = _clean_sku(item.get("sku"))
        if sku is not None:
            if sku in seen_skus:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, f"SKU {sku} is used twice"
                )
            seen_skus.add(sku)
        variant_id = item.get("id")
        variant = existing.get(variant_id) if variant_id else None
        if variant_id and variant is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Option not found")
        if variant is None:
            variant = ProductVariant(
                id=uuid.uuid4(), product_id=product.id, vendor_id=product.vendor_id
            )
        variant.options = options
        variant.label = name
        variant.sku = sku
        variant.barcode = _clean_sku(item.get("barcode"))
        for field in ("price_cents", "compare_at_cents", "cost_cents", "stock_qty"):
            setattr(variant, field, item.get(field))
        variant.is_active = bool(item.get("is_active", True))
        variant.position = position
        keep.append(variant)

    if seen_skus:
        clash = db.scalar(
            select(ProductVariant.sku).where(
                ProductVariant.vendor_id == product.vendor_id,
                ProductVariant.product_id != product.id,
                ProductVariant.sku.in_(seen_skus),
            )
        )
        if clash:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"SKU {clash} is already used by another item"
            )
    product.variants = keep  # delete-orphan removes the ones not kept


def generate(
    db: Session,
    product: Product,
    values: dict[str, list[str]],
    defaults: dict[str, Any],
) -> None:
    """Add every combination of the given values that doesn't exist yet (the caller commits)."""
    if not values or len(values) > MAX_AXES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Choose 1 to {MAX_AXES} things to vary by"
        )
    keys = list(values)
    lists = [list(dict.fromkeys(v for v in values[k] if str(v).strip())) for k in keys]
    if any(not lst for lst in lists):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least one value each")
    combos = list(itertools.product(*lists))
    current = [
        {
            "id": v.id,
            "options": v.options,
            "sku": v.sku,
            "barcode": v.barcode,
            "price_cents": v.price_cents,
            "compare_at_cents": v.compare_at_cents,
            "cost_cents": v.cost_cents,
            "stock_qty": v.stock_qty,
            "is_active": v.is_active,
        }
        for v in product.variants
    ]
    defs = axes(db, product)
    have = {label(defs, c["options"]).lower() for c in current}
    added = []
    for combo in combos:
        options = clean_options(defs, dict(zip(keys, combo, strict=True)))
        if label(defs, options).lower() in have:
            continue
        have.add(label(defs, options).lower())
        added.append({"options": options, **defaults})
    replace(db, product, current + added)


def suggest(db: Session, product: Product, raw: dict[str, list[str]]) -> dict[str, list[str]]:
    """Clean AI-suggested option values ({"size": ["S", "M"]}) for the owner to review: keys the
    item can vary by, valid values only, at most MAX_AXES keys with two or more values each."""
    defs = axes(db, product)
    out: dict[str, list[str]] = {}
    for key, values in raw.items():
        kept: list[str] = []
        for value in values[:20]:
            try:
                cleaned = clean_options(defs, {key: value})
            except HTTPException:
                continue
            text = str(cleaned[key])
            if text not in kept:
                kept.append(text)
        if len(kept) >= 2 and key not in out:
            out[key] = kept
        if len(out) == MAX_AXES:
            break
    return out
