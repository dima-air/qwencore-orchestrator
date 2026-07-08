"""
@file: roles_import_from_file.py
@description: Назначение ролей из Excel: по строкам POST addToPerson / removeFromPerson (API v2).
@dependencies: openpyxl, httpx, app.services.sdo_client
@created: 2026-03-24
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import httpx
import openpyxl

from app.services.sdo_client import SDOClient

_ID_ALIASES = {"id", "personid", "person_id", "идентификатор", "person"}
_ADD_ALIASES = {"role_add_id", "roleaddid", "add_role", "role_add", "роль_add", "id_роль_добавить"}
_REM_ALIASES = {"role_remove_id", "roleremoveid", "remove_role", "role_remove", "роль_remove", "id_роль_снять"}


def _detect_column(headers: list[str], aliases: set[str]) -> str | None:
    for h in headers:
        key = h.strip().lower().replace(" ", "_")
        if key in aliases:
            return h
    return None


def _parse_int_cell(v: Any) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    s = str(v).strip()
    if not s:
        return None
    try:
        return int(float(s.replace(",", ".")))
    except ValueError:
        return None


def _parse_excel(
    data: bytes,
    *,
    id_column: str | None,
    role_add_column: str | None,
    role_remove_column: str | None,
) -> tuple[str, str | None, str | None, list[dict[str, Any]]]:
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_row = next(rows_iter)
    except StopIteration:
        return ("", None, None, [])

    headers = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(header_row)]

    id_col = id_column or _detect_column(headers, _ID_ALIASES)
    add_col = role_add_column or _detect_column(headers, _ADD_ALIASES)
    rem_col = role_remove_column or _detect_column(headers, _REM_ALIASES)

    records: list[dict[str, Any]] = []
    for raw in rows_iter:
        record: dict[str, Any] = {}
        for h, v in zip(headers, raw, strict=False):
            if v is not None and v != "":
                record[h] = v
        if record:
            records.append(record)

    return (id_col or "", add_col, rem_col, records)


def run_roles_import_from_file(
    client: SDOClient,
    *,
    file_path: Path,
    id_column: str | None = None,
    role_add_column: str | None = None,
    role_remove_column: str | None = None,
    default_role_add_id: int = 2327,
    default_role_remove_id: int = 28,
    max_rows: int = 2000,
    dry_run: bool = False,
) -> dict[str, Any]:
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
            "detected_id_column": "",
            "detected_role_add_column": "",
            "detected_role_remove_column": "",
        }

    id_col, add_col, rem_col, records = _parse_excel(
        raw,
        id_column=id_column,
        role_add_column=role_add_column,
        role_remove_column=role_remove_column,
    )

    if not id_col:
        return {
            "ok": False,
            "error": "Не найден столбец с person id (ID / personId / person_id).",
            "updated": 0,
            "total": 0,
            "errors": [],
            "preview_rows": [],
            "detected_id_column": "",
            "detected_role_add_column": add_col or "",
            "detected_role_remove_column": rem_col or "",
        }

    cap = min(len(records), max(1, int(max_rows)))
    slice_r = records[:cap]
    preview = slice_r[:5]

    if dry_run:
        keys = [id_col]
        if add_col:
            keys.append(add_col)
        if rem_col:
            keys.append(rem_col)
        return {
            "ok": True,
            "dry_run": True,
            "error": None,
            "detected_id_column": id_col,
            "detected_role_add_column": add_col or "",
            "detected_role_remove_column": rem_col or "",
            "updated": 0,
            "total": len(slice_r),
            "errors": [],
            "preview_rows": [{k: row.get(k) for k in keys} for row in preview],
        }

    updated = 0
    errors: list[dict[str, Any]] = []

    for row in slice_r:
        pid = _parse_int_cell(row.get(id_col))
        if pid is None or pid <= 0:
            errors.append({"row": row, "error": "Некорректный person id"})
            continue

        if add_col:
            ra = _parse_int_cell(row.get(add_col))
            role_add = default_role_add_id if ra is None else max(0, int(ra))
        else:
            role_add = max(0, int(default_role_add_id))

        if rem_col:
            rr = _parse_int_cell(row.get(rem_col))
            role_remove = default_role_remove_id if rr is None else max(0, int(rr))
        else:
            role_remove = max(0, int(default_role_remove_id))

        person_ok = True
        try:
            if role_add > 0:
                r_add = client.request(
                    "POST",
                    f"lms/service/v2/roles/{int(role_add)}/addToPerson/{int(pid)}",
                    {},
                )
                if not r_add.is_success:
                    errors.append(
                        {
                            "person_id": pid,
                            "step": "add_role",
                            "status_code": r_add.status_code,
                            "body_snippet": r_add.text[:200],
                        }
                    )
                    person_ok = False
            if role_remove > 0:
                r_rem = client.request(
                    "POST",
                    f"lms/service/v2/roles/{int(role_remove)}/removeFromPerson/{int(pid)}",
                    {},
                )
                if not r_rem.is_success:
                    errors.append(
                        {
                            "person_id": pid,
                            "step": "remove_role",
                            "status_code": r_rem.status_code,
                            "body_snippet": r_rem.text[:200],
                        }
                    )
                    person_ok = False
            if person_ok:
                updated += 1
        except httpx.HTTPError as e:
            errors.append({"person_id": pid, "error": str(e)[:300]})
        if len(errors) >= 200:
            break

    return {
        "ok": True,
        "dry_run": False,
        "error": None,
        "detected_id_column": id_col,
        "detected_role_add_column": add_col or "",
        "detected_role_remove_column": rem_col or "",
        "updated": updated,
        "total": len(slice_r),
        "errors": errors[:200],
        "preview_rows": [],
    }
