"""
@file: sdo_web.py
@description: Веб-вход в СДО Mirapolis (/lms/Do), как в legacy Doc/*.txt.
@dependencies: httpx
@created: 2026-03-24
"""

from urllib.parse import urljoin

import httpx


def lms_do_url(base_url: str) -> str:
    return urljoin(base_url.rstrip("/") + "/", "lms/Do")


def ensure_web_login(client: httpx.Client, do_url: str, user: str, password: str) -> None:
    """POST customloginformaction; проверяет появление JSESSIONID."""
    r = client.post(
        do_url,
        data={
            "user": user,
            "password": password,
            "doaction": "customloginformaction",
        },
    )
    r.raise_for_status()
    has_js = client.cookies.get("JSESSIONID") is not None
    if not has_js:
        has_js = any(
            getattr(c, "name", "").upper() == "JSESSIONID" for c in client.cookies.jar
        )
    if not has_js:
        raise ValueError("Ошибка входа в СДО: не получен cookie JSESSIONID")
