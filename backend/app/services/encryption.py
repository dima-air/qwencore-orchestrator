"""
@file: encryption.py
@description: Шифрование секретов СДО (Fernet).
@dependencies: cryptography
@created: 2026-03-23
"""

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _fernet() -> Fernet:
    key = get_settings().sdo_encryption_key.strip()
    if not key:
        raise ValueError("SDO_ENCRYPTION_KEY не задан в окружении")
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_secret(plain: str) -> bytes:
    return _fernet().encrypt(plain.encode("utf-8"))


def decrypt_secret(blob: bytes) -> str:
    try:
        return _fernet().decrypt(blob).decode("utf-8")
    except InvalidToken as e:
        raise ValueError("Не удалось расшифровать секрет (неверный ключ или данные)") from e
