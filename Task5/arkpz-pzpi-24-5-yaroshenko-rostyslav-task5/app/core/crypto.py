import base64
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings
from app.core.constants import Crypto


class FieldCipher:
    def __init__(self, key: bytes) -> None:
        if len(key) != Crypto.AES_KEY_BYTES:
            raise ValueError(f"Encryption key must be {Crypto.AES_KEY_BYTES} bytes long")
        self._aead = AESGCM(key)

    def encrypt(self, plaintext: str) -> str:
        nonce = os.urandom(Crypto.GCM_NONCE_BYTES)
        ciphertext = self._aead.encrypt(nonce, plaintext.encode(), None)
        return base64.b64encode(nonce + ciphertext).decode()

    def decrypt(self, token: str) -> str:
        raw = base64.b64decode(token)
        nonce, ciphertext = raw[: Crypto.GCM_NONCE_BYTES], raw[Crypto.GCM_NONCE_BYTES :]
        return self._aead.decrypt(nonce, ciphertext, None).decode()


@lru_cache
def get_field_cipher() -> FieldCipher:
    return FieldCipher(base64.b64decode(get_settings().field_encryption_key))
