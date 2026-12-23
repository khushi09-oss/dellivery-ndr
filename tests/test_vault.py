import hashlib

import pytest
from cryptography.fernet import InvalidToken

from app import vault


def test_encrypted_key_round_trips_and_hides_the_key():
    box = vault.encrypt("tms-key-123456")
    assert b"tms-key-123456" not in box
    assert vault.decrypt(box) == "tms-key-123456"


def test_another_secret_cannot_decrypt(monkeypatch):
    box = vault.encrypt("tms-key-123456")
    monkeypatch.setenv("APP_SECRET", "a-completely-different-secret")
    with pytest.raises(InvalidToken):
        vault.decrypt(box)


def test_missing_or_short_secret_fails_closed(monkeypatch):
    monkeypatch.setenv("APP_SECRET", "short")
    with pytest.raises(RuntimeError):
        vault.encrypt("x")


def test_phone_hash_ignores_formatting_and_is_keyed():
    h = vault.phone_hash("+91 98765 43210")
    assert h == vault.phone_hash("9876543210")
    assert h != hashlib.sha256(b"9876543210").hexdigest()  # a plain hash could be reversed by trying every number


def test_mask_phone():
    assert vault.mask_phone("9876543210") == "98xxxxxx10"
