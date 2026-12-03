"""Idempotent reference-data seed: `python -m app.seed`.

Telugu names are first-pass translations; have a native speaker review them
before launch (tracked in docs/ROADMAP.md).
"""

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.catalog_attributes import CATEGORY_ATTRIBUTES
from app.db.session import get_sessionmaker
from app.models import Category, CategoryAttribute
from app.models.enums import CategoryKind

M, B, C, S = (
    CategoryKind.MARKETPLACE,
    CategoryKind.BUSINESS,
    CategoryKind.COMMUNITY,
    CategoryKind.SHOP,
)

# (slug, kind, name_en, name_te, icon, community_specific)
SHOP_CATEGORIES: list[tuple[str, CategoryKind, str, str, str, bool]] = [
    ("shop-clothing", S, "Clothing & Sarees", "దుస్తులు & చీరలు", "🥻", True),
    ("shop-jewelry", S, "Jewelry", "ఆభరణాలు", "💍", True),
    ("shop-decor", S, "Home & Festival Decor", "ఇల్లు & పండుగ అలంకరణ", "🪔", True),
    ("shop-event-decor", S, "Event Decor & Mandaps", "వేడుక అలంకరణ & మండపాలు", "🎊", True),
    ("shop-books", S, "Books", "పుస్తకాలు", "📚", False),
    ("shop-restaurants", S, "Restaurants", "రెస్టారెంట్లు", "🍽️", False),
    ("shop-caterers", S, "Caterers", "క్యాటరర్లు", "🥘", True),
    ("shop-sweets", S, "Sweets, Snacks & Pickles", "స్వీట్లు, స్నాక్స్ & పచ్చళ్ళు", "🍬", True),
    ("shop-pooja", S, "Pooja Items", "పూజా సామగ్రి", "🕉️", True),
    ("shop-gifts", S, "Gifts & Return Gifts", "బహుమతులు & రిటర్న్ గిఫ్ట్‌లు", "🎁", True),
    ("shop-beauty", S, "Beauty & Mehndi", "బ్యూటీ & మెహందీ", "💅", True),
    ("shop-other", S, "Other Shops", "ఇతర దుకాణాలు", "🛍️", False),
]

CATEGORIES: list[tuple[str, CategoryKind, str, str, str, bool]] = [
    # --- Marketplace: general ---
    ("electronics", M, "Electronics", "ఎలక్ట్రానిక్స్", "📱", False),
    ("furniture", M, "Furniture", "ఫర్నిచర్", "🛋️", False),
    ("home-kitchen", M, "Home & Kitchen", "ఇల్లు & వంటగది", "🍳", False),
    ("kids-baby", M, "Kids & Baby", "పిల్లలు & శిశువులు", "🧸", False),
    ("vehicles", M, "Vehicles", "వాహనాలు", "🚗", False),
    ("books-education", M, "Books & Education", "పుస్తకాలు & విద్య", "📚", False),
    ("sports-outdoors", M, "Sports & Outdoors", "క్రీడలు & అవుట్‌డోర్", "⚽", False),
    ("clothing", M, "Clothing & Sarees", "దుస్తులు & చీరలు", "👕", False),
    # Subcategories of clothing (see SUBCATEGORIES)
    ("sarees", M, "Sarees", "చీరలు", "🥻", True),
    ("ethnic-wear", M, "Ethnic Wear", "సంప్రదాయ దుస్తులు", "👘", True),
    ("womens-clothing", M, "Women", "మహిళల దుస్తులు", "👚", False),
    ("mens-clothing", M, "Men", "పురుషుల దుస్తులు", "👔", False),
    ("kids-clothing", M, "Kids", "పిల్లల దుస్తులు", "🧒", False),
    # --- Marketplace: Indian / Telugu community ---
    ("pooja-items", M, "Pooja & Religious Items", "పూజా సామగ్రి", "🪔", True),
    ("jewelry", M, "Jewelry & Accessories", "ఆభరణాలు", "💍", True),
    ("festival-decor", M, "Festival & Event Decor", "పండుగ & వేడుక అలంకరణ", "🎉", True),
    ("homemade-food", M, "Homemade Food & Pickles", "ఇంటి వంటలు & పచ్చళ్ళు", "🍛", True),
    # --- Business & professional directory ---
    ("restaurants", B, "Restaurants", "రెస్టారెంట్లు", "🍽️", False),
    ("indian-grocery", B, "Indian Grocery Stores", "భారతీయ కిరాణా దుకాణాలు", "🛒", True),
    ("doctors", B, "Doctors & Clinics", "వైద్యులు & క్లినిక్‌లు", "🩺", False),
    ("dentists", B, "Dentists", "దంత వైద్యులు", "🦷", False),
    ("real-estate", B, "Real Estate", "రియల్ ఎస్టేట్", "🏠", False),
    ("tax-accounting", B, "Tax & Accounting", "పన్ను & అకౌంటింగ్", "🧾", False),
    ("immigration-legal", B, "Immigration & Legal", "ఇమ్మిగ్రేషన్ & న్యాయ సేవలు", "⚖️", True),
    ("tutoring", B, "Tutoring & Classes", "ట్యూషన్ & తరగతులు", "✏️", False),
    ("music-dance", B, "Music & Dance Schools", "సంగీతం & నృత్య పాఠశాలలు", "🎶", True),
    ("catering-tiffin", B, "Catering & Tiffin", "క్యాటరింగ్ & టిఫిన్", "🥘", True),
    ("event-decor", B, "Event Decor & Mandaps", "వేడుక అలంకరణ & మండపాలు", "🎊", True),
    ("beauty-mehndi", B, "Beauty & Mehndi", "బ్యూటీ & మెహందీ", "💅", True),
    ("priests-pooja", B, "Priests & Pooja Services", "పురోహితులు & పూజా సేవలు", "🕉️", True),
    ("temples", B, "Temples", "దేవాలయాలు", "🛕", True),
    ("home-services", B, "Home Services", "ఇంటి సేవలు", "🔧", False),
    ("plumbers-electricians", B, "Plumbers & Electricians", "ప్లంబర్లు & ఎలక్ట్రీషియన్లు", "🪠", False),
    ("tailors", B, "Tailors & Alterations", "దర్జీలు & ఆల్టరేషన్లు", "🧵", True),
    ("helpers", B, "Nannies, Cooks & Helpers", "ఆయాలు, వంటవాళ్ళు & సహాయకులు", "🤝", True),
    # --- Community (content types arrive in Phase 4) ---
    ("deals", C, "Deals", "ఆఫర్లు", "🏷️", False),
    ("jobs", C, "Jobs", "ఉద్యోగాలు", "💼", False),
    ("movies", C, "Telugu & Indian Movies", "తెలుగు & భారతీయ సినిమాలు", "🎬", True),
    ("events", C, "Events", "కార్యక్రమాలు", "📅", False),
    # --- Shop: vendor storefronts (also inserted by migration 0006) ---
    *SHOP_CATEGORIES,
]


