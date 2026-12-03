"""Category details ("attributes"): the extra fields an item in a category can have.

A subcategory also gets its parent's fields (Sarees gets Clothing's brand, colour, material).
Seeded by `app.seed` and, frozen, by migration 0017. Staff will edit them in admin later.

Row: (key, kind, label_en, label_te, options, unit, required)
options (select only): (value, label_en, label_te)
"""

Option = tuple[str, str, str]
Attr = tuple[str, str, str, str, list[Option], str | None, bool]

_SIZES: list[Option] = [
    ("xs", "XS", "XS"),
    ("s", "S", "S"),
    ("m", "M", "M"),
    ("l", "L", "L"),
    ("xl", "XL", "XL"),
    ("xxl", "XXL", "XXL"),
    ("free", "Free size", "ఫ్రీ సైజ్"),
]
_FABRICS: list[Option] = [
    ("silk", "Silk", "పట్టు"),
    ("cotton", "Cotton", "కాటన్"),
    ("georgette", "Georgette", "జార్జెట్"),
    ("chiffon", "Chiffon", "షిఫాన్"),
    ("linen", "Linen", "లినెన్"),
    ("polyester", "Polyester", "పాలిస్టర్"),
    ("other", "Other", "ఇతర"),
]
_BRAND: Attr = ("brand", "text", "Brand", "బ్రాండ్", [], None, False)
_COLOR: Attr = ("color", "text", "Colour", "రంగు", [], None, False)
_DIMENSIONS: Attr = ("dimensions", "text", "Size / dimensions", "కొలతలు", [], None, False)
_QUANTITY: Attr = ("quantity", "number", "Quantity", "సంఖ్య", [], None, False)
_SIZE: Attr = ("size", "select", "Size", "సైజ్", _SIZES, None, False)

CATEGORY_ATTRIBUTES: dict[str, list[Attr]] = {
    # --- Marketplace (classifieds) ---
    "clothing": [
        _BRAND,
        _COLOR,
        ("material", "select", "Material", "బట్ట", _FABRICS, None, False),
    ],
    "sarees": [
        (
            "work",
            "text",
            "Work / design (zari, embroidery…)",
            "పని / డిజైన్ (జరీ, ఎంబ్రాయిడరీ…)",
            [],
            None,
            False,
        ),
        ("blouse_included", "boolean", "Blouse included", "బ్లౌజ్ ఉంది", [], None, False),
    ],
    "ethnic-wear": [_SIZE],
    "womens-clothing": [_SIZE],
    "mens-clothing": [_SIZE],
    "kids-clothing": [_SIZE, ("age_range", "text", "Age", "వయస్సు", [], None, False)],
    "books-education": [
        ("author", "text", "Author", "రచయిత", [], None, False),
        ("isbn", "text", "ISBN", "ISBN", [], None, False),
        ("edition", "text", "Edition", "ఎడిషన్", [], None, False),
        (
            "level",
            "select",
            "Level",
            "స్థాయి",
            [
                ("children", "Children", "పిల్లలు"),
                ("elementary", "Elementary school", "ఎలిమెంటరీ స్కూల్"),
                ("middle", "Middle school", "మిడిల్ స్కూల్"),
                ("high", "High school", "హై స్కూల్"),
                ("college", "College", "కాలేజీ"),
                ("test_prep", "Test prep (SAT, ACT…)", "పరీక్ష తయారీ (SAT, ACT…)"),
                ("general", "General reading", "సాధారణ పఠనం"),
            ],
            None,
            False,
        ),
    ],
    "electronics": [
        _BRAND,
        ("model", "text", "Model", "మోడల్", [], None, False),
        ("accessories", "text", "Accessories included", "తోడుగా వచ్చే యాక్సెసరీలు", [], None, False),
    ],
    "furniture": [
        ("material", "text", "Material", "మెటీరియల్", [], None, False),
        _DIMENSIONS,
        ("assembly", "boolean", "Needs assembly", "అసెంబ్లీ అవసరం", [], None, False),
    ],
    "kids-baby": [_BRAND, ("age_range", "text", "Age", "వయస్సు", [], None, False)],
    "vehicles": [
        ("make", "text", "Make", "తయారీదారు", [], None, True),
        ("model", "text", "Model", "మోడల్", [], None, True),
        ("year", "number", "Year", "సంవత్సరం", [], None, True),
        ("mileage", "number", "Mileage", "మైలేజ్", [], "mi", False),
    ],
    "home-kitchen": [_BRAND, ("capacity", "text", "Capacity", "సామర్థ్యం", [], None, False)],
    "sports-outdoors": [_BRAND, ("size", "text", "Size", "సైజ్", [], None, False)],
    "jewelry": [
        (
            "material",
            "select",
            "Material",
            "లోహం",
            [
                ("gold", "Gold", "బంగారం"),
                ("silver", "Silver", "వెండి"),
                ("imitation", "Imitation / one-gram", "ఇమిటేషన్ / వన్-గ్రామ్"),
                ("kundan", "Kundan", "కుందన్"),
                ("beads", "Beads", "పూసలు"),
                ("other", "Other", "ఇతర"),
            ],
            None,
            False,
        ),
        ("weight", "number", "Weight", "బరువు", [], "g", False),
    ],
    "festival-decor": [
        _DIMENSIONS,
        _QUANTITY,
        ("material", "text", "Material", "మెటీరియల్", [], None, False),
    ],
    "pooja-items": [
        ("material", "text", "Material (brass, silver…)", "లోహం (ఇత్తడి, వెండి…)", [], None, False)
    ],
    # --- Shop categories (storefront products) ---
    "shop-clothing": [
        _SIZE,
        _COLOR,
        ("material", "select", "Material", "బట్ట", _FABRICS, None, False),
    ],
    "shop-jewelry": [
        ("material", "text", "Material", "లోహం", [], None, False),
        ("weight", "number", "Weight", "బరువు", [], "g", False),
    ],
    "shop-books": [
        ("author", "text", "Author", "రచయిత", [], None, False),
        ("isbn", "text", "ISBN", "ISBN", [], None, False),
    ],
    "shop-decor": [_DIMENSIONS, ("material", "text", "Material", "మెటీరియల్", [], None, False)],
    "shop-event-decor": [
        _DIMENSIONS,
        _QUANTITY,
        ("setup", "boolean", "Setup included", "సెటప్ చేర్చబడింది", [], None, False),
    ],
}
