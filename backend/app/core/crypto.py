"""Encryption at rest for third-party credentials (Meta tokens, etc.).

ENCRYPTION_KEYS holds one or more Fernet keys, comma-separated, newest first. New values are
encrypted with the first key; any listed key can decrypt. To rotate: put a new key first, deploy,
run `rotate()` over stored values, then drop the old key.
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings


class CryptoError(RuntimeError):
    """Encryption isn't configured, or a value can't be decrypted with the configured keys."""


def _cipher_for(keys: str) -> MultiFernet:
    parts = [k.strip() for k in keys.split(",") if k.strip()]
    if not parts:
        raise CryptoError("ENCRYPTION_KEYS is not set")
    try:
        return MultiFernet([Fernet(k.encode()) for k in parts])
    except ValueError as exc:
        raise CryptoError("ENCRYPTION_KEYS holds an invalid key") from exc


@lru_cache
def _cipher(keys: str) -> MultiFernet:
    return _cipher_for(keys)


def encrypt(plaintext: str) -> str:
    return _cipher(get_settings().encryption_keys).encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _cipher(get_settings().encryption_keys).decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise CryptoError("Can't decrypt: no configured key matches") from exc


def rotate(token: str) -> str:
    """Re-encrypt with the newest key."""
    try:
        return _cipher(get_settings().encryption_keys).rotate(token.encode()).decode()
    except InvalidToken as exc:
        raise CryptoError("Can't rotate: no configured key matches") from exc


def generate_key() -> str:
    return Fernet.generate_key().decode()
