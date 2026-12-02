import pytest
from pydantic import ValidationError

from app.models.enums import ListingStatus, ListingType
from app.schemas.listing import ListingCreate, ListingUpdate
from app.schemas.profile import ProfileUpdate


def test_free_listing_forces_zero_price() -> None:
    listing = ListingCreate(listing_type=ListingType.FREE, title_en="Free couch")
    assert listing.price_cents == 0


def test_free_listing_with_price_rejected() -> None:
    with pytest.raises(ValidationError, match="Free listings"):
        ListingCreate(listing_type=ListingType.FREE, title_en="Couch", price_cents=500)


def test_sell_listing_needs_price() -> None:
    with pytest.raises(ValidationError, match="need a price"):
        ListingCreate(listing_type=ListingType.SELL, title_en="Bike")


def test_rent_listing_needs_price() -> None:
    with pytest.raises(ValidationError, match="need a price"):
        ListingCreate(listing_type=ListingType.RENT, title_en="Wedding mandap")
    assert ListingCreate(listing_type=ListingType.RENT, title_en="Mandap", price_cents=30000)


def test_buy_listing_without_price_ok() -> None:
    assert ListingCreate(listing_type=ListingType.BUY, title_en="Looking for a crib")


def test_title_required_in_some_language() -> None:
    with pytest.raises(ValidationError, match="title"):
        ListingCreate(listing_type=ListingType.BUY)


def test_telugu_only_title_ok() -> None:
    listing = ListingCreate(listing_type=ListingType.FREE, title_te="ఉచిత సోఫా", source_language="te")
    assert listing.title_te == "ఉచిత సోఫా"


def test_owner_cannot_set_moderation_status() -> None:
    with pytest.raises(ValidationError):
        ListingUpdate(status=ListingStatus.REMOVED)
    assert ListingUpdate(status=ListingStatus.SOLD).status == ListingStatus.SOLD


def test_profile_zip_validation() -> None:
    assert ProfileUpdate(zip_code="22030").zip_code == "22030"
    # Postcodes from anywhere: UK, Canada, India.
    for code in ("SW1A 1AA", "K1A 0B1", "500032"):
        assert ProfileUpdate(zip_code=code).zip_code == code
    for bad in ("#####", "1", "-2030"):
        with pytest.raises(ValidationError):
            ProfileUpdate(zip_code=bad)


def test_country_codes() -> None:
    assert ProfileUpdate(country="in").country == "IN"
    assert ListingUpdate(country=" gb ").country == "GB"
    for bad in ("IND", "1A", "U"):
        with pytest.raises(ValidationError):
            ProfileUpdate(country=bad)


def test_listing_currency() -> None:
    listing = ListingCreate(listing_type=ListingType.SELL, title_en="Sofa", price_cents=5000)
    assert listing.currency == "USD"
    inr = ListingCreate(
        listing_type=ListingType.SELL, title_en="Sofa", price_cents=900_000_00, currency="inr"
    )
    assert inr.currency == "INR"
    with pytest.raises(ValidationError):
        ListingCreate(listing_type=ListingType.SELL, title_en="Sofa", price_cents=1, currency="US")
