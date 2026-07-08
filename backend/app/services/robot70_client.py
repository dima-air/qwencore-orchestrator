"""
@file: robot70_client.py
@description: HTTP-вызовы «70-го робота» (serviceblock / servicestart) из Doc/РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ.txt.
@dependencies: httpx
@created: 2026-03-23
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.httpx_tls import httpx_verify


def _base(base_url: str) -> str:
    return base_url.strip().rstrip("/") + "/"


def is_service_blocked(
    base_url: str,
    *,
    conf_el: str,
    client_ip: str,
    verify_tls: bool = True,
    timeout: float = 30.0,
) -> bool:
    url = _base(base_url) + "serviceblock.php"
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=timeout) as client:
        r = client.get(url, params={"conf_el": conf_el, "ip_vrm": client_ip})
    text = r.text.lower()
    return "true" in text


def service_start(
    base_url: str,
    *,
    conf_el: str,
    client_ip: str,
    verify_tls: bool = True,
    timeout: float = 30.0,
) -> dict[str, Any] | None:
    """POST servicestart.php step=start. Возвращает payload для последующего step=stop."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payload = {
        "conf_el": conf_el,
        "time_work": "02:00:00",
        "step": "start",
        "time": now,
        "ip_vrm": client_ip,
    }
    url = _base(base_url) + "servicestart.php"
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=timeout) as client:
        r = client.post(url, json=payload)
    if not r.is_success:
        return None
    return payload


def service_stop(
    base_url: str,
    start_payload: dict[str, Any],
    *,
    verify_tls: bool = True,
    timeout: float = 30.0,
) -> dict[str, Any] | None:
    """Завершение сессии: вычисляет time_work от start_payload['time']."""
    start = datetime.strptime(str(start_payload["time"]), "%Y-%m-%d %H:%M:%S")
    end = datetime.now()
    td = end - start
    sec = int(td.total_seconds())
    h, sec = divmod(sec, 3600)
    m, sec = divmod(sec, 60)
    time_work = f"{h:02d}:{m:02d}:{sec:02d}"
    data = dict(start_payload)
    data["time_work"] = time_work
    data["step"] = "stop"
    data["time_start"] = data["time"]
    data["time"] = end.strftime("%Y-%m-%d %H:%M:%S")
    data["log"] = ""
    url = _base(base_url) + "servicestart.php"
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=timeout) as client:
        r = client.post(url, json=data)
    if not r.is_success:
        return None
    return data
