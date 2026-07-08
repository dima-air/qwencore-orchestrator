"""
@file: persons_import.py
@description: Импорт пользователей из Excel: PUT /persons/{id} для каждой строки.
@created: 2026-03-23

Формат Excel:
  Строка 1  — заголовки. Один из столбцов называется «ID» (или «personId» / «person_id»)
              и содержит числовой идентификатор пользователя в СДО.
  Строки 2+ — данные. Все остальные столбцы передаются как поля PUT /persons/{id}.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import httpx
import openpyxl

from app.services.sdo_client import SDOClient

_ID_ALIASES = {"id", "personid", "person_id", "идентификатор", "person"}


def _detect_id_column(headers: list[str]) -> str | None:
    for h in headers:
        if h.strip().lower() in _ID_ALIASES:
            return h
    return None


def _parse_excel(data: bytes, *, id_column: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    """
    Читает первый лист Excel, возвращает (detected_id_col, rows).
    Каждая строка — словарь {header: cell_value}.
    Ячейки-«None» пропускаются.
    """
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_row = next(rows_iter)
    except StopIteration:
        return ("", [])

    headers = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(header_row)]

    detected = id_column or _detect_id_column(headers)

    records: list[dict[str, Any]] = []
    for raw in rows_iter:
        record: dict[str, Any] = {}
        for h, v in zip(headers, raw, strict=False):
            if v is not None:
                record[h] = v
        if record:
            records.append(record)

    return (detected or "", records)


def run_persons_import_from_file(
    client: SDOClient,
    *,
    file_path: Path,
    id_column: str | None = None,
    max_rows: int = 2000,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Читает Excel из file_path, для каждой строки вызывает PUT /persons/{id}
    с остальными колонками в качестве полей.

    При dry_run=True возвращает preview без отправки запросов.
    """
    try:
        raw = file_path.read_bytes()
    except OSError as e:
        return {
            "ok": False,
            "error": f"Файл недоступен: {e!s}",
            "updated": 0,
            "total": 0,
            "errors": [],
            "preview_rows": [],
        }

    detected_col, records = _parse_excel(raw, id_column=id_column)

    if not detected_col:
        return {
            "ok": False,
            "error": (
                "Не найден столбец с идентификатором пользователя. "
                f"Ожидается один из: {', '.join(sorted(_ID_ALIASES))}."
            ),
            "updated": 0,
            "total": 0,
            "errors": [],
            "preview_rows": [],
        }

    limited = records[:max_rows]
    preview = [{k: v for k, v in r.items()} for r in limited[:5]]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "error": None,
            "detected_id_column": detected_col,
            "total": len(limited),
            "updated": 0,
            "errors": [],
            "preview_rows": preview,
        }

    path_tpl = "lms/service/v2/persons/{pid}"
    updated = 0
    errors: list[dict[str, Any]] = []

    for rec in limited:
        raw_pid = rec.get(detected_col)
        if raw_pid is None:
            errors.append({"row": rec, "error": f"Пустое значение в столбце «{detected_col}»"})
            continue
        pid_str = str(raw_pid).strip()
        if not pid_str.isdigit():
            errors.append({"person_id_raw": raw_pid, "error": "ID не является целым числом"})
            continue
        pid = int(pid_str)

        fields = {k: v for k, v in rec.items() if k != detected_col and v is not None}
        if not fields:
            errors.append({"person_id": pid, "error": "Нет полей для обновления в строке"})
            continue

        try:
            r = client.request("PUT", path_tpl.format(pid=pid), fields)
            if r.is_success:
                updated += 1
            else:
                errors.append(
                    {
                        "person_id": pid,
                        "status_code": r.status_code,
                        "body_snippet": r.text[:240],
                    }
                )
        except httpx.HTTPError as e:
            errors.append({"person_id": pid, "error": str(e)[:300]})

        if len(errors) >= 100:
            break

    return {
        "ok": True,
        "dry_run": False,
        "error": None,
        "detected_id_column": detected_col,
        "updated": updated,
        "total": len(limited),
        "errors": errors[:100],
        "preview_rows": preview,
    }
