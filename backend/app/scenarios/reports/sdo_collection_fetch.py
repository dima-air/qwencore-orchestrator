"""
@file: sdo_collection_fetch.py
@description: Общий разбор JSON коллекций Mirapolis API v2 (GET + signed query).
@dependencies: httpx, app.services.sdo_client
@created: 2026-03-24
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

import httpx

from app.services.sdo_client import SDOClient

_LIST_KEYS = (
    "dataset",
    "data",
    "items",
    "records",
    "result",
    "rows",
    "persons",
    "certificates",
    "personGroups",
    "measureProgress",
    "progress",
)


def normalize_mirapolis_list_payload(payload: Any) -> list[dict[str, Any]]:
    """Приводит ответ v2 к списку объектов (строк таблицы)."""
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in _LIST_KEYS:
            v = payload.get(key)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [x for x in v if isinstance(x, dict)]
        for v in payload.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [x for x in v if isinstance(x, dict)]
        return [payload]
    return []


def fetch_signed_collection(
    client: SDOClient,
    path: str,
    params: dict[str, Any],
    *,
    max_rows: int,
) -> dict[str, Any]:
    """
    GET path с подписью; params попадают в query (включая limit).
    Возвращает тот же формат, что report-fetch: ok, error, column_names, rows, total_rows.
    """
    try:
        r = client.request("GET", path, params)
    except httpx.HTTPError as e:
        return {
            "ok": False,
            "error": f"HTTP-запрос: {e!s}",
            "column_names": [],
            "rows": [],
            "total_rows": 0,
        }

    if not r.is_success:
        return {
            "ok": False,
            "error": f"HTTP {r.status_code}: {r.text[:400]}",
            "column_names": [],
            "rows": [],
            "total_rows": 0,
        }

    try:
        payload = r.json()
    except ValueError as e:
        return {
            "ok": False,
            "error": f"JSON: {e!s}",
            "column_names": [],
            "rows": [],
            "total_rows": 0,
        }

    rows_all = normalize_mirapolis_list_payload(payload)
    total_rows = len(rows_all)
    cap = max(1, int(max_rows))
    trimmed = rows_all[:cap]
    column_names = list(trimmed[0].keys()) if trimmed else []

    return {
        "ok": True,
        "error": None,
        "column_names": column_names,
        "rows": trimmed,
        "total_rows": total_rows,
    }


_DEADLINE_NAME = re.compile(
    r"(end|deadline|due|finish|complete|expire|оконч|финиш|срок|просроч)",
    re.IGNORECASE,
)


def detect_deadline_column(column_names: list[str]) -> str | None:
    for c in column_names:
        if _DEADLINE_NAME.search(c):
            return c
    return None


def parse_loose_date(val: Any) -> date | None:
    """Пытается извлечь дату из типичных представлений Mirapolis / Excel."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, (int, float)):
        n = int(val)
        # ms vs s
        if n > 10_000_000_000:
            n //= 1000
        if n > 1_000_000_000:
            try:
                return datetime.fromtimestamp(n, tz=UTC).date()
            except (OSError, OverflowError, ValueError):
                return None
        return None
    s = str(val).strip()
    if not s:
        return None
    for fmt, take in (
        ("%Y-%m-%d", 10),
        ("%d.%m.%Y", 10),
        ("%d/%m/%Y", 10),
        ("%Y-%m-%dT%H:%M:%S", 19),
        ("%Y-%m-%d %H:%M:%S", 19),
    ):
        try:
            return datetime.strptime(s[:take], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def filter_rows_overdue_before(
    rows: list[dict[str, Any]],
    *,
    deadline_column: str,
    as_of: date,
) -> list[dict[str, Any]]:
    """Строки, у которых дата в колонке строго раньше as_of (типичная «просрочка» к указанной дате)."""
    out: list[dict[str, Any]] = []
    for row in rows:
        raw = row.get(deadline_column)
        d = parse_loose_date(raw)
        if d is not None and d < as_of:
            out.append(row)
    return out
