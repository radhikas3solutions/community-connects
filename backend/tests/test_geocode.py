"""Address checks (Nominatim) and vendor address/phone validation. No network, no database."""

import struct

import httpx2
import pytest
from geoalchemy2.elements import WKBElement, WKTElement
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.vendor import ProductCreate, VendorCreate, VendorUpdate
from app.services.geocode import (
    AddressNotFound,
    AddressQuery,
    GeocoderUnavailable,
    NominatimGeocoder,
    parse_result,
    point_lat_lng,
)

HOUSE = {
    "lat": "17.4239",
    "lon": "78.4738",
    "place_rank": 30,
    "display_name": "8-2-293, Road No. 36, Jubilee Hills, Hyderabad, Telangana, 500033, India",
    "address": {
        "road": "Road No. 36",
        "suburb": "Jubilee Hills",
        "city": "Hyderabad",
        "state": "Telangana",
        "postcode": "500033",
        "country_code": "in",
    },
}
QUERY = AddressQuery(line1="8-2-293, Road No. 36", city="Hyderabad", country="IN")


def _geocoder(handler) -> tuple[NominatimGeocoder, list[httpx2.Request]]:  # type: ignore[no-untyped-def]
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    settings = Settings(geocoder_url="https://geo.test/", geocoder_user_agent="AskMitra-test/1")
    client = httpx2.Client(
        transport=httpx2.MockTransport(record),
        headers={"User-Agent": settings.geocoder_user_agent},
    )
    return NominatimGeocoder(settings, client, pause=lambda _s: None), seen


def test_parse_result_normalizes_address() -> None:
    found = parse_result(HOUSE)
    assert (found.lat, found.lng) == (17.4239, 78.4738)
    assert found.city == "Hyderabad" and found.region == "Telangana"
    assert found.postcode == "500033" and found.country_code == "IN"
    assert found.formatted.startswith("8-2-293")


def test_vague_matches_are_rejected() -> None:
    with pytest.raises(AddressNotFound):
        parse_result({**HOUSE, "place_rank": 16})  # the whole city
    town = parse_result({**HOUSE, "address": {"town": "Leesburg", "country_code": "us"}})
    assert town.city == "Leesburg" and town.region is None


def test_structured_search_request() -> None:
    geocoder, seen = _geocoder(lambda r: httpx2.Response(200, json=[HOUSE]))
    found = geocoder.geocode(
        AddressQuery(
            line1="44050 Ashburn Plaza",
            line2="Suite 120",
            city="Ashburn",
            region="VA",
            postcode="20147",
            country="US",
        )
    )
    assert found.country_code == "IN"  # whatever the server says
    [request] = seen
    assert str(request.url).startswith("https://geo.test/search?")
    params = request.url.params
    assert params["format"] == "jsonv2" and params["addressdetails"] == "1"
    assert params["limit"] == "1"
    assert params["street"] == "44050 Ashburn Plaza"  # the suite line only stops matches
    assert params["city"] == "Ashburn" and params["state"] == "VA"
    assert params["postalcode"] == "20147" and params["countrycodes"] == "us"
    assert request.headers["User-Agent"] == "AskMitra-test/1"


def test_falls_back_to_free_text() -> None:
    # Structured search finds nothing (as for "Road No 36, Hyderabad"); free text does.
    geocoder, seen = _geocoder(
        lambda r: httpx2.Response(200, json=[HOUSE] if "q" in r.url.params else [])
    )
    found = geocoder.geocode(QUERY)
    assert found.city == "Hyderabad"
    assert len(seen) == 2 and "street" in seen[0].url.params
    assert seen[1].url.params["q"].startswith(QUERY.line1)
    # A town-only match on the way doesn't count: it keeps trying, then gives up.
    geocoder, seen = _geocoder(lambda r: httpx2.Response(200, json=[{**HOUSE, "place_rank": 16}]))
    with pytest.raises(AddressNotFound):
        geocoder.geocode(QUERY)
    assert len(seen) >= 2