# child slug -> parent slug. Browsing a parent includes its subcategories.
SUBCATEGORIES: dict[str, str] = {
    "sarees": "clothing",
    "ethnic-wear": "clothing",
    "womens-clothing": "clothing",
    "mens-clothing": "clothing",
    "kids-clothing": "clothing",
}


def seed_categories() -> int:
    rows = [
        {
            "slug": slug,
            "kind": kind.value,
            "name_en": en,
            "name_te": te,
            "icon": icon,
            "is_community_specific": special,
            "sort_order": i,
        }
        for i, (slug, kind, en, te, icon, special) in enumerate(CATEGORIES)
    ]
    stmt = insert(Category).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Category.slug],
        set_={
            k: stmt.excluded[k]
            for k in ("kind", "name_en", "name_te", "icon", "is_community_specific", "sort_order")
        },
    )
    with get_sessionmaker()() as db:
        db.execute(stmt)
        ids = {slug: id_ for slug, id_ in db.execute(select(Category.slug, Category.id))}
        for child, parent in SUBCATEGORIES.items():
            db.execute(update(Category).where(Category.slug == child).values(parent_id=ids[parent]))
        seed_attributes(db, ids)
        db.commit()
    return len(rows)


def seed_attributes(db: Session, ids: dict[str, int]) -> int:
    """Upsert each category's detail fields (staff edits to labels are overwritten)."""
    rows = [
        {
            "category_id": ids[slug],
            "key": key,
            "kind": kind,
            "label_en": en,
            "label_te": te,
            "options": [{"value": v, "label_en": oe, "label_te": ot} for v, oe, ot in options],
            "unit": unit,
            "required": required,
            "sort_order": i,
        }
        for slug, attrs in CATEGORY_ATTRIBUTES.items()
        if slug in ids
        for i, (key, kind, en, te, options, unit, required) in enumerate(attrs)
    ]
    if not rows:
        return 0
    stmt = insert(CategoryAttribute).values(rows)
    db.execute(
        stmt.on_conflict_do_update(
            constraint="uq_category_attributes_key",
            set_={
                k: stmt.excluded[k]
                for k in (
                    "kind",
                    "label_en",
                    "label_te",
                    "options",
                    "unit",
                    "required",
                    "sort_order",
                )
            },
        )
    )
    return len(rows)


if __name__ == "__main__":
    print(f"Seeded {seed_categories()} categories")
