"""
@file: sdo_connection_client.py
@description: SDOClient из записи подключения (расшифровка secretkey).
@dependencies: app.models.sdo_connection, app.services.encryption, app.services.sdo_client
@created: 2026-03-25
"""

from app.core.config import get_settings
from app.models.sdo_connection import SdoConnection
from app.services.encryption import decrypt_secret
from app.services.sdo_client import SDOClient


def sdo_client_from_connection(conn: SdoConnection) -> SDOClient:
    sk = decrypt_secret(conn.secretkey_enc)
    settings = get_settings()
    return SDOClient(
        conn.base_url,
        conn.appid,
        sk,
        verify_tls=conn.verify_tls,
        ca_bundle=settings.sdo_ca_bundle,
    )
