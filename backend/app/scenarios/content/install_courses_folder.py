"""
@file: install_courses_folder.py
@description: Массовая установка курсов из папки (Robin INSTALL) с preflight и детальным audit_log.
@dependencies: openpyxl, install_courses_simple
@created: 2026-04-07
"""

from __future__ import annotations

from datetime import date
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from openpyxl import load_workbook

from app.models.sdo_connection import SdoConnection
from app.scenarios.content.install_courses_simple import run_install_courses_simple
from app.services.sdo_client import SDOClient


def _cell_str(ws: Any, col: str, row: int) -> str:
    v = ws[f"{col}{row}"].value
    if v is None:
        return ""
    return str(v).strip()


def _preflight_scan(
    folder: Path,
    excel_path: Path,
    start_row: int,
    audit_log: list[dict[str, Any]],
) -> dict[str, Any]:
    """Сканирует Excel: строки с непустым D; проверяет наличие zip и обложек в folder."""
    wb = load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb.active
    row = start_row
    zips: list[tuple[int, str]] = []
    covers: list[tuple[int, str]] = []
    while True:
        fn = _cell_str(ws, "D", row)
        if not fn:
            break
        zips.append((row, fn))
        cov = _cell_str(ws, "J", row)
        if cov:
            covers.append((row, cov))
        row += 1
    wb.close()

    missing_scorm: list[str] = []
    found_z = 0
    for _, name in zips:
        if (folder / name).is_file():
            found_z += 1
        else:
            if name not in missing_scorm:
                missing_scorm.append(name)

    covers_missing: list[str] = []
    for _, name in covers:
        if not (folder / name).is_file():
            if name not in covers_missing:
                covers_missing.append(name)

    audit_log.append(
        {
            "step": "preflight",
            "status": "ok",
            "total_rows": len(zips),
            "files_found": found_z,
            "files_missing": list(missing_scorm),
            "covers_missing": covers_missing,
        }
    )
    return {
        "total_rows": len(zips),
        "files_found": found_z,
        "missing_scorm": missing_scorm,
        "covers_missing": covers_missing,
    }


def run_install_courses_folder(
    web_client: httpx.Client,
    do_url: str,
    conn: SdoConnection,
    api: SDOClient,
    appid: str,
    secretkey: str,
    content_folder: str,
    excel_filename: str,
    *,
    report_template_content_group: int = 10416,
    report_template_measure_group: int = 10414,
    constructor_date_field: str = "constructorfield0eb4c1dbafb94385ada1",
    content_valid_until: date | None = None,
    start_row: int = 2,
    skip_if_measure_id: bool = True,
    verify_tls: bool | str = True,
    timeout: float = 120.0,
    progress_callback: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """
    Excel и SCORM лежат в одной папке с файлом Excel (как Robin INSTALL).
    ``excel_filename`` может быть относительным путём (например ``2/шаблон.xlsx``);
    рабочий каталог — родитель Excel, а не корень ``content_folder``.
    Полный журнал шагов в ``audit_log`` внутри возвращаемого dict.
    """
    bundle_root = Path(content_folder)
    excel_path = bundle_root / excel_filename
    if not excel_path.is_file():
        raise FileNotFoundError(f"Файл Excel не найден: {excel_path}")

    folder = excel_path.parent
    audit_log: list[dict[str, Any]] = []
    pf = _preflight_scan(folder, excel_path, start_row, audit_log)

    if pf["total_rows"] > 0 and pf["files_found"] == 0:
        raise ValueError(
            "Ни одного SCORM-файла из столбца D не найдено в папке — загрузка отменена."
        )

    if progress_callback:
        progress_callback(5, "Проверка списка файлов завершена, установка курсов…")

    raw = run_install_courses_simple(
        web_client,
        do_url,
        conn,
        api,
        appid,
        secretkey,
        excel_path,
        folder,
        report_template_content_group=report_template_content_group,
        report_template_measure_group=report_template_measure_group,
        constructor_date_field=constructor_date_field,
        content_valid_until=content_valid_until,
        start_row=start_row,
        skip_if_measure_id=skip_if_measure_id,
        verify_tls=verify_tls,
        timeout=timeout,
        audit_log=audit_log,
        progress_callback=progress_callback,
        progress_total_rows=int(pf["total_rows"]),
    )

    if progress_callback:
        progress_callback(100, "Готово")

    rows_out: list[dict[str, Any]] = list(raw["rows"])
    skipped = sum(1 for r in rows_out if r.get("skipped"))
    error_count = sum(1 for r in rows_out if r.get("ok") is False)

    return {
        "updated": int(raw["updated"]),
        "total": int(raw["total"]),
        "errors": list(raw["errors"]),
        "rows": rows_out,
        "total_rows": pf["total_rows"],
        "processed": int(raw["updated"]),
        "skipped": skipped,
        "error_count": error_count,
        "missing_files": pf["missing_scorm"],
        "covers_missing": pf["covers_missing"],
        "audit_log": audit_log,
    }
