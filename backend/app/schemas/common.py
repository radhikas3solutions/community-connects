import re

from pydantic import BaseModel, ConfigDict, Field

# Postcodes worldwide: "20147", "20147-1234", "SW1A 1AA", "500032", "K1A 0B1".
POSTCODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9 -]{1,14}$"
CURRENCY_PATTERN = r"^[A-Z]{3}$"  # ISO 4217: "USD", "INR", "GBP"


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class GeoPoint(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


def country_code(value: object) -> object:
    """ "in " -> "IN" (ISO 3166-1 alpha-2); blank -> None. Use as a mode="before" validator."""
    if not isinstance(value, str):
        return value
    value = value.strip().upper()
    if not value:
        return None
    if not re.fullmatch(r"[A-Z]{2}", value):
        raise ValueError("Use a 2-letter country code, like US or IN")
    return value


def currency_code(value: object) -> object:
    """ "inr" -> "INR". Use as a mode="before" validator; the field pattern checks the rest."""
    return value.strip().upper() if isinstance(value, str) else value
