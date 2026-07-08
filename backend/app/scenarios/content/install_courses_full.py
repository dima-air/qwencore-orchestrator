"""
@file: install_courses_full.py
@description: Установка курсов из Excel — расширенный поток (Robin «ТУ new.itrobot»).
@dependencies: openpyxl, httpx, course_install_common
@created: 2026-03-24
"""

from __future__ import annotations

import re
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx
from openpyxl import load_workbook

from app.models.sdo_connection import SdoConnection
from app.scenarios.content.course_install_common import (
    excel_date_value_to_mirapolis_str,
    delete_measure_from_group_robin,
    extract_content_id_from_import_response,
    extract_first_id_from_report_xml,
    extract_name_from_save_response,
    get_person_id_by_login,
    lms_root_from_base,
    post_attach_measure_to_group_robin,
    post_measure_create_robin,
    post_measure_member_robin,
    put_measure_update_robin,
    report_lookup_id,
    web_grid_content_section,
    web_import_course_action,
    web_include_content_group,
    web_include_measure_extra,
    web_photo_upload_measure_cover,
    web_save_commontag,
    web_save_content_course,
    web_save_education_direction,
    web_save_measure_survey,
    web_upload_file_action,
)
from app.services.sdo_client import SDOClient


def _cell_str(ws: Any, col: str, row: int) -> str:
    v = ws[f"{col}{row}"].value
    if v is None:
        return ""
    return str(v).strip()


def _resolve_direction_ids(
    web_client: httpx.Client,
    do_url: str,
    api: SDOClient,
    direction_text: str,
    razd_tag: str,
    report_template_direction: int,
) -> str:
    """Список ID направлений через #!# (как edu_directions в Robin)."""
    parts = [p.strip() for p in direction_text.split(razd_tag) if p.strip()]
    ids: list[str] = []
    for dname in parts:
        did = report_lookup_id(api, report_template_direction, dname)
        if did:
            ids.append(did)
            continue
        r = web_save_education_direction(web_client, do_url, dname)
        if not r.is_success:
            raise ValueError(f"Не создано направление «{dname}»")
        did2 = extract_first_id_from_report_xml(r.text)
        if not did2:
            m = re.search(r"<id>(\d+)</id>", r.text)
            did2 = m.group(1) if m else None
        if not did2:
            raise ValueError(f"Не получен id направления «{dname}»")
        ids.append(did2)
    return "#!#".join(ids)


def _resolve_competency_ids(
    api: SDOClient,
    competitions_raw: str,
    razd_qua: str,
    report_template_qua: int,
) -> str:
    if not competitions_raw.strip():
        return ""
    qua_ids: list[str] = []
    for raw in competitions_raw.split(razd_qua):
        q = raw.strip()
        if not q:
            continue
        padded = ("00000000" + q)[-8:] if len(q) <= 8 else q[-8:]
        did = report_lookup_id(api, report_template_qua, padded)
        if not did:
            raise ValueError(f"Компетенция с кодом «{q}» не найдена")
        qua_ids.append(did)
    return razd_qua.join(qua_ids)


def _resolve_tag_ids(
    web_client: httpx.Client,
    do_url: str,
    api: SDOClient,
    tagnames: str,
    razd_qua: str,
    report_template_tag: int,
    rubricator_id: str,
) -> str:
    if not tagnames.strip():
        return ""
    tags: list[str] = []
    for tag in [t.strip() for t in tagnames.split(razd_qua) if t.strip()]:
        tid = report_lookup_id(api, report_template_tag, tag)
        if tid:
            tags.append(tid)
            continue
        r = web_save_commontag(web_client, do_url, tag, rubricator_id)
        if not r.is_success:
            raise ValueError(f"Не создан тег «{tag}»")
        tid2 = extract_first_id_from_report_xml(r.text)
        if not tid2:
            m = re.search(r"<id>(\d+)</id>", r.text)
            tid2 = m.group(1) if m else None
        if not tid2:
            raise ValueError(f"Не получен id тега «{tag}»")
        tags.append(tid2)
    return "#!#".join(tags)


