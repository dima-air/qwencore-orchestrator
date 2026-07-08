"""
@file: course_install_common.py
@description: Общие примитивы веб-API СДО для установки курсов (перенос Robin .itrobot).
@dependencies: httpx, hashlib, re, urllib.parse
@created: 2026-03-24
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from datetime import date, datetime
from typing import Any
from urllib.parse import quote_plus, urljoin

import httpx

from app.services.sdo_client import SDOClient


def ensure_web_login_html(client: httpx.Client, do_url: str, user: str, password: str) -> None:
    """Вход как в Robin: viewType=html + customloginformaction."""
    r = client.post(
        do_url,
        data={
            "viewType": "html",
            "user": user,
            "password": password,
            "doaction": "customloginformaction",
        },
    )
    r.raise_for_status()
    has_js = client.cookies.get("JSESSIONID") is not None or any(
        getattr(c, "name", "").upper() == "JSESSIONID" for c in client.cookies.jar
    )
    if not has_js:
        raise ValueError("Ошибка входа в СДО: не получен cookie JSESSIONID")


def extract_first_id_from_report_xml(text: str) -> str | None:
    """Первое совпадение вида >123< или <id>123</id> (как ExtractByTemplate в Robin)."""
    m = re.search(r">(\d+)<", text)
    if m:
        return m.group(1)
    m2 = re.search(r"<id>(\d+)</id>", text)
    if m2:
        return m2.group(1)
    return None


def report_lookup_id(
    api: SDOClient,
    report_template_id: int,
    param1: str,
    *,
    param2: str | None = None,
) -> str | None:
    """GET reportTemplates/{id}/report/xml?param1=…&param2=… с подписью SDOClient."""
    data: dict[str, Any] = {"param1": param1}
    if param2 is not None:
        data["param2"] = param2
    path = f"lms/service/v2/reportTemplates/{report_template_id}/report/xml"
    r = api.request("GET", path, data)
    if not r.is_success:
        return None
    return extract_first_id_from_report_xml(r.text)


def post_measure_create_robin(
    http: httpx.Client,
    base_url: str,
    appid: str,
    secretkey: str,
    fields: OrderedDict[str, str],
    *,
    timeout: float = 120.0,
) -> tuple[bool, str, str | None]:
    """
    POST /lms/service/v2/measures как в Robin (MD5 от полного URL с query, тело urlencoded).
    Возвращает (ok, response_text, measure_id_or_none).
    """
    root = base_url.rstrip("/")
    q_raw = "&".join(f"{k}={v}" for k, v in fields.items())
    sign_url = f"{root}/lms/service/v2/measures?{q_raw}&appid={appid}&secretkey={secretkey}"
    sign = hashlib.md5(sign_url.encode("utf-8")).hexdigest().upper()  # nosec B324
    body_parts = [f"{k}={quote_plus(str(v))}" for k, v in fields.items()]
    body_parts.append(f"appid={quote_plus(appid)}")
    body_parts.append(f"sign={sign}")
    body = "&".join(body_parts)
    url = f"{root}/lms/service/v2/measures"
    r = http.post(
        url,
        content=body.encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
        follow_redirects=True,
    )
    text = r.text
    mid = None
    m = re.search(r'meid"\s*:\s*"(\d+)', text)
    if m:
        mid = m.group(1)
    return r.is_success, text, mid


def put_measure_update_robin(
    http: httpx.Client,
    base_url: str,
    appid: str,
    secretkey: str,
    measure_id: int,
    fields: OrderedDict[str, str],
    *,
    timeout: float = 120.0,
) -> tuple[bool, str]:
    """PUT /lms/service/v2/measures/{id} — подпись MD5 от полного URL с query (как Robin)."""
    root = base_url.rstrip("/")
    q_raw = "&".join(f"{k}={v}" for k, v in fields.items())
    path_url = f"{root}/lms/service/v2/measures/{measure_id}"
    sign_url = f"{path_url}?{q_raw}&appid={appid}&secretkey={secretkey}"
    sign = hashlib.md5(sign_url.encode("utf-8")).hexdigest().upper()  # nosec B324
    body_parts = [f"{k}={quote_plus(str(v))}" for k, v in fields.items()]
    body_parts.append(f"appid={quote_plus(appid)}")
    body_parts.append(f"sign={sign}")
    body = "&".join(body_parts)
    r = http.put(
        path_url,
        content=body.encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
        follow_redirects=True,
    )
    return r.is_success, r.text


def post_attach_measure_to_group_robin(
    http: httpx.Client,
    base_url: str,
    appid: str,
    secretkey: str,
    group_id: int,
    measure_id: int,
    *,
    timeout: float = 120.0,
) -> tuple[bool, str]:
    """POST measureGroups/{gid}/childMeasures/{mid} с телом appid&sign."""
    root = base_url.rstrip("/")
    url = f"{root}/lms/service/v2/measureGroups/{group_id}/childMeasures/{measure_id}"
    sign_src = f"{url}?appid={appid}&secretkey={secretkey}"
    sign = hashlib.md5(sign_src.encode("utf-8")).hexdigest().upper()  # nosec B324
    body = f"appid={quote_plus(appid)}&sign={sign}"
    r = http.post(
        url,
        content=body.encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
        follow_redirects=True,
    )
    return r.is_success, r.text


def delete_measure_from_group_robin(
    http: httpx.Client,
    base_url: str,
    appid: str,
    secretkey: str,
    group_id: int,
    measure_id: int,
    *,
    timeout: float = 120.0,
) -> tuple[bool, str]:
    """DELETE measureGroups/{gid}/childMeasures/{mid}."""
    root = base_url.rstrip("/")
    url = f"{root}/lms/service/v2/measureGroups/{group_id}/childMeasures/{measure_id}"
    sign_src = f"{url}?appid={appid}&secretkey={secretkey}"
    sign = hashlib.md5(sign_src.encode("utf-8")).hexdigest().upper()  # nosec B324
    body = f"appid={quote_plus(appid)}&sign={sign}"
    r = http.request(
        "DELETE",
        url,
        content=body.encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
        follow_redirects=True,
    )
    return r.is_success, r.text


_BOUNDARY = "----WebKitFormBoundaryy4DpQWDuZw3rJtQU"


def _multipart_body(fields: list[tuple[str, str]], files: list[tuple[str, str, bytes, str]]) -> bytes:
    lines: list[bytes] = []
    crlf = b"\r\n"
    bnd = _BOUNDARY.encode("ascii")
    for key, val in fields:
        lines.append(b"--" + bnd + crlf)
        lines.append(f'Content-Disposition: form-data; name="{key}"'.encode() + crlf + crlf)
        lines.append(val.encode("utf-8") + crlf)
    for name, filename, content, ctype in files:
        lines.append(b"--" + bnd + crlf)
        disp = (
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"'.encode()
            + crlf
            + f"Content-Type: {ctype}".encode()
            + crlf
            + crlf
        )
        lines.append(disp)
        lines.append(content + crlf)
    lines.append(b"--" + bnd + b"--" + crlf)
    return b"".join(lines)


def web_upload_file_action(
    client: httpx.Client,
    do_root: str,
    sysfolder: str,
    upload_filename: str,
    file_bytes: bytes,
    content_type: str,
    *,
    timeout: float = 300.0,
) -> tuple[bool, str, str | None]:
    """
    POST /lms/Do?doaction=UploadFileAction (multipart).
    Возвращает (ok, response_text, file_id).
    """
    do_root = do_root.rstrip("/")
    upload_url = f"{do_root}/Do?doaction=UploadFileAction"
    body = _multipart_body([("sysfolder", sysfolder)], [("file", upload_filename, file_bytes, content_type)])
    r = client.post(
        upload_url,
        headers={"Content-Type": f"multipart/form-data; boundary={_BOUNDARY}"},
        content=body,
        timeout=timeout,
    )
    text = r.text
    fid = None
    m = re.search(r'"fileId"\s*:\s*"(\d+)"', text)
    if m:
        fid = m.group(1)
    return r.is_success, text, fid


def web_import_course_action(
    client: httpx.Client,
    do_url: str,
    file_id: str,
    *,
    set_status: str = "1",
    timeout: float = 120.0,
) -> httpx.Response:
    return client.post(
        do_url,
        data={
            "doaction": "ImportCourseAction",
            "fileid": file_id,
            "setstatus": set_status,
        },
        timeout=timeout,
    )


def web_grid_content_section(
    client: httpx.Client,
    do_url: str,
    content_id: str,
    codesection: str,
    *,
    timeout: float = 120.0,
) -> tuple[bool, str, str | None]:
    """Grid contentsectionlist с фильтром по cscode; возвращает csautonumber первой строки."""
    filters = {
        "className": "org.mirapolis.filter.AndGridFilter",
        "children": [
            {
                "clientFilterValues": [codesection],
                "className": "org.mirapolis.filter.StringGridFilter",
                "columnName": "cscode",
                "operation": {"gridStringOper": "equals"},
            }
        ],
    }
    r = client.post(
        do_url,
        data={
            "doaction": "Grid",
            "gridname": "contentsectionlistgrid",
            "type": "contentsectionlist",
            "id": content_id,
            "filters": json.dumps(filters, ensure_ascii=False),
        },
        timeout=timeout,
    )
    text = r.text
    m = re.search(r'"csautonumber"\s*:\s*"(\d+)"', text)
    if not m:
        m = re.search(r'"csautonumber"\s*:\s*(\d+)', text)
    sec = m.group(1) if m else None
    return r.is_success, text, sec


def web_include_content_group(
    client: httpx.Client,
    do_url: str,
    content_id: str,
    group_id: str,
    *,
    timeout: float = 120.0,
) -> httpx.Response:
    return client.post(
        do_url,
        data={
            "includeType": "gc",
            "doaction": "Include",
            "id": content_id,
            "type": "content",
            "choosingid": group_id,
        },
        timeout=timeout,
    )


def web_save_content_course(
    client: httpx.Client,
    do_url: str,
    *,
    content_id: str,
    constructor_date_field: str,
    constructor_date_value: str,
    content_name: str,
    section_autonumber: str,
    timeout: float = 120.0,
) -> httpx.Response:
    """Save content: дата в поле конструктора и привязка секций (как Robin)."""
    data: dict[str, str] = {
        "doaction": "Save",
        "contentid": content_id,
        "contentpassscore": "",
        "contentscorecalctype": "3",
        "scorecalcsectionid": section_autonumber,
        "contentstatuscalctype": "1",
        "contentstatuscalcsectionid": section_autonumber,
        "cviscurrent": "1",
        "savetype": "content",
        constructor_date_field: constructor_date_value,
    }
    if content_name:
        data["contentname"] = content_name
    return client.post(do_url, data=data, timeout=timeout)


def web_photo_upload_measure_cover(
    client: httpx.Client,
    do_root: str,
    image_filename: str,
    image_bytes: bytes,
    *,
    timeout: float = 120.0,
) -> tuple[bool, str, str | None]:
    """PhotoUploadFileAction, sysfolder MeasureCover."""
    do_root = do_root.rstrip("/")
    upload_url = f"{do_root}/Do?doaction=PhotoUploadFileAction"
    body = _multipart_body(
        [("sysfolder", "MeasureCover")],
        [("file", image_filename, image_bytes, "image/jpeg")],
    )
    r = client.post(
        upload_url,
        headers={"Content-Type": f"multipart/form-data; boundary={_BOUNDARY}"},
        content=body,
        timeout=timeout,
    )
    text = r.text
    fid = None
    m = re.search(r'"fileId"\s*:\s*"(\d+)"', text)
    if m:
        fid = m.group(1)
    return r.is_success, text, fid


def web_save_education_direction(
    client: httpx.Client,
    do_url: str,
    direction_name: str,
    *,
    timeout: float = 120.0,
) -> httpx.Response:
    return client.post(
        do_url,
        data={
            "doaction": "Save",
            "edname": direction_name,
            "edisactive": "1",
            "savetype": "educationdirection",
        },
        timeout=timeout,
    )


def web_save_commontag(
    client: httpx.Client,
    do_url: str,
    tag_name: str,
    rubricator_id: str,
    *,
    timeout: float = 120.0,
) -> httpx.Response:
    return client.post(
        do_url,
        data={
            "doaction": "Save",
            "rsname": tag_name,
            "rubid": rubricator_id,
            "rsisactive": "1",
            "savetype": "commontags",
        },
        timeout=timeout,
    )


def web_include_measure_extra(
    client: httpx.Client,
    do_url: str,
    *,
    measure_id: str,
    include_type: str,
    choosing_id: str,
    entity_type: str = "measure",
    timeout: float = 120.0,
) -> httpx.Response:
    """Include для мероприятия (qua, certtype, objectnotificationset)."""
    return client.post(
        do_url,
        data={
            "includeType": include_type,
            "doaction": "Include",
            "id": measure_id,
            "type": entity_type,
            "choosingid": choosing_id,
        },
        timeout=timeout,
    )


def web_save_measure_survey(
    client: httpx.Client,
    do_url: str,
    measure_id: str,
    survey_id: str,
    *,
    timeout: float = 120.0,
) -> httpx.Response:
    return client.post(
        do_url,
        data={
            "doaction": "Save",
            "mesurparticipant": "1",
            "meid": measure_id,
            "surid": survey_id,
            "mesurshowonmeasureframe": "1",
            "mesurcompulsory": "1",
            "savetype": "measuresurvey",
        },
        timeout=timeout,
    )


def get_person_id_by_login(
    api: SDOClient,
    login: str,
) -> str | None:
    """GET persons/byLogin/{login} — извлечь person id из JSON."""
    path = f"lms/service/v2/persons/byLogin/{quote_plus(login)}"
    r = api.request("GET", path, {})
    if not r.is_success:
        return None
    m = re.search(r'"personid"\s*:\s*"(\d+)"', r.text, re.I)
    if m:
        return m.group(1)
    m2 = re.search(r'"id"\s*:\s*"(\d+)"', r.text)
    return m2.group(1) if m2 else None


def post_measure_member_robin(
    http: httpx.Client,
    base_url: str,
    appid: str,
    measure_id: int,
    person_id: int,
    *,
    timeout: float = 120.0,
) -> tuple[bool, str]:
    """POST measures/{mid}/members/{personId} (зачисление тестировщика, как sharpcode40–42)."""
    root = base_url.rstrip("/")
    url = f"{root}/lms/service/v2/measures/{measure_id}/members/{person_id}"
    sign2 = hashlib.md5(url.encode("utf-8")).hexdigest().upper()  # nosec B324
    body = f"appid={quote_plus(appid)}&sign={sign2}"
    r = http.post(
        url,
        content=body.encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
        follow_redirects=True,
    )
    return r.is_success, r.text


def extract_content_id_from_import_response(text: str) -> str | None:
    m = re.search(r'"id"\s*:\s*"(\d+)"', text)
    return m.group(1) if m else None


def extract_name_from_save_response(text: str) -> str | None:
    m = re.search(r"<name>(.+?)</name>", text, re.DOTALL)
    return m.group(1).strip() if m else None


def lms_root_from_base(conn_base: str) -> str:
    """https://host/lms — для URL вида .../lms/Do."""
    return urljoin(conn_base.rstrip("/") + "/", "lms")


