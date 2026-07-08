"""
@file: install_courses_simple.py
@description: Установка курсов из Excel (Robin «Техучеба» / INSTALL.itrobot) — упрощённый поток.
@dependencies: openpyxl, httpx, course_install_common
@created: 2026-03-24
"""

from __future__ import annotations

import time
import zipfile
from collections import OrderedDict
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from openpyxl import load_workbook

from app.models.sdo_connection import SdoConnection
from app.scenarios.content.course_install_common import (
    excel_date_value_to_mirapolis_str,
    extract_content_id_from_import_response,
    extract_name_from_save_response,
    lms_root_from_base,
    post_attach_measure_to_group_robin,
    post_measure_create_robin,
    report_lookup_id,
    web_grid_content_section,
    web_import_course_action,
    web_include_content_group,
    web_photo_upload_measure_cover,
    web_save_content_course,
    web_upload_file_action,
)
from app.services.sdo_client import SDOClient


def _cell_str(ws: Any, col: str, row: int) -> str:
    v = ws[f"{col}{row}"].value
    if v is None:
        return ""
    return str(v).strip()


def _content_actual_plus_two_years() -> str:
    return (datetime.now() + timedelta(days=730)).strftime("%Y-%m-%d 00:00:00.000")


def _content_actual_date_str(until: date | None) -> str:
    if until is not None:
        return until.strftime("%Y-%m-%d 00:00:00.000")
    return _content_actual_plus_two_years()


@contextmanager
def _audit_step(
    audit_log: list[dict[str, Any]] | None,
    row: int,
    step: str,
    **audit_extra: Any,
) -> Any:
    """Контекст для шага установки: elapsed_ms и статус ok/error в audit_log."""
    t0 = time.monotonic()
    try:
        yield
        if audit_log is not None:
            entry: dict[str, Any] = {
                "row": row,
                "step": step,
                "status": "ok",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
            }
            for k, v in audit_extra.items():
                if v is not None:
                    entry[k] = v
            audit_log.append(entry)
    except Exception as exc:
        if audit_log is not None:
            entry_err: dict[str, Any] = {
                "row": row,
                "step": step,
                "status": "error",
                "error": str(exc)[:800],
                "error_type": type(exc).__name__,
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
            }
            for k, v in audit_extra.items():
                if v is not None:
                    entry_err[k] = v
            audit_log.append(entry_err)
        raise


