"""V4Crypto: the app's custom request/response envelope.

Requests use X25519 ECDH with a pinned server public key, HKDF-SHA256 key
derivation and AES-256-GCM.  Responses use a pinned AES-GCM key and are
transported as base64(base64(16B nonce) + base64(16B mac) + base64(ciphertext)).
"""

from __future__ import annotations

import base64
import json
import os
import re
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .constants import DECRYPT_INFO, RESPONSE_KEY, SERVER_PUBLIC_KEY_B64

SERVER_PUBLIC_KEY = base64.b64decode(SERVER_PUBLIC_KEY_B64)


def encrypt_request(data: Any) -> str:
    """Encrypt a JSON-serialisable payload for the hidden V4 endpoints."""
    priv = X25519PrivateKey.generate()
    pub = priv.public_key().public_bytes_raw()
    shared = priv.exchange(X25519PublicKey.from_public_bytes(SERVER_PUBLIC_KEY))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=pub, info=DECRYPT_INFO).derive(shared)
    nonce = os.urandom(12)
    if isinstance(data, (bytes, bytearray)):
        plaintext = bytes(data)
    elif isinstance(data, str):
        plaintext = data.encode("utf-8")
    else:
        plaintext = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ciphertext_and_tag = AESGCM(key).encrypt(nonce, plaintext, None)
    ciphertext, tag = ciphertext_and_tag[:-16], ciphertext_and_tag[-16:]
    return base64.b64encode(pub + nonce + ciphertext + tag).decode("ascii")


def decrypt_response(body: str) -> str:
    """Decrypt a V4 endpoint response body into its plaintext string."""
    body = (body or "").strip()
    if not body:
        raise ValueError("empty response")
    raw = base64.b64decode(body, validate=False)
    text = raw.decode("latin1")
    parts = re.findall(r"[A-Za-z0-9+/]+={0,2}", text)
    if len(parts) < 3:
        raise ValueError(f"invalid envelope ({len(parts)} parts)")
    nonce, mac, ciphertext = (base64.b64decode(p) for p in parts[:3])
    plaintext = AESGCM(RESPONSE_KEY).decrypt(nonce, ciphertext + mac, None)
    return plaintext.decode("utf-8")