def parse_excel_date_string(s: str) -> str:
    """Текст **ДД.ММ.ГГГГ** или **ГГГГ-ММ-ДД** (в т.ч. из ``str(datetime)``) → строка даты для Mirapolis."""
    s = (s or "").strip()
    if not s:
        raise ValueError("Пустая дата")
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        d = datetime.strptime(s[:10], "%Y-%m-%d")
        return d.strftime("%Y-%m-%d 00:00:00.000")
    head = s[:10]
    if len(head) == 10 and head[2] == "." and head[5] == ".":
        d = datetime.strptime(head, "%d.%m.%Y")
        return d.strftime("%Y-%m-%d 00:00:00.000")
    tail = f"{s[:48]}…" if len(s) > 48 else s
    raise ValueError(
        "Ожидалась дата в формате ДД.ММ.ГГГГ или ГГГГ-ММ-ДД; "
        f"получено: {tail}"
    )


def excel_date_value_to_mirapolis_str(v: Any) -> str:
    """Значение ячейки Excel (``datetime`` / ``date`` / строка) → строка для API Mirapolis."""
    if v is None:
        raise ValueError("Пустая дата")
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d 00:00:00.000")
    if isinstance(v, date):
        return datetime.combine(v, datetime.min.time()).strftime("%Y-%m-%d 00:00:00.000")
    return parse_excel_date_string(str(v).strip())
