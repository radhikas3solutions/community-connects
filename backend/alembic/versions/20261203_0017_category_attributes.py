"""Category details: definitions per category, and values on listings and products

`category_attributes` holds each category's fields (size, brand, ISBN...); subcategories also get
their parent's. Values are JSON on `listings.attributes` and `products.attributes`. The starting
fields below are a frozen copy of app/catalog_attributes.py at this revision.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = ["text", "number", "select", "boolean"]
# fmt: off
ATTRIBUTES = {'clothing': [('brand', 'text', 'Brand', 'బ్రాండ్', [], None, False),
              ('color', 'text', 'Colour', 'రంగు', [], None, False),
              ('material',
               'select',
               'Material',
               'బట్ట',
               [('silk', 'Silk', 'పట్టు'),
                ('cotton', 'Cotton', 'కాటన్'),
                ('georgette', 'Georgette', 'జార్జెట్'),
                ('chiffon', 'Chiffon', 'షిఫాన్'),
                ('linen', 'Linen', 'లినెన్'),
                ('polyester', 'Polyester', 'పాలిస్టర్'),
                ('other', 'Other', 'ఇతర')],
               None,
               False)],
 'sarees': [('work',
             'text',
             'Work / design (zari, embroidery…)',
             'పని / డిజైన్ (జరీ, ఎంబ్రాయిడరీ…)',
             [],
             None,
             False),
            ('blouse_included', 'boolean', 'Blouse included', 'బ్లౌజ్ ఉంది', [], None, False)],
 'ethnic-wear': [('size',
                  'select',
                  'Size',
                  'సైజ్',
                  [('xs', 'XS', 'XS'),
                   ('s', 'S', 'S'),
                   ('m', 'M', 'M'),
                   ('l', 'L', 'L'),
                   ('xl', 'XL', 'XL'),
                   ('xxl', 'XXL', 'XXL'),
                   ('free', 'Free size', 'ఫ్రీ సైజ్')],
                  None,
                  False)],
 'womens-clothing': [('size',
                      'select',
                      'Size',
                      'సైజ్',
                      [('xs', 'XS', 'XS'),
                       ('s', 'S', 'S'),
                       ('m', 'M', 'M'),
                       ('l', 'L', 'L'),
                       ('xl', 'XL', 'XL'),
                       ('xxl', 'XXL', 'XXL'),
                       ('free', 'Free size', 'ఫ్రీ సైజ్')],
                      None,
                      False)],
 'mens-clothing': [('size',
                    'select',
                    'Size',
                    'సైజ్',
                    [('xs', 'XS', 'XS'),
                     ('s', 'S', 'S'),
                     ('m', 'M', 'M'),
                     ('l', 'L', 'L'),
                     ('xl', 'XL', 'XL'),
                     ('xxl', 'XXL', 'XXL'),
                     ('free', 'Free size', 'ఫ్రీ సైజ్')],
                    None,
                    False)],
 'kids-clothing': [('size',
                    'select',
                    'Size',
                    'సైజ్',
                    [('xs', 'XS', 'XS'),
                     ('s', 'S', 'S'),
                     ('m', 'M', 'M'),
                     ('l', 'L', 'L'),
                     ('xl', 'XL', 'XL'),
                     ('xxl', 'XXL', 'XXL'),
                     ('free', 'Free size', 'ఫ్రీ సైజ్')],
                    None,
                    False),
                   ('age_range', 'text', 'Age', 'వయస్సు', [], None, False)],
 'books-education': [('author', 'text', 'Author', 'రచయిత', [], None, False),
                     ('isbn', 'text', 'ISBN', 'ISBN', [], None, False),
                     ('edition', 'text', 'Edition', 'ఎడిషన్', [], None, False),
                     ('level',
                      'select',
                      'Level',
                      'స్థాయి',
                      [('children', 'Children', 'పిల్లలు'),
                       ('elementary', 'Elementary school', 'ఎలిమెంటరీ స్కూల్'),
                       ('middle', 'Middle school', 'మిడిల్ స్కూల్'),
                       ('high', 'High school', 'హై స్కూల్'),
                       ('college', 'College', 'కాలేజీ'),
                       ('test_prep', 'Test prep (SAT, ACT…)', 'పరీక్ష తయారీ (SAT, ACT…)'),
                       ('general', 'General reading', 'సాధారణ పఠనం')],
                      None,
                      False)],
 'electronics': [('brand', 'text', 'Brand', 'బ్రాండ్', [], None, False),
                 ('model', 'text', 'Model', 'మోడల్', [], None, False),
                 ('accessories',
                  'text',
                  'Accessories included',
                  'తోడుగా వచ్చే యాక్సెసరీలు',
                  [],
                  None,
                  False)],
 'furniture': [('material', 'text', 'Material', 'మెటీరియల్', [], None, False),
               ('dimensions', 'text', 'Size / dimensions', 'కొలతలు', [], None, False),
               ('assembly', 'boolean', 'Needs assembly', 'అసెంబ్లీ అవసరం', [], None, False)],
 'kids-baby': [('brand', 'text', 'Brand', 'బ్రాండ్', [], None, False),
               ('age_range', 'text', 'Age', 'వయస్సు', [], None, False)],
 'vehicles': [('make', 'text', 'Make', 'తయారీదారు', [], None, True),
              ('model', 'text', 'Model', 'మోడల్', [], None, True),
              ('year', 'number', 'Year', 'సంవత్సరం', [], None, True),
              ('mileage', 'number', 'Mileage', 'మైలేజ్', [], 'mi', False)],
 'home-kitchen': [('brand', 'text', 'Brand', 'బ్రాండ్', [], None, False),
                  ('capacity', 'text', 'Capacity', 'సామర్థ్యం', [], None, False)],
 'sports-outdoors': [('brand', 'text', 'Brand', 'బ్రాండ్', [], None, False),
                     ('size', 'text', 'Size', 'సైజ్', [], None, False)],
 'jewelry': [('material',
              'select',
              'Material',
              'లోహం',
              [('gold', 'Gold', 'బంగారం'),
               ('silver', 'Silver', 'వెండి'),
               ('imitation', 'Imitation / one-gram', 'ఇమిటేషన్ / వన్-గ్రామ్'),
               ('kundan', 'Kundan', 'కుందన్'),
               ('beads', 'Beads', 'పూసలు'),
               ('other', 'Other', 'ఇతర')],
              None,
              False),
             ('weight', 'number', 'Weight', 'బరువు', [], 'g', False)],
 'festival-decor': [('dimensions', 'text', 'Size / dimensions', 'కొలతలు', [], None, False),
                    ('quantity', 'number', 'Quantity', 'సంఖ్య', [], None, False),
                    ('material', 'text', 'Material', 'మెటీరియల్', [], None, False)],
 'pooja-items': [('material',
                  'text',
                  'Material (brass, silver…)',
                  'లోహం (ఇత్తడి, వెండి…)',
                  [],
                  None,
                  False)],
 'shop-clothing': [('size',
                    'select',
                    'Size',
                    'సైజ్',
                    [('xs', 'XS', 'XS'),
                     ('s', 'S', 'S'),
                     ('m', 'M', 'M'),
                     ('l', 'L', 'L'),
                     ('xl', 'XL', 'XL'),
                     ('xxl', 'XXL', 'XXL'),
                     ('free', 'Free size', 'ఫ్రీ సైజ్')],
                    None,
                    False),
                   ('color', 'text', 'Colour', 'రంగు', [], None, False),
                   ('material',
                    'select',
                    'Material',
                    'బట్ట',
                    [('silk', 'Silk', 'పట్టు'),
                     ('cotton', 'Cotton', 'కాటన్'),
                     ('georgette', 'Georgette', 'జార్జెట్'),
                     ('chiffon', 'Chiffon', 'షిఫాన్'),
                     ('linen', 'Linen', 'లినెన్'),
                     ('polyester', 'Polyester', 'పాలిస్టర్'),
                     ('other', 'Other', 'ఇతర')],
                    None,
                    False)],
 'shop-jewelry': [('material', 'text', 'Material', 'లోహం', [], None, False),
                  ('weight', 'number', 'Weight', 'బరువు', [], 'g', False)],
 'shop-books': [('author', 'text', 'Author', 'రచయిత', [], None, False),
                ('isbn', 'text', 'ISBN', 'ISBN', [], None, False)],
 'shop-decor': [('dimensions', 'text', 'Size / dimensions', 'కొలతలు', [], None, False),
                ('material', 'text', 'Material', 'మెటీరియల్', [], None, False)],
 'shop-event-decor': [('dimensions', 'text', 'Size / dimensions', 'కొలతలు', [], None, False),
                      ('quantity', 'number', 'Quantity', 'సంఖ్య', [], None, False),
                      ('setup',
                       'boolean',
                       'Setup included',
                       'సెటప్ చేర్చబడింది',
                       [],
                       None,
                       False)]}
# fmt: on


def upgrade() -> None:
    op.create_table(
        "category_attributes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("category_id", sa.Integer, nullable=False),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("label_en", sa.String(80), nullable=False),
        sa.Column("label_te", sa.String(160), nullable=False),
        sa.Column("options", postgresql.JSONB, server_default="[]", nullable=False),
        sa.Column("unit", sa.String(16)),
        sa.Column("required", sa.Boolean, server_default="false", nullable=False),
        sa.Column("sort_order", sa.Integer, server_default="0", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            ondelete="CASCADE",
            name="fk_category_attributes_category_id_categories",
        ),
        sa.UniqueConstraint("category_id", "key", name="uq_category_attributes_key"),
        sa.CheckConstraint(
            "kind IN ('text', 'number', 'select', 'boolean')",
            name=op.f("ck_category_attributes_attribute_kind"),
        ),
    )
    op.create_index("ix_category_attributes_category_id", "category_attributes", ["category_id"])
    op.execute("ALTER TABLE category_attributes ENABLE ROW LEVEL SECURITY")
    for table in ("listings", "products"):
        op.add_column(
            table,
            sa.Column("attributes", postgresql.JSONB, server_default="{}", nullable=False),
        )

    conn = op.get_bind()
    ids = {slug: id_ for slug, id_ in conn.execute(sa.text("SELECT slug, id FROM categories"))}
    table = sa.table(
        "category_attributes",
        sa.column("category_id", sa.Integer),
        sa.column("key", sa.String),
        sa.column("kind", sa.String),
        sa.column("label_en", sa.String),
        sa.column("label_te", sa.String),
        sa.column("options", postgresql.JSONB),
        sa.column("unit", sa.String),
        sa.column("required", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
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
        for slug, attrs in ATTRIBUTES.items()
        if slug in ids
        for i, (key, kind, en, te, options, unit, required) in enumerate(attrs)
    ]
    if rows:
        op.bulk_insert(table, rows)


def downgrade() -> None:
    for table in ("products", "listings"):
        op.drop_column(table, "attributes")
    op.drop_table("category_attributes")
