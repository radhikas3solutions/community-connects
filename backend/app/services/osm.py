"""Read restaurants, fast food places and cafés from OpenStreetMap (Overpass API).

OpenStreetMap data is open (ODbL): we may reuse it with attribution ("© OpenStreetMap
contributors", linked from every imported entry). Google Maps and Yelp forbid copying
their listings, so they are not used.

One request = one area. Places without a name or a callable phone number, and places
inside the Dulles airport terminals (not reachable for the public without a ticket), are
skipped. A missing town is filled in from the nearest known town centre.
"""

import logging
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2

from app.schemas.business import is_callable_phone

log = logging.getLogger(__name__)

OVERPASS_API = "https://overpass-api.de/api/interpreter"
OSM_URL = "https://www.openstreetmap.org"
AMENITIES = ("restaurant", "fast_food", "cafe")
QUERY_TIMEOUT_S = 120
RETRY_STATUSES = (429, 502, 503, 504)
RETRY_DELAY_S = 15


@dataclass(frozen=True)
class Area:
    key: str
    label: str
    selector: str  # Overpass filter appended to the amenity query
    # Town centres for places with no addr:city. Empty = the Northern Virginia towns below,
    # which also limit addr:city to known Virginia names.
    towns: tuple[tuple[str, float, float], ...] = ()


AREAS: dict[str, Area] = {
    a.key: a
    for a in (
        Area("loudoun", "Loudoun County", "(area.a)"),
        # Fairfax County, limited to the western part next to Loudoun.
        Area(
            "west_fairfax",
            "Herndon, Chantilly & Centreville",
            "(area.a)(38.80,-77.50,39.00,-77.33)",
        ),
        # New Jersey's Indian community hubs, as map boxes (south, west, north, east).
        Area(
            "nj_middlesex",
            "Edison, Iselin, Piscataway & New Brunswick, NJ",
            "(40.40,-74.62,40.62,-74.25)",
            (
                ("Edison", 40.519, -74.412),
                ("Iselin", 40.575, -74.322),
                ("Woodbridge", 40.558, -74.285),
                ("Metuchen", 40.543, -74.363),
                ("Piscataway", 40.554, -74.464),
                ("New Brunswick", 40.486, -74.452),
                ("East Brunswick", 40.428, -74.416),
                ("South Plainfield", 40.579, -74.412),
                ("Sayreville", 40.459, -74.361),
            ),
        ),
        Area(
            "nj_princeton",
            "Plainsboro, Princeton & West Windsor, NJ",
            "(40.25,-74.72,40.43,-74.48)",
            (
                ("Plainsboro", 40.334, -74.584),
                ("Princeton", 40.357, -74.667),
                ("West Windsor", 40.299, -74.626),
                ("Cranbury", 40.316, -74.514),
                ("Kendall Park", 40.421, -74.561),
            ),
        ),
        Area(
            "nj_somerset",
            "Bridgewater, Somerset & Hillsborough, NJ",
            "(40.46,-74.68,40.62,-74.45)",
            (
                ("Bridgewater", 40.594, -74.605),
                ("Somerville", 40.574, -74.610),
                ("Bound Brook", 40.568, -74.539),
                ("Somerset", 40.498, -74.489),
                ("Hillsborough", 40.478, -74.626),
            ),
        ),
        Area(
            "nj_hudson",
            "Jersey City, Hoboken & Secaucus, NJ",
            "(40.66,-74.12,40.80,-74.02)",
            (
                ("Jersey City", 40.718, -74.043),
                ("Hoboken", 40.744, -74.032),
                ("Bayonne", 40.669, -74.114),
                ("Union City", 40.780, -74.024),
                ("Secaucus", 40.790, -74.057),
            ),
        ),
        Area(
            "nj_morris",
            "Parsippany & Morris Plains, NJ",
            "(40.78,-74.52,40.92,-74.36)",
            (
                ("Parsippany", 40.858, -74.426),
                ("Morris Plains", 40.822, -74.481),
                ("Morristown", 40.797, -74.482),
                ("Whippany", 40.824, -74.417),
                ("Boonton", 40.903, -74.407),
            ),
        ),
    )
}
AREA_NAMES = {"loudoun": "Loudoun County", "west_fairfax": "Fairfax County"}

# Dulles airport terminals and concourses.
AIRPORT_BOX = (38.935, -77.470, 38.962, -77.435)

