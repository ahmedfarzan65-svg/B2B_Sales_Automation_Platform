"""Envelope encryption for provider keys, tokens and SMTP passwords (FR-WS-08).

Blob layout: version(1) | wrap_nonce(12) | wrapped_data_key(48) | nonce(12) | ciphertext.
The master key comes from ENCRYPTION_KEY (swap for KMS in production).
"""
import base64
import hashlib
import hmac
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

VERSION = b"\x01"


def _master():
    key = base64.b64decode(settings.ENCRYPTION_KEY)
    assert len(key) == 32, "ENCRYPTION_KEY must be 32 bytes, base64 encoded"
    return AESGCM(key)


def encrypt(plaintext: str, context: str) -> bytes:
    """`context` (e.g. workspace id) is authenticated: a blob cannot be moved to another tenant."""
    data_key, n1, n2 = AESGCM.generate_key(256), os.urandom(12), os.urandom(12)
    wrapped = _master().encrypt(n1, data_key, context.encode())
    return VERSION + n1 + wrapped + n2 + AESGCM(data_key).encrypt(n2, plaintext.encode(), context.encode())


def decrypt(blob: bytes, context: str) -> str:
    blob = bytes(blob)
    assert blob[:1] == VERSION, "unknown secret version"
    n1, wrapped, n2, body = blob[1:13], blob[13:61], blob[61:73], blob[73:]
    data_key = _master().decrypt(n1, wrapped, context.encode())
    return AESGCM(data_key).decrypt(n2, body, context.encode()).decode()


def mask(secret: str) -> str:
    return f"****{secret[-4:]}" if len(secret) >= 8 else "****"


def new_token(n=32) -> str:
    return secrets.token_urlsafe(n)


def hash_token(token: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), token.encode(), hashlib.sha256).hexdigest()
