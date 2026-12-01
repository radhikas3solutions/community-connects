"""Check a shop's street address and find it on the map (OpenStreetMap Nominatim).

Nominatim is free and works worldwide. Its usage policy asks for an identifying User-Agent and
at most one request a second, which shop sign-ups and address edits stay well under.
https://operations.osmfoundation.org/policies/nominatim/

Only street- or house-level matches count (place_rank >= 26): a bare city or postcode match
would put the shop's pin in the middle of town.

`geocode_area` is the coarse lookup for "near me": the centre of a postcode or town is enough
there (members' ZIPs, directory entries without a map point).
"""

import logging
import re
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx2
from geoalchemy2.elements import WKBElement, WKTElement

from app.core.config import Settings

log = logging.getLogger(__name__)

TIMEOUT_S = 6
MIN_PLACE_NAME_RANK = 8  # a whole state is the vaguest place Ask Mitra searches around
MIN_PLACE_RANK = 26  # 26 = street, 30 = house / building
MIN_AREA_RANK = 5  # anything from a state / large region down; postcodes are ~21-25
US_ZIP = re.compile(r"^\d{5}(-\d{4})?$")


class AddressNotFound(Exception):
    """No street-level match for the address."""


class GeocoderUnavailable(Exception):
    """The geocoder couldn't be reached or answered with an error."""


@dataclass(frozen=True)
class AddressQuery:
    line1: str
    city: str
    country: str  # ISO 3166-1 alpha-2, e.g. "US", "IN"
    line2: str | None = None
    region: str | None = None
    postcode: str | None = None


@dataclass(frozen=True)
class GeocodeResult:
    lat: float
    lng: float
    formatted: str
    city: str | None = None
    region: str | None = None
    postcode: str | None = None
    country_code: str | None = None  # upper case
    rank: int = 30  # Nominatim place_rank: 8 state, 12 county, 16 city, 26 street, 30 house


class Geocoder(Protocol):
    def geocode(self, address: AddressQuery) -> GeocodeResult: ...

    def geocode_area(
        self, postcode: str | None, city: str | None, country: str | None = None
    ) -> GeocodeResult: ...

    def geocode_place(self, text: str) -> GeocodeResult: ...


def area_country(postcode: str | None, country: str | None) -> str | None:
    """ISO country to search in: as given, else US for a 5-digit ZIP, else None (anywhere)."""
    if country and country.strip():
        return country.strip().upper()
    if postcode and US_ZIP.match(postcode.strip()):
        return "US"
    return None


# Nominatim names the town differently depending on its size.
_CITY_KEYS = ("city", "town", "village", "municipality", "suburb", "hamlet")
_REGION_KEYS = ("state", "province", "region", "state_district", "county")


