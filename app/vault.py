"""Secrets at rest: TMS keys are encrypted, phone numbers are kept only as a keyed hash and a masked form."""
import base64
import hashlib
import hmac
import os
import re
import time

from cryptography.fernet import Fernet


def _derived_key(purpose: bytes) -> bytes:
    secret = os.environ.get("APP_SECRET", "")
    if len(secret) < 16:
        raise RuntimeError("APP_SECRET must be set to at least 16 characters")
    return hmac.new(secret.encode(), purpose, hashlib.sha256).digest()


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(_derived_key(b"tms-key-encryption")))


def encrypt(text: str) -> bytes:
    return _fernet().encrypt(text.encode())


def decrypt(token: bytes) -> str:
    return _fernet().decrypt(bytes(token)).decode()


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone)[-10:]  # drop +91, spaces and dashes


def phone_hash(phone: str) -> str:
    """Same number, same hash, so STOP can block it across shipments. Keyed, so it cannot be reversed by
    hashing every 10-digit number."""
    return hmac.new(_derived_key(b"phone-hash"), _digits(phone).encode(), hashlib.sha256).hexdigest()


def mask_phone(phone: str) -> str:
    d = _digits(phone)
    return d[:2] + "x" * (len(d) - 4) + d[-2:]


def ops_session(passcode: str, expires: int) -> str:
    """A signed session token. It names the passcode, so changing OPS_PASSWORD ends every session."""
    sig = hmac.new(_derived_key(b"ops-session"), f"{expires}.{passcode}".encode(), hashlib.sha256).hexdigest()
    return f"{expires}.{sig}"


def ops_session_valid(token: str | None, passcode: str) -> bool:
    if not (token and passcode):
        return False
    expires = token.split(".", 1)[0]
    if not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(token, ops_session(passcode, int(expires)))
