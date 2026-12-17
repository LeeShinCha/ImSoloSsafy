"""짝사랑 저장 형식 (ADR-008). 대상 user_id는 평문으로 DB에 두지 않는다."""

import hashlib
import hmac
import os
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings


def pair_hmac(from_id: UUID, to_id: UUID) -> str:
    """HMAC(CRUSH_HMAC_KEY, "from:to") 16진수 64자."""
    if not settings.CRUSH_HMAC_KEY:
        raise RuntimeError("CRUSH_HMAC_KEY is not set")
    return hmac.new(settings.CRUSH_HMAC_KEY.encode(), f"{from_id}:{to_id}".encode(), hashlib.sha256).hexdigest()


def _aead() -> AESGCM:
    if not settings.CRUSH_ENC_KEY:
        raise RuntimeError("CRUSH_ENC_KEY is not set")
    return AESGCM(hashlib.sha256(settings.CRUSH_ENC_KEY.encode()).digest())


def encrypt_target(from_id: UUID, to_id: UUID) -> bytes:
    """AES-256-GCM(nonce 12바이트 + 암호문). from_id를 AAD로 묶어 다른 사람 행으로 옮겨도 풀리지 않게 한다."""
    nonce = os.urandom(12)
    return nonce + _aead().encrypt(nonce, to_id.bytes, str(from_id).encode())


def decrypt_target(from_id: UUID, blob: bytes | memoryview) -> UUID:
    data = bytes(blob)
    return UUID(bytes=_aead().decrypt(data[:12], data[12:], str(from_id).encode()))