# Town centres, used when a place has no addr:city.
TOWNS: list[tuple[str, float, float]] = [
    ("Aldie", 38.975, -77.641),
    ("Stone Ridge", 38.929, -77.556),
    ("South Riding", 38.921, -77.507),
    ("Brambleton", 38.982, -77.539),
    ("Ashburn", 39.044, -77.488),
    ("Lansdowne", 39.087, -77.483),
    ("Sterling", 39.006, -77.429),
    ("Dulles", 38.996, -77.455),
    ("Potomac Falls", 39.050, -77.401),
    ("Leesburg", 39.116, -77.564),
    ("Purcellville", 39.137, -77.715),
    ("Hamilton", 39.134, -77.664),
    ("Round Hill", 39.133, -77.770),
    ("Lovettsville", 39.272, -77.637),
    ("Middleburg", 38.969, -77.735),
    ("Herndon", 38.970, -77.386),
    ("Reston", 38.958, -77.357),
    ("Chantilly", 38.894, -77.431),
    ("Centreville", 38.840, -77.429),
    ("Fair Oaks", 38.876, -77.366),
]

# Real addr:city values we accept; anything else (typos, "Space") gets the nearest town.
OTHER_PLACES = {"Fairfax", "Clifton", "Oak Hill", "Great Falls", "Vienna", "Oakton", "Gainesville",
                "Haymarket", "Manassas", "Hillsboro", "Bluemont", "Waterford", "Lucketts",
                "Paeonian Springs", "Philomont", "Arcola", "Lincoln", "Unison"}  # fmt: skip
KNOWN_CITIES = {t[0].lower(): t[0] for t in TOWNS} | {p.lower(): p for p in OTHER_PLACES}

TYPE_LABELS = {"restaurant": "Restaurant", "fast_food": "Fast food", "cafe": "Café"}
DAYS = {"Mo": "Mon", "Tu": "Tue", "We": "Wed", "Th": "Thu", "Fr": "Fri", "Sa": "Sat", "Su": "Sun",
        "PH": "holidays"}  # fmt: skip


class OsmError(RuntimeError):
    pass


class OsmClient(Protocol):
    def fetch(self, area: Area) -> list[dict[str, Any]]: ...


def overpass_query(area: Area) -> str:
    amenity = "|".join(AMENITIES)
    # Virginia areas are a county (optionally cut by a box); the others are just a map box.
    county = (
        f'area["name"="{AREA_NAMES[area.key]}"]["admin_level"="6"]->.a;'
        if area.key in AREA_NAMES
        else ""
    )
    return (
        f"[out:json][timeout:{QUERY_TIMEOUT_S}];"
        f"{county}"
        f'nwr["amenity"~"^({amenity})$"]["name"]{area.selector};'
        "out center tags;"
    )


class HttpOsmClient:
    def __init__(self, client: httpx2.Client | None = None) -> None:
        self._client = client or httpx2.Client(
            timeout=QUERY_TIMEOUT_S + 30,
            headers={"User-Agent": "CommunityConnect-directory-import/1.0"},
        )

    def fetch(self, area: Area) -> list[dict[str, Any]]:
        # The public server is shared and sometimes busy: retry a temporary error once.
        for attempt in range(2):
            try:
                r = self._client.post(OVERPASS_API, data={"data": overpass_query(area)})
            except httpx2.HTTPError as exc:
                raise OsmError(
                    "OpenStreetMap could not be reached. Please try again later."
                ) from exc
            if r.status_code in RETRY_STATUSES and attempt == 0:
                time.sleep(RETRY_DELAY_S)
                continue
            break
        if r.status_code in RETRY_STATUSES:
            raise OsmError("OpenStreetMap is busy right now. Please try again in a few minutes.")
        if r.status_code != 200:
            raise OsmError(f"OpenStreetMap returned an error ({r.status_code})")
        try:
            return list(r.json().get("elements", []))
        except ValueError as exc:
            raise OsmError("OpenStreetMap sent a response we couldn't read") from exc


@dataclass
class Place:
    key: str  # "node/123", the OpenStreetMap id
    name: str
    amenity: str
    phone: str | None
    website: str | None
    address: str | None
    city: str | None
    zip_code: str | None
    hours: str | None
    description: str
    data: dict[str, Any] = field(default_factory=dict)


def _phone(raw: str | None) -> str | None:
    if not raw:
        return None
    first = re.split(r"[;,/]", raw)[0].strip()
    digits = re.sub(r"\D", "", first)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
    return first[:32] or None


