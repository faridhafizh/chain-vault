"""Crypto helpers (extracted from app.py).

AES-256-GCM + PBKDF2HMAC-SHA256 for data keys, SHA256 for master hash.
"""
import base64
import hashlib
import hmac
import os

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


def generate_key_from_password(password: str, salt: bytes) -> tuple[bytes, bytes]:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=100000, backend=default_backend())
    return kdf.derive(password.encode()), salt


def encrypt_data(key: bytes, data: str) -> str:
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, data.encode(), None)
    return base64.b64encode(nonce + ciphertext).decode()


def decrypt_data(key: bytes, encrypted_data: str) -> str:
    data_bytes = base64.b64decode(encrypted_data)
    aesgcm = AESGCM(key)
    nonce, ciphertext = data_bytes[:12], data_bytes[12:]
    return aesgcm.decrypt(nonce, ciphertext, None).decode()


def hash_block(data: str, previous_hash: str) -> str:
    return hashlib.sha256(f"{previous_hash}{data}".encode()).hexdigest()


def hash_master_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def sign_data(key: bytes, data: str) -> str:
    return hmac.new(key, data.encode(), hashlib.sha256).hexdigest()
