"""
@file: change_rd_web_password.py
@description: POST на RD Web password.aspx (алгоритм как Doc/change_robot_password.txt, без захардкоженных секретов).
@created: 2026-03-23
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.services.httpx_tls import httpx_verify


def parse_tab_separated_accounts(multiline: str, *, max_rows: int = 80) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for line in multiline.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            raise ValueError(
                "Каждая непустая строка: login<TAB>старый_пароль<TAB>новый_пароль (табуляция как разделитель)"
            )
        u, oldp, newp = parts[0].strip(), parts[1], parts[2]
        if not u or not oldp or not newp:
            continue
        rows.append((u, oldp, newp))
    if not rows:
        raise ValueError("Нет ни одной учётной записи в многострочном поле")
    if len(rows) > max_rows:
        raise ValueError(f"Не более {max_rows} строк за один запуск")
    return rows


def _guess_error_message(status_code: int, text: str) -> str | None:
    if status_code >= 400:
        return f"HTTP {status_code}"
    low = text.lower()
    if any(
        x in low
        for x in (
            "incorrect password",
            "invalid password",
            "access denied",
            "неверн",
            "неверный пароль",
        )
    ):
        return "Портал вернул страницу с признаками ошибки (проверьте ответ вручную)"
    return None


def run_change_rd_web_password(
    *,
    page_url: str,
    domain: str,
    verify_tls: bool,
    accounts: list[tuple[str, str, str]],
    cookie_domain: str | None,
    cookie_value: str | None,
) -> dict[str, Any]:
    ua = "Mozilla/5.0 (compatible; SmartLMS/0.1; +https://github.com/)"
    errors: list[dict[str, str]] = []
    updated = 0
    host_for_cookie = cookie_domain
    if not host_for_cookie:
        try:
            host_for_cookie = urlparse(page_url).hostname or ""
        except Exception:
            host_for_cookie = ""

    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=90.0, follow_redirects=True) as client:
        for username, old_pw, new_pw in accounts:
            if cookie_value and host_for_cookie:
                client.cookies.set("TSWAAuthClientSideCookie", cookie_value, domain=host_for_cookie)
            data = {
                "DomainUserName": f"{domain}\\{username}",
                "UserPass": old_pw,
                "NewUserPass": new_pw,
                "ConfirmNewUserPass": new_pw,
            }
            try:
                r = client.post(page_url, data=data, headers={"User-Agent": ua})
            except httpx.HTTPError as e:
                errors.append({"username": username, "error": str(e)[:500]})
                continue
            snippet = re.sub(r"\s+", " ", r.text)[:400]
            err = _guess_error_message(r.status_code, r.text)
            if err:
                errors.append({"username": username, "error": f"{err}. Фрагмент ответа: {snippet}"})
            else:
                updated += 1

    return {
        "updated": updated,
        "total": len(accounts),
        "errors": errors,
    }