def _duration_to_hours_minutes(duration_cell: str) -> str:
    if not duration_cell.strip():
        return ""
    try:
        v = float(duration_cell.replace(",", ".")) * 60.0
        return f"{v:.1f}".replace(",", ".")
    except ValueError:
        return ""


def download_kdk_zip(
    http: httpx.Client,
    kdk_base: str,
    file_id: str,
    dest_dir: Path,
    *,
    timeout: float = 300.0,
) -> Path:
    """Скачать zip с КДК (как WebClient.DownloadFile)."""
    url = f"{kdk_base.rstrip('/')}/download/{quote_plus(file_id)}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"{file_id}_dl.zip"
    r = http.get(url, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    out.write_bytes(r.content)
    return out


def run_install_courses_full(
    web_client: httpx.Client,
    do_url: str,
    conn: SdoConnection,
    api: SDOClient,
    appid: str,
    secretkey: str,
    excel_path: Path,
    assets_dir: Path,
    *,
    standard_access_schema: bool = True,
    report_template_direction: int = 11040,
    report_template_tag: int = 10395,
    report_template_qua: int = 11435,
    report_template_after_approval: int = 11201,
    rubricator_id: str = "1492",
    notification_choosing_id: str = "4508",
    survey_id: str = "3435",
    certificate_choosing_id: str = "654",
    probation_measure_group_id: int = 44619,
    kdk_base_url: str = "https://kdk.rzd",
    razd_tag: str = "; ",
    razd_qua: str = ", ",
    constructor_date_field: str = "constructorfield0eb4c1dbafb94385ada1",
    upload_filename_alias: str = "ДКРЭ.zip",
    start_row: int = 21,
    verify_tls: bool | str = True,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """
    Расширенный цикл (колонки как в ТУ new.itrobot).
    start_row по умолчанию 21 — как в исходном роботе (переменная i=21m).
    """
    lms_root = lms_root_from_base(conn.base_url)
    wb = load_workbook(excel_path, read_only=False, data_only=True)
    ws = wb.active
    rows_out: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    updated = 0
    row = start_row
    while True:
        url_kdk = _cell_str(ws, "D", row)
        scorm_fn = _cell_str(ws, "E", row)
        contentid_cell = _cell_str(ws, "F", row)
        if not url_kdk and not scorm_fn and not contentid_cell:
            break
        measure_existing = _cell_str(ws, "Y", row)
        if measure_existing:
            row += 1
            continue
        ctx: dict[str, Any] = {"row": row}
        try:
            measurename = _cell_str(ws, "J", row)
            contentname = _cell_str(ws, "B", row)
            measuredescription = _cell_str(ws, "K", row)
            cover_filename = _cell_str(ws, "L", row)
            duration_raw = _cell_str(ws, "Q", row)
            competitions = _cell_str(ws, "R", row)
            is_certificate = _cell_str(ws, "T", row)
            is_survey = _cell_str(ws, "U", row)
            is_notification = _cell_str(ws, "V", row)
            codesection = _cell_str(ws, "G", row)
            direction = _cell_str(ws, "P", row)
            test_logins = _cell_str(ws, "X", row)
            tagnames = _cell_str(ws, "S", row)
            customer = _cell_str(ws, "O", row)
            contentgroup_id = _cell_str(ws, "H", row)
            measuregroup_ids = _cell_str(ws, "I", row)
            status_type = _cell_str(ws, "AA", row)
            startdate = excel_date_value_to_mirapolis_str(ws[f"M{row}"].value)
            enddate = excel_date_value_to_mirapolis_str(ws[f"N{row}"].value)
            if codesection:
                mco = re.search(r"[A-Za-z0-9\-]+", codesection)
                if mco:
                    codesection = mco.group(0)
            edu_directions = _resolve_direction_ids(
                web_client, do_url, api, direction, razd_tag, report_template_direction
            )
            duration_hm = _duration_to_hours_minutes(duration_raw)
            metags = _resolve_tag_ids(
                web_client,
                do_url,
                api,
                tagnames,
                razd_qua,
                report_template_tag,
                rubricator_id,
            )
            qua_resolved = _resolve_competency_ids(
                api, competitions, razd_qua, report_template_qua
            )
            courseid = contentid_cell
            if status_type == "На установку" and not courseid:
                scorm_name = scorm_fn
                if not scorm_fn and url_kdk:
                    kdk_id = re.sub(r"\D", "", url_kdk) or url_kdk
                    dl_path = download_kdk_zip(
                        web_client, kdk_base_url, kdk_id, assets_dir
                    )
                    ts = datetime.now().strftime("%d%m%Y_%H%M%S")
                    scorm_name = f"{kdk_id}_{ts}.zip"
                    final_zip = assets_dir / scorm_name
                    dl_path.rename(final_zip)
                if not scorm_name:
                    raise ValueError("Нет SCORM-файла и ссылки КДК")
                spath = assets_dir / scorm_name
                if not spath.is_file():
                    raise FileNotFoundError(str(spath))
                raw = spath.read_bytes()
                ok_u, txt_u, file_id = web_upload_file_action(
                    web_client,
                    lms_root,
                    "contentversions",
                    upload_filename_alias,
                    raw,
                    "application/zip",
                    timeout=timeout * 2,
                )
                if not ok_u or not file_id:
                    raise ValueError(f"Upload: {txt_u[:400]}")
                r_imp = web_import_course_action(web_client, do_url, file_id, timeout=timeout)
                if not r_imp.is_success:
                    raise ValueError("ImportCourseAction")
                courseid = extract_content_id_from_import_response(r_imp.text)
                if not courseid:
                    raise ValueError("Нет content id")
                ok_g, _, sec_auto = web_grid_content_section(
                    web_client, do_url, courseid, codesection, timeout=timeout
                )
                if not ok_g or not sec_auto:
                    raise ValueError("Grid секций")
                r_inc = web_include_content_group(
                    web_client, do_url, courseid, contentgroup_id, timeout=timeout
                )
                if not r_inc.is_success:
                    raise ValueError("Include группы контента")
                r_save = web_save_content_course(
                    web_client,
                    do_url,
                    content_id=courseid,
                    constructor_date_field=constructor_date_field,
                    constructor_date_value=enddate,
                    content_name=contentname,
                    section_autonumber=sec_auto,
                    timeout=timeout,
                )
                if not r_save.is_success:
                    raise ValueError("Save content")
                nm = extract_name_from_save_response(r_save.text)
                if nm:
                    contentname = nm
                cy = datetime.now().strftime("%Y")
                contentname = f"{contentname} {cy}"
                web_save_content_course(
                    web_client,
                    do_url,
                    content_id=courseid,
                    constructor_date_field=constructor_date_field,
                    constructor_date_value=enddate,
                    content_name=contentname,
                    section_autonumber=sec_auto,
                    timeout=timeout,
                )
            if not measurename:
                measurename = contentname
            ws[f"F{row}"] = int(courseid) if str(courseid).isdigit() else courseid
            ws[f"B{row}"] = contentname
            ws[f"J{row}"] = measurename
            wb.save(excel_path)
            cover_fid = ""
            if cover_filename:
                cp = assets_dir / cover_filename
                if cp.is_file():
                    img = cp.read_bytes()
                    "image/png" if cp.suffix.lower() == ".png" else "image/jpeg"
                    ok_p, _, cover_fid = web_photo_upload_measure_cover(
                        web_client, lms_root, cp.name, img, timeout=timeout
                    )
                    if not ok_p or not cover_fid:
                        raise ValueError("Обложка")
            asid = "2" if standard_access_schema else "4"
            measure_id: str | None = None
            if status_type == "На установку":
                fields: OrderedDict[str, str] = OrderedDict()
                fields["asid"] = asid
                fields["contentid"] = str(courseid)
                fields["mecloseaccesstype"] = "1"
                fields["mecoverfile"] = cover_fid
                fields["medescription"] = measuredescription
                fields["medirections"] = edu_directions
                fields["meeduform"] = "1"
                fields["meenddate"] = enddate
                fields["mehoursminutes"] = duration_hm or "0.0"
                fields["mename"] = measurename
                fields["mestartdate"] = startdate
                fields["metags"] = metags
                fields["metype"] = "1"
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
                measure_id = mid
            elif status_type == "После апробации":
                rpt = api.request(
                    "GET",
                    f"lms/service/v2/reportTemplates/{report_template_after_approval}/report/xml",
                    {"param1": customer, "param2": measurename},
                )
                if not rpt.is_success:
                    raise ValueError("Отчёт апробации")
                matches = list(re.finditer(r">(\d+)<", rpt.text))
                if len(matches) != 1:
                    raise ValueError("Курс на апробации: ожидается ровно одна строка")
                measure_id = matches[0].group(1)
                fields_put: OrderedDict[str, str] = OrderedDict()
                fields_put["asid"] = asid
                fields_put["contentid"] = str(courseid)
                fields_put["mecloseaccesstype"] = "1"
                fields_put["mecoverfile"] = cover_fid
                fields_put["medesc"] = ""
                fields_put["medescription"] = measuredescription
                fields_put["medirections"] = edu_directions
                fields_put["meeduform"] = "1"
                fields_put["meenddate"] = enddate
                fields_put["mehoursminutes"] = duration_hm or "0.0"
                fields_put["mename"] = measurename
                fields_put["mestartdate"] = startdate
                fields_put["metags"] = metags
                fields_put["metype"] = "1"
                ok_pu, txt_pu = put_measure_update_robin(
                    web_client,
                    conn.base_url,
                    appid,
                    secretkey,
                    int(measure_id),
                    fields_put,
                    timeout=timeout,
                )
                if not ok_pu:
                    raise ValueError(f"PUT measure: {txt_pu[:300]}")
                ok_del, _ = delete_measure_from_group_robin(
                    web_client,
                    conn.base_url,
                    appid,
                    secretkey,
                    probation_measure_group_id,
                    int(measure_id),
                    timeout=timeout,
                )
                if not ok_del:
                    pass
            else:
                raise ValueError(f"Неизвестный status_type: {status_type}")
            if not measure_id:
                raise ValueError("Нет measure_id")
            if is_notification.lower() in ("есть", "yes", "1", "true"):
                web_include_measure_extra(
                    web_client,
                    do_url,
                    measure_id=str(measure_id),
                    include_type="objectnotificationset",
                    choosing_id=notification_choosing_id,
                )
            for qid in [x.strip() for x in qua_resolved.split(razd_qua) if x.strip()]:
                web_include_measure_extra(
                    web_client,
                    do_url,
                    measure_id=str(measure_id),
                    include_type="qua",
                    choosing_id=qid,
                )
            if is_survey.lower() in ("есть", "yes", "1", "true"):
                web_save_measure_survey(web_client, do_url, str(measure_id), survey_id)
            if is_certificate.lower() in ("есть", "yes", "1", "true"):
                web_include_measure_extra(
                    web_client,
                    do_url,
                    measure_id=str(measure_id),
                    include_type="certtype",
                    choosing_id=certificate_choosing_id,
                )
            for mg in [x.strip() for x in measuregroup_ids.split(",") if x.strip()]:
                post_attach_measure_to_group_robin(
                    web_client,
                    conn.base_url,
                    appid,
                    secretkey,
                    int(mg),
                    int(measure_id),
                    timeout=timeout,
                )
            for login in [x.strip() for x in test_logins.split(razd_qua) if x.strip()]:
                pid = get_person_id_by_login(api, login)
                if not pid:
                    raise ValueError(f"Пользователь не найден: {login}")
                post_measure_member_robin(
                    web_client,
                    conn.base_url,
                    appid,
                    int(measure_id),
                    int(pid),
                    timeout=timeout,
                )
            ws[f"Y{row}"] = int(measure_id)
            wb.save(excel_path)
            updated += 1
            rows_out.append({**ctx, "ok": True, "measure_id": int(measure_id), "content_id": int(courseid)})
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