def test_no_match_and_errors() -> None:
    geocoder, _ = _geocoder(lambda r: httpx2.Response(200, json=[]))
    with pytest.raises(AddressNotFound):
        geocoder.geocode(QUERY)
    geocoder, _ = _geocoder(lambda r: httpx2.Response(503))
    with pytest.raises(GeocoderUnavailable):
        geocoder.geocode(QUERY)
    geocoder, _ = _geocoder(lambda r: httpx2.Response(200, text="<html>"))
    with pytest.raises(GeocoderUnavailable):
        geocoder.geocode(QUERY)

    def down(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no route", request=request)

    geocoder, _ = _geocoder(down)
    with pytest.raises(GeocoderUnavailable):
        geocoder.geocode(QUERY)


def test_point_lat_lng() -> None:
    ewkb = b"\x01" + struct.pack("<II", 0x20000001, 4326) + struct.pack("<dd", -77.4874, 39.0438)
    assert point_lat_lng(WKBElement(ewkb, srid=4326, extended=True)) == (39.0438, -77.4874)
    assert point_lat_lng(WKBElement(ewkb.hex(), srid=4326, extended=True)) == (39.0438, -77.4874)
    wkb = b"\x00" + struct.pack(">I", 1) + struct.pack(">dd", 78.47, 17.42)  # big-endian WKB
    assert point_lat_lng(WKBElement(wkb, srid=4326)) == (17.42, 78.47)
    assert point_lat_lng(WKTElement("POINT(78.47 17.42)", srid=4326)) == (17.42, 78.47)
    assert point_lat_lng(None) is None


def _shop(**overrides: object) -> dict:
    return {
        "name": "Lakshmi Silks",
        "category_id": 1,
        "phone": "703-555-0142",
        "address_line1": "44050 Ashburn Plaza",
        "city": "Ashburn",
        "country": "us",
        **overrides,
    }


def test_vendor_address_rules() -> None:
    shop = VendorCreate(**_shop(zip_code="SW1A 1AA", address_line2="  "))
    assert shop.country == "US" and shop.zip_code == "SW1A 1AA" and shop.address_line2 is None
    for missing in ("address_line1", "city", "country"):
        with pytest.raises(ValidationError):
            VendorCreate(**_shop(**{missing: None}))
    with pytest.raises(ValidationError):
        VendorCreate(**_shop(country="USA"))
    with pytest.raises(ValidationError):
        VendorCreate(**_shop(zip_code="#1"))
    assert VendorUpdate(show_exact_address=False).show_exact_address is False


def test_vendor_phone_any_country() -> None:
    assert VendorCreate(**_shop(phone="+91 77023 45678")).phone == "+91 77023 45678"  # as typed
    assert VendorCreate(**_shop(phone="(703) 555-0142")).phone == "(703) 555-0142"
    for bad in ("12345", "+0 12 345 6789", "98765 43210 9"):
        with pytest.raises(ValidationError, match="valid phone number"):
            VendorCreate(**_shop(phone=bad))


def test_product_currency_and_price_cap() -> None:
    item = ProductCreate(title_en="Kanjivaram saree", price_cents=45_000_00)
    assert item.currency == "USD"
    inr = ProductCreate(title_en="Kanjivaram saree", price_cents=3_500_000_00, currency="inr")
    assert inr.currency == "INR"  # 35 lakh rupees: over the old $100k cap
    with pytest.raises(ValidationError):
        ProductCreate(title_en="Kanjivaram saree", currency="RUPEES")


# ---------------------------------------------------------------- area lookups ("near me")

ZIP_CENTRE = {
    "lat": "39.0437",
    "lon": "-77.4875",
    "place_rank": 21,
    "display_name": "20147, Ashburn, Loudoun County, Virginia, United States",
    "address": {"postcode": "20147", "town": "Ashburn", "country_code": "us"},
}


def test_area_lookup_by_us_zip() -> None:
    geocoder, seen = _geocoder(lambda r: httpx2.Response(200, json=[ZIP_CENTRE]))
    found = geocoder.geocode_area("20147", "Ashburn", None)
    assert (found.lat, found.lng) == (39.0437, -77.4875) and found.country_code == "US"
    [request] = seen
    params = request.url.params
    assert params["postalcode"] == "20147" and params["city"] == "Ashburn"
    assert params["countrycodes"] == "us"  # a 5-digit ZIP with no country: assume US
    assert "q" not in params and "street" not in params


def test_area_lookup_falls_back_to_town() -> None:
    geocoder, seen = _geocoder(
        lambda r: httpx2.Response(200, json=[] if "postalcode" in r.url.params else [ZIP_CENTRE])
    )
    found = geocoder.geocode_area("500033", "Hyderabad", "in")
    assert found.lat == 39.0437
    assert len(seen) == 2
    assert seen[0].url.params["postalcode"] == "500033"
    assert seen[0].url.params["countrycodes"] == "in"
    assert seen[1].url.params["city"] == "Hyderabad" and "postalcode" not in seen[1].url.params
    assert seen[1].url.params["countrycodes"] == "in"


def test_area_lookup_without_country_searches_everywhere() -> None:
    geocoder, seen = _geocoder(lambda r: httpx2.Response(200, json=[ZIP_CENTRE]))
    geocoder.geocode_area("SW1A 1AA", None)
    [request] = seen
    assert request.url.params["postalcode"] == "SW1A 1AA"
    assert "countrycodes" not in request.url.params and "city" not in request.url.params


def test_area_lookup_precision_and_misses() -> None:
    # A whole city or county counts here (unlike shop addresses)...
    geocoder, _ = _geocoder(lambda r: httpx2.Response(200, json=[{**ZIP_CENTRE, "place_rank": 12}]))
    assert geocoder.geocode_area(None, "Ashburn", "US").lat == 39.0437
    # ...a whole country doesn't.
    geocoder, seen = _geocoder(
        lambda r: httpx2.Response(200, json=[{**ZIP_CENTRE, "place_rank": 4}])
    )
    with pytest.raises(AddressNotFound):
        geocoder.geocode_area("20147", "Ashburn")
    assert len(seen) == 2
    geocoder, seen = _geocoder(lambda r: httpx2.Response(200, json=[]))
    with pytest.raises(AddressNotFound):
        geocoder.geocode_area("99999", None)
    assert len(seen) == 1  # no town to fall back to
    with pytest.raises(AddressNotFound):
        geocoder.geocode_area(None, "  ")
    assert len(seen) == 1  # nothing to look up: no request
    geocoder, _ = _geocoder(lambda r: httpx2.Response(503))
    with pytest.raises(GeocoderUnavailable):
        geocoder.geocode_area("20147", None)


def test_area_lookups_pause_between_searches() -> None:
    pauses: list[float] = []
    settings = Settings(geocoder_url="https://geo.test/", geocoder_user_agent="AskMitra-test/1")
    client = httpx2.Client(transport=httpx2.MockTransport(lambda r: httpx2.Response(200, json=[])))
    geocoder = NominatimGeocoder(settings, client, pause=pauses.append)
    with pytest.raises(AddressNotFound):
        geocoder.geocode_area("20147", "Ashburn")
    assert pauses == [1.0]
