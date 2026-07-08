"""
@file: aihit_probe.py
@description: Проверка доступа к странице отчёта SSRS (АИХ ИТ) по NTLM.
@dependencies: requests, requests_ntlm
@created: 2026-03-25
"""

from __future__ import annotations

import logging
from typing import Any

import requests
from requests_ntlm import HttpNtlmAuth

logger = logging.getLogger(__name__)


def probe_ssrs_report_page(
    base_url: str,
    username: str,
    password: str,
    *,
    verify_tls: bool,
    item_path: str,
    timeout_sec: float = 30.0,
) -> dict[str, Any]:
    """
    GET к /Reports/Pages/Report.aspx с параметром ItemPath (как ReportDownloader).
    """
    host = base_url.strip().rstrip("/")
    if not host or not username or not password:
        return {
            "ok": False,
            "error": "Не заданы base_url, username или password",
            "status_code": None,
            "body_preview": "",
        }
    url = f"{host}/Reports/Pages/Report.aspx"
    params = {"ItemPath": item_path}
    try:
        with requests.Session() as session:
            session.auth = HttpNtlmAuth(username, password)
            session.headers["Accept-Language"] = "ru-RU,ru;q=0.9"
            session.verify = verify_tls
            resp = session.get(url, params=params, timeout=timeout_sec)
            body_preview = (resp.text or "")[:500]
            ok = resp.status_code == 200
            return {
                "ok": ok,
                "error": None if ok else f"HTTP {resp.status_code}",
                "status_code": resp.status_code,
                "body_preview": body_preview,
            }
    except Exception as e:
        logger.exception("probe_ssrs_report_page: %s", e)
        return {
            "ok": False,
            "error": str(e),
            "status_code": None,
            "body_preview": "",
        }
