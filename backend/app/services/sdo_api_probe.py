"""
@file: sdo_api_probe.py
@description: Лёгкий вызов подписанного REST v2 для проверки appid/secret (как плановый POST .../test).
@dependencies: app.services.sdo_client
@created: 2026-03-27
"""

from app.services.sdo_client import SDOClient


def probe_signed_api_persons(client: SDOClient) -> tuple[bool, int | None, str | None]:
    """
    GET lms/service/v2/persons с минимальным набором параметров.
    Сначала limit=1; при HTTP 400 пробуем без параметров (разные версии Mirapolis).
    """
    api_path = "lms/service/v2/persons"
    endpoint = client.absolute_request_url(api_path)
    attempts: tuple[dict[str, str], ...] = ({"limit": "1"}, {})
    last_ok = False
    last_code: int | None = None
    last_msg: str | None = None
    for params in attempts:
        try:
            r = client.request("GET", api_path, params)
        except Exception as e:
            return False, None, str(e)[:500]
        last_code = r.status_code
        last_ok = 200 <= r.status_code < 300
        tail = (r.text or "")[:240].replace("\n", " ")
        if last_ok:
            last_msg = "OK"
        else:
            dup_hint = ""
            if "/lms/lms/" in endpoint:
                dup_hint = (
                    " Частая причина 404: в «Базовый URL» уже указан суффикс /lms — уберите его "
                    "(к пути автоматически добавляется lms/service/v2/...). "
                )
            last_msg = f"HTTP {r.status_code}: {tail} Запрос: GET {endpoint}.{dup_hint}"
        if last_ok or r.status_code != 400:
            break
    return last_ok, last_code, last_msg