def _first(details: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = details.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def parse_result(item: dict[str, Any], min_rank: int = MIN_PLACE_RANK) -> GeocodeResult:
    """One Nominatim jsonv2 result -> GeocodeResult (AddressNotFound if it's too vague)."""
    try:
        rank = int(item.get("place_rank") or 0)
        lat, lng = float(item["lat"]), float(item["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AddressNotFound("Unexpected geocoder result") from exc
    if rank < min_rank:
        raise AddressNotFound(f"Match too vague (place_rank {rank})")
    details = item.get("address") or {}
    country = details.get("country_code")
    return GeocodeResult(
        lat=lat,
        lng=lng,
        formatted=str(item.get("display_name") or "")[:300],
        city=_first(details, _CITY_KEYS),
        region=_first(details, _REGION_KEYS),
        postcode=_first(details, ("postcode",)),
        country_code=country.upper() if isinstance(country, str) and country else None,
        rank=rank,
    )


def point_lat_lng(element: object) -> tuple[float, float] | None:
    """(lat, lng) of a PostGIS point as loaded by GeoAlchemy2 (EWKB) or just assigned (WKT)."""
    if isinstance(element, WKTElement):
        m = re.search(r"POINT\s*\(\s*(\S+)\s+(\S+)\s*\)", str(element.data), re.I)
        return (float(m[2]), float(m[1])) if m else None
    if not isinstance(element, WKBElement):
        return None
    raw = element.data
    data = bytes.fromhex(raw) if isinstance(raw, str) else bytes(raw)
    if len(data) < 21:
        return None
    order = "<" if data[0] == 1 else ">"
    (kind,) = struct.unpack_from(f"{order}I", data, 1)
    if kind & 0xFF != 1:  # not a point
        return None
    offset = 9 if kind & 0x20000000 else 5  # EWKB: an SRID follows the type
    lng, lat = struct.unpack_from(f"{order}dd", data, offset)
    return lat, lng


class NominatimGeocoder:
    def __init__(
        self,
        settings: Settings,
        client: httpx2.Client | None = None,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        self._pause = pause
        self._url = settings.geocoder_url.rstrip("/") + "/search"
        self._client = client or httpx2.Client(
            timeout=TIMEOUT_S, headers={"User-Agent": settings.geocoder_user_agent}
        )

    def geocode(self, address: AddressQuery) -> GeocodeResult:
        """Try a structured search first, then free text: OpenStreetMap often names Indian roads
        differently ("Road No 36" vs "Road Number 36") and structured search gives up on those.

        The unit / floor / landmark line is left out: it rarely exists in OpenStreetMap and only
        stops a match. Searches are a second apart, as Nominatim's usage policy asks.
        """
        base = {"format": "jsonv2", "addressdetails": "1", "limit": "1"}
        country = {"countrycodes": address.country.lower()}
        structured = {**base, **country, "street": address.line1, "city": address.city}
        if address.region:
            structured["state"] = address.region
        if address.postcode:
            structured["postalcode"] = address.postcode
        full = ", ".join(
            p for p in (address.line1, address.city, address.region, address.postcode) if p
        )
        short = f"{address.line1}, {address.city}"
        attempts = [structured, {**base, **country, "q": full}]
        if short != full:
            attempts.append({**base, **country, "q": short})

        for i, params in enumerate(attempts):
            if i:
                self._pause(1.0)
            items = self._search(params)
            if items:
                try:
                    return parse_result(items[0])
                except AddressNotFound:
                    continue  # too vague (just the town): try the next way
        raise AddressNotFound("No match")

    def geocode_area(
        self, postcode: str | None, city: str | None, country: str | None = None
    ) -> GeocodeResult:
        """Centre of a postcode (or, failing that, a town): structured postcode search first,
        then the town alone. Searches are a second apart, as Nominatim's usage policy asks."""
        postcode = (postcode or "").strip() or None
        city = (city or "").strip() or None
        if postcode is None and city is None:
            raise AddressNotFound("No postcode or town")
        base = {"format": "jsonv2", "addressdetails": "1", "limit": "1"}
        code = area_country(postcode, country)
        if code:
            base["countrycodes"] = code.lower()
        attempts: list[dict[str, str]] = []
        if postcode:
            attempts.append({**base, "postalcode": postcode, **({"city": city} if city else {})})
        if city:
            attempts.append({**base, "city": city})

        for i, params in enumerate(attempts):
            if i:
                self._pause(1.0)
            items = self._search(params)
            if items:
                try:
                    return parse_result(items[0], min_rank=MIN_AREA_RANK)
                except AddressNotFound:
                    continue
        raise AddressNotFound("No match")

    def geocode_place(self, text: str) -> GeocodeResult:
        """Any named place, in free text: "Edison, NJ", "Jersey City", "08820", "New Jersey".
        A state is the vaguest match accepted (place_rank 8)."""
        text = " ".join((text or "").split())[:120]
        if not text:
            raise AddressNotFound("No place")
        params = {"format": "jsonv2", "addressdetails": "1", "limit": "1", "q": text}
        items = self._search(params)
        if not items:
            raise AddressNotFound("No match")
        return parse_result(items[0], min_rank=MIN_PLACE_NAME_RANK)

    def _search(self, params: dict[str, str]) -> list[dict[str, Any]]:
        try:
            r = self._client.get(self._url, params=params)
        except httpx2.HTTPError as exc:
            log.warning("geocode.unreachable error=%s", exc)
            raise GeocoderUnavailable("The geocoder could not be reached") from exc
        if r.status_code != 200:
            log.warning("geocode.http_error status=%s", r.status_code)
            raise GeocoderUnavailable(f"The geocoder returned an error ({r.status_code})")
        try:
            items = r.json()
        except ValueError as exc:
            raise GeocoderUnavailable("The geocoder sent a response we couldn't read") from exc
        return items if isinstance(items, list) else []


class FakeGeocoder:
    """For tests: every address is at `point`, unless it's listed in `unknown` (line1, or the
    postcode / town for area lookups). `areas` places particular postcodes or towns elsewhere."""

    def __init__(
        self,
        point: tuple[float, float] = (39.0438, -77.4874),
        *,
        unknown: set[str] | None = None,
        unavailable: bool = False,
        areas: dict[str, tuple[float, float]] | None = None,
    ) -> None:
        self.point = point
        self.unknown = unknown or set()
        self.unavailable = unavailable
        self.areas = areas or {}
        self.calls: list[AddressQuery] = []
        self.area_calls: list[tuple[str | None, str | None, str | None]] = []
        self.place_calls: list[str] = []

    def geocode_place(self, text: str) -> GeocodeResult:
        self.place_calls.append(text)
        if self.unavailable:
            raise GeocoderUnavailable("down")
        if not text or text in self.unknown:
            raise AddressNotFound("No match")
        lat, lng = self.areas.get(text, self.point)
        return GeocodeResult(lat=lat, lng=lng, formatted=text, city=text, rank=16)

    def geocode_area(
        self, postcode: str | None, city: str | None, country: str | None = None
    ) -> GeocodeResult:
        self.area_calls.append((postcode, city, country))
        if self.unavailable:
            raise GeocoderUnavailable("down")
        key = postcode or city
        if key is None or key in self.unknown:
            raise AddressNotFound("No match")
        lat, lng = self.areas.get(key, self.point)
        code = area_country(postcode, country)
        return GeocodeResult(
            lat=lat,
            lng=lng,
            formatted=", ".join(p for p in (postcode, city, code) if p),
            city=city,
            postcode=postcode,
            country_code=code,
        )

    def geocode(self, address: AddressQuery) -> GeocodeResult:
        self.calls.append(address)
        if self.unavailable:
            raise GeocoderUnavailable("down")
        if address.line1 in self.unknown:
            raise AddressNotFound("No match")
        lat, lng = self.point
        return GeocodeResult(
            lat=lat,
            lng=lng,
            formatted=f"{address.line1}, {address.city}, {address.country}",
            city=address.city,
            region=address.region,
            postcode=address.postcode or "20147",
            country_code=address.country.upper(),
        )
