"""
@file: espp_web_client.py
@description: Создание наряда в ЕСПП SM9 — синхронная обёртка над общим async-потоком (httpx).
@dependencies: httpx, asyncio
@created: 2026-03-28
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.services.espp_sm9_flow import HttpxSm9Port, run_sm9_order
from app.services.httpx_tls import effective_sdo_ca_bundle, httpx_verify


def _sm9_root(url: str) -> str:
    return url.strip().rstrip("/")


def create_espp_sm9_order(
    *,
    web_base_url: str,
    login: str,
    password: str,
    recordid: str,
    process: str,
    subprocess: str,
    tnk_name: str,
    assignment: str,
    assignee: str,
    resolution: str,
    full_description: str,
    short_description: str,
    verify_tls: bool = True,
    timeout: float = 300.0,
) -> dict[str, Any]:
    """
    Возвращает dict: result_status (0=ESPP down, 1=error, 2=success), result_text (HTML-лог).
    """
    base = _sm9_root(web_base_url)
    verify = httpx_verify(verify_tls, effective_sdo_ca_bundle())

    with httpx.Client(verify=verify, timeout=timeout, follow_redirects=True) as session:
        port = HttpxSm9Port(session)
        return asyncio.run(
            run_sm9_order(
                port,
                web_base_url=base,
                login=login,
                password=password,
                recordid=recordid,
                process=process,
                subprocess=subprocess,
                tnk_name=tnk_name,
                assignment=assignment,
                assignee=assignee,
                resolution=resolution,
                full_description=full_description,
                short_description=short_description,
            )
        )