def _website(raw: str | None) -> str | None:
    if not raw:
        return None
    raw = raw.split(";")[0].strip()
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    return raw[:500]


def _hours(raw: str | None) -> str | None:
    if not raw:
        return None
    text = re.sub(r"\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b", lambda m: DAYS[m.group(1)], raw)
    return text.replace(";", ",")[:200]


def nearest_town(
    lat: float,
    lon: float,
    towns: tuple[tuple[str, float, float], ...] | list[tuple[str, float, float]] = (),
) -> str:
    def dist(t: tuple[str, float, float]) -> float:
        return math.hypot(t[1] - lat, (t[2] - lon) * math.cos(math.radians(lat)))

    return min(towns or TOWNS, key=dist)[0]


def _town(tags: dict[str, str], lat: float, lon: float, area: Area | None) -> str:
    """The place's town: its addr:city when it's a real one, else the nearest town centre."""
    raw = (tags.get("addr:city") or "").strip()
    if area is not None and area.towns:
        # Outside Virginia we don't keep a list of real town names: trust a plausible addr:city.
        if raw and re.fullmatch(r"[A-Za-z .'-]{2,40}", raw):
            return raw if any(c.isupper() for c in raw) else raw.title()
        return nearest_town(lat, lon, area.towns)
    return KNOWN_CITIES.get(raw.lower()) or nearest_town(lat, lon)


def _words(value: str) -> str:
    return value.replace("_", " ").strip()


def describe(tags: dict[str, str]) -> str:
    amenity = tags.get("amenity", "restaurant")
    cuisines = [_words(c).title() for c in tags.get("cuisine", "").split(";") if c.strip()]
    parts = [TYPE_LABELS.get(amenity, "Restaurant")]
    if cuisines:
        parts[0] += f" · {', '.join(cuisines)}"
    extras = []
    if tags.get("diet:vegetarian") == "only":
        extras.append("Vegetarian only")
    elif tags.get("diet:vegetarian") == "yes":
        extras.append("Vegetarian options")
    if tags.get("diet:vegan") in ("yes", "only"):
        extras.append("Vegan options")
    if tags.get("diet:halal") in ("yes", "only"):
        extras.append("Halal")
    for tag, label in (
        ("takeaway", "Takeout"),
        ("delivery", "Delivery"),
        ("drive_through", "Drive-through"),
        ("outdoor_seating", "Outdoor seating"),
    ):
        if tags.get(tag) in ("yes", "only"):
            extras.append(label)
    text = parts[0] + "."
    if extras:
        text += " " + ", ".join(extras) + "."
    if tags.get("brand") and tags["brand"] != tags.get("name"):
        text += f" Part of {tags['brand']}."
    return text + " Listed from OpenStreetMap; please call to check hours before visiting."


def _in_box(lat: float, lon: float, box: tuple[float, float, float, float]) -> bool:
    return box[0] <= lat <= box[2] and box[1] <= lon <= box[3]


def places_from_elements(elements: list[dict[str, Any]], area: Area | None = None) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    for el in elements:
        tags: dict[str, str] = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        if not name or lat is None or lon is None or tags.get("amenity") not in AMENITIES:
            continue
        if _in_box(lat, lon, AIRPORT_BOX):
            continue
        phone = _phone(tags.get("phone") or tags.get("contact:phone"))
        if not is_callable_phone(phone):
            continue  # only places people can call are listed
        key = f"{el.get('type')}/{el.get('id')}"
        if key in seen:
            continue
        seen.add(key)

        street = " ".join(
            p for p in (tags.get("addr:housenumber"), tags.get("addr:street")) if p
        ).strip()
        if street and tags.get("addr:unit"):
            street += f" #{tags['addr:unit']}"
        zip5 = (tags.get("addr:postcode") or "")[:5]
        places.append(
            Place(
                key=key,
                name=name[:120],
                amenity=tags["amenity"],
                phone=phone,
                website=_website(tags.get("website") or tags.get("contact:website")),
                address=street[:200] or None,
                city=_town(tags, lat, lon, area),
                zip_code=zip5 if re.fullmatch(r"\d{5}", zip5) else None,
                hours=_hours(tags.get("opening_hours")),
                description=describe(tags),
                data={
                    "osm": key,
                    "lat": lat,
                    "lon": lon,
                    "amenity": tags["amenity"],
                    "cuisine": tags.get("cuisine"),
                    "brand": tags.get("brand"),
                },
            )
        )
    return places


def osm_url(external_id: str) -> str:
    return f"{OSM_URL}/{external_id}"