def run_install_courses_simple(
    web_client: httpx.Client,
    do_url: str,
    conn: SdoConnection,
    api: SDOClient,
    appid: str,
    secretkey: str,
    excel_path: Path,
    assets_dir: Path,
    *,
    report_template_content_group: int = 10416,
    report_template_measure_group: int = 10414,
    constructor_date_field: str = "constructorfield0eb4c1dbafb94385ada1",
    content_valid_until: date | None = None,
    start_row: int = 2,
    skip_if_measure_id: bool = True,
    verify_tls: bool | str = True,
    timeout: float = 120.0,
    audit_log: list[dict[str, Any]] | None = None,
    progress_callback: Callable[[int, str], None] | None = None,
    progress_total_rows: int | None = None,
) -> dict[str, Any]:
    """
    Цикл по Excel: столбцы B..N как в INSTALL.itrobot.
    Файлы SCORM и обложек — в каталоге assets_dir (имена из столбцов D и J).
    """
    lms_root = lms_root_from_base(conn.base_url)
    wb = load_workbook(excel_path, read_only=False, data_only=True)
    ws = wb.active
    rows_out: list[dict[str, Any]] = []
    updated = 0
    errors: list[dict[str, Any]] = []
    row = start_row
    while True:
        filename = _cell_str(ws, "D", row)
        if not filename:
            break
        if progress_callback and progress_total_rows and progress_total_rows > 0:
            n = row - start_row + 1
            pct = 5 + int((n - 1) / progress_total_rows * 90)
            progress_callback(
                min(95, max(5, pct)),
                f"Строка {row} ({n}/{progress_total_rows})",
            )
        measure_existing = _cell_str(ws, "M", row)
        if skip_if_measure_id and measure_existing:
            if audit_log is not None:
                audit_log.append(
                    {
                        "row": row,
                        "step": "skip_row",
                        "status": "ok",
                        "reason": "measure_id_exists",
                        "measure_id": measure_existing,
                    }
                )
            rows_out.append({"row": row, "skipped": True, "reason": "measure_id_exists"})
            row += 1
            continue
        contentname = _cell_str(ws, "B", row)
        courseid_in = _cell_str(ws, "C", row)
        codesection = _cell_str(ws, "E", row)
        contentgroupname = _cell_str(ws, "F", row)
        groupname = _cell_str(ws, "G", row)
        mename = _cell_str(ws, "H", row)
        medescription = _cell_str(ws, "I", row)
        coverphoto = _cell_str(ws, "J", row)
        contentid_cell = _cell_str(ws, "N", row)
        ctx: dict[str, Any] = {"row": row}
        try:
            with _audit_step(audit_log, row, "parse_dates"):
                startdate = excel_date_value_to_mirapolis_str(ws[f"K{row}"].value)
                enddate = excel_date_value_to_mirapolis_str(ws[f"L{row}"].value)
        except Exception as e:
            err_parse = str(e)[:500]
            errors.append({"row": row, "step": "parse_date", "error": err_parse})
            rows_out.append({**ctx, "ok": False, "error": err_parse})
            row += 1
            continue

        try:
            if not courseid_in and not contentid_cell:
                scorm_path = assets_dir / filename
                with _audit_step(audit_log, row, "check_file", file=filename):
                    if not scorm_path.is_file():
                        raise FileNotFoundError(f"Нет файла SCORM: {scorm_path}")
                with _audit_step(
                    audit_log,
                    row,
                    "find_content_group",
                    group_name=contentgroupname,
                    report_template_id=report_template_content_group,
                ):
                    gid_c = report_lookup_id(
                        api, report_template_content_group, contentgroupname
                    )
                    if not gid_c:
                        raise ValueError(
                            f"Группа контента «{contentgroupname}» не найдена по отчёту"
                        )
                raw = scorm_path.read_bytes()
                with _audit_step(audit_log, row, "upload_scorm", file=filename):
                    ok_u, txt_u, file_id = web_upload_file_action(
                        web_client,
                        lms_root,
                        "contentversions",
                        filename,
                        raw,
                        "application/zip",
                        timeout=timeout * 2,
                    )
                    if not ok_u or not file_id:
                        raise ValueError(f"UploadFileAction: {txt_u[:400]}")
                with _audit_step(audit_log, row, "import_course", file=filename):
                    r_imp = web_import_course_action(
                        web_client, do_url, file_id, timeout=timeout
                    )
                    imp_text = r_imp.text
                    if not r_imp.is_success:
                        raise ValueError(f"ImportCourseAction HTTP {r_imp.status_code}")
                    courseid = extract_content_id_from_import_response(imp_text)
                    if not courseid:
                        raise ValueError("Не извлечён content id после импорта")
                with _audit_step(audit_log, row, "grid_content_section", code=codesection):
                    ok_g, _, section_id = web_grid_content_section(
                        web_client, do_url, courseid, codesection, timeout=timeout
                    )
                    if not ok_g or not section_id:
                        raise ValueError("Не найден csautonumber секции по коду раздела")
                with _audit_step(audit_log, row, "include_content_group", group_id=gid_c):
                    r_inc = web_include_content_group(
                        web_client, do_url, courseid, gid_c, timeout=timeout
                    )
                    if not r_inc.is_success:
                        raise ValueError(f"Include группы контента: {r_inc.status_code}")
                actual_date = _content_actual_date_str(content_valid_until)
                with _audit_step(audit_log, row, "save_content", content_id=courseid):
                    r_save = web_save_content_course(
                        web_client,
                        do_url,
                        content_id=courseid,
                        constructor_date_field=constructor_date_field,
                        constructor_date_value=actual_date,
                        content_name=contentname,
                        section_autonumber=section_id,
                        timeout=timeout,
                    )
                    if not r_save.is_success or "Error" in r_save.text:
                        raise ValueError(f"Save content: {r_save.text[:300]}")
                if not mename:
                    nm = extract_name_from_save_response(r_save.text)
                    if nm:
                        mename = nm
            elif contentid_cell:
                courseid = contentid_cell
                if not mename:
                    ref = courseid_in or ""
                    if ref.isdigit():
                        mename = _cell_str(ws, "H", int(ref))
                if not mename:
                    mename = contentname or f"Курс {courseid}"
                if audit_log is not None:
                    audit_log.append(
                        {
                            "row": row,
                            "step": "reuse_existing_content",
                            "status": "ok",
                            "content_id": str(courseid),
                            "source": "column_N",
                        }
                    )
            else:
                courseid = courseid_in
                if not mename and courseid_in.isdigit():
                    rref = int(courseid_in)
                    if rref != row:
                        alt = _cell_str(ws, "H", rref)
                        if alt:
                            mename = alt
                if not mename:
                    mename = contentname or f"Курс {courseid}"
                if audit_log is not None:
                    audit_log.append(
                        {
                            "row": row,
                            "step": "reuse_existing_content",
                            "status": "ok",
                            "content_id": str(courseid),
                            "source": "column_C",
                        }
                    )

            cover_fid = ""
            if coverphoto:
                cp = assets_dir / coverphoto
                if cp.is_file():
                    with _audit_step(audit_log, row, "upload_cover", file=coverphoto):
                        img = cp.read_bytes()
                        cp.suffix.lower()
                        ok_p, _, cover_fid = web_photo_upload_measure_cover(
                            web_client,
                            lms_root,
                            cp.name,
                            img,
                            timeout=timeout,
                        )
                        if not ok_p or not cover_fid:
                            raise ValueError("Не удалось загрузить обложку")
                elif audit_log is not None:
                    audit_log.append(
                        {
                            "row": row,
                            "step": "upload_cover",
                            "status": "warning",
                            "file": coverphoto,
                            "error": "Файл обложки не найден в каталоге, мероприятие без обложки",
                        }
                    )

            fields: OrderedDict[str, str] = OrderedDict()
            fields["contentid"] = courseid
            fields["mecoverfile"] = cover_fid
            fields["medescription"] = medescription
            fields["meeduform"] = "1"
            fields["meenddate"] = enddate
            fields["mename"] = mename
            fields["mestartdate"] = startdate
            fields["metype"] = "1"
            with _audit_step(audit_log, row, "create_measure", mename=mename):
                ok_m, resp_m, mid = post_measure_create_robin(
                    web_client,
                    conn.base_url,
                    appid,
                    secretkey,
                    fields,
                    timeout=timeout,
                )
                if not ok_m or not mid:
                    raise ValueError(f"POST measures: {resp_m[:400]}")
            with _audit_step(
                audit_log,
                row,
                "find_measure_group",
                group_name=groupname,
                report_template_id=report_template_measure_group,
            ):
                gid_m = report_lookup_id(api, report_template_measure_group, groupname)
                if not gid_m:
                    raise ValueError(
                        f"Группа мероприятий «{groupname}» не найдена по отчёту"
                    )
            with _audit_step(
                audit_log, row, "attach_measure_group", measure_id=mid, group_id=gid_m
            ):
                ok_a, resp_a = post_attach_measure_to_group_robin(
                    web_client,
                    conn.base_url,
                    appid,
                    secretkey,
                    int(gid_m),
                    int(mid),
                    timeout=timeout,
                )
                if not ok_a:
                    raise ValueError(f"Привязка к группе мероприятий: {resp_a[:300]}")
            with _audit_step(
                audit_log,
                row,
                "write_excel",
                columns={"M": int(mid), "N": int(courseid), "H": mename},
            ):
                ws[f"N{row}"] = int(courseid)
                ws[f"H{row}"] = mename
                ws[f"M{row}"] = int(mid)
                wb.save(excel_path)
            updated += 1
            rows_out.append(
                {
                    **ctx,
                    "ok": True,
                    "content_id": int(courseid),
                    "measure_id": int(mid),
                }
            )
        except Exception as ex:
            err = str(ex)[:500]
            errors.append({"row": row, "error": err})
            rows_out.append({**ctx, "ok": False, "error": err})
        row += 1
    wb.close()
    return {
        "updated": updated,
        "total": len(rows_out),
        "errors": errors[:200],
        "rows": rows_out[:500],
    }


def extract_course_assets_dir(zip_path: Path, dest: Path) -> None:
    """Распаковка zip с SCORM/обложками во временный каталог."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest)
