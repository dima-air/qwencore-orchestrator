"""
@file: ucpk_measure_tests.py
@description: УЦПК — создание мероприятий из Excel в папке медиа (Doc/УЦПК/tests.py, tests_fpk.py).
@dependencies: httpx, openpyxl, pandas, SDOClient, sdo_web
@created: 2026-04-13
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import date, datetime, time
from io import BytesIO
from pathlib import Path
from typing import Any, Callable

import httpx
import pandas as pd
from openpyxl import load_workbook

from app.services.sdo_client import SDOClient
from app.services.sdo_web import ensure_web_login, lms_do_url

logger = logging.getLogger(__name__)

ProgressFn = Callable[[int, str], None]


def _fmt_dm(v: Any) -> str:
    if isinstance(v, datetime):
        return v.strftime("%d.%m.%Y")
    return pd.Timestamp(v).strftime("%d.%m.%Y")


def _signed_api_path(base_url: str, *segments: str) -> str:
    """Путь service/v2/... с учётом того, указан ли в base_url суффикс /lms."""
    rest = "/".join(segments)
    u = base_url.rstrip("/")
    if u.endswith("/lms"):
        return f"service/v2/{rest}"
    return f"lms/service/v2/{rest}"


def _noop_progress(_p: int, _m: str) -> None:
    return None


class UcpkMeasureTestProcessor:
    """Порт логики MeasureTestProcessor из Doc/УЦПК без секретов в коде и без win32com."""

    def __init__(
        self,
        api: SDOClient,
        base_url: str,
        web_client: httpx.Client,
        do_url: str,
        *,
        user_group_id: int,
        user_group_id_itog: int,
        user_measure_group_id: int,
        robot_id: int,
        reestr_resource_id: int,
        reestr_path: Path,
        end_date_deadline: datetime,
        progress: ProgressFn | None = None,
    ) -> None:
        self._api = api
        self._base_url = base_url.rstrip("/")
        self._web = web_client
        self._do_url = do_url
        self.user_group_id = user_group_id
        self.user_group_id_itog = user_group_id_itog
        self.user_measure_group_id = user_measure_group_id
        self.robot_id = robot_id
        self.reestr_resource_id = reestr_resource_id
        self.reestr_path = Path(reestr_path)
        self.end_date_deadline = end_date_deadline
        self._progress = progress or _noop_progress

    def _log_req(self, response: httpx.Response, *, secret: bool = False) -> str:
        if not secret:
            log = f"URL: {response.request.url}\nBODY: {response.request.content!r}\n"
        else:
            log = "URL/BODY: скрыто\n"
        log += f"METHOD: {response.request.method}\nSTATUS: {response.status_code}\n"
        if not secret:
            log += f"RESPONSE: {response.text[:2000]}"
        else:
            log += "RESPONSE: скрыто"
        return log

    def get_person_data(self, personid: int) -> dict[str, Any]:
        path = _signed_api_path(self._base_url, "persons", str(personid))
        r = self._api.request("GET", path, {})
        if not r.is_success:
            logger.error(self._log_req(r, secret=True))
            raise ValueError("Ошибка API СДО (persons)")
        return r.json()

    def auth_login(self, login: str, password: str) -> str:
        path = _signed_api_path(self._base_url, "auth", "login")
        r = self._api.request("POST", path, {"login": login, "password": password})
        if not r.is_success:
            logger.error(self._log_req(r, secret=True))
            raise ValueError("Ошибка API СДО (auth login)")
        data = r.json()
        token = data.get("access_token")
        if not token:
            raise ValueError("В ответе auth нет access_token")
        return str(token)

    def auth_logout(self, session: str) -> None:
        path = _signed_api_path(self._base_url, "auth", "logout")
        r = self._api.request("POST", path, {"usrsesid": session})
        if not r.is_success:
            logger.error(self._log_req(r, secret=True))
            raise ValueError("Ошибка API СДО (logout)")

    def get_file_data(self, fileid: str, session: str) -> bytes:
        url = f"{self._base_url}/Do?doaction=DownloadFileAction&fileId={fileid}&usrsesid={session}"
        r = self._web.get(url)
        if not r.is_success:
            logger.error(self._log_req(r, secret=True))
            raise ValueError("Ошибка скачивания файла")
        return r.content

    def add_group(self, resourceid: int, groupid: int) -> None:
        path = _signed_api_path(
            self._base_url,
            "mediaUserGroups",
            str(groupid),
            "childObjects",
            str(resourceid),
        )
        r = self._api.request("POST", path, {})
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (add_group)")

    def remove_group(self, resourceid: int, groupid: int) -> None:
        path = _signed_api_path(
            self._base_url,
            "mediaUserGroups",
            str(groupid),
            "childObjects",
            str(resourceid),
        )
        r = self._api.request("DELETE", path, {})
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (remove_group)")

    def change_resource_name(self, resource: dict[str, Any], status: str) -> dict[str, Any]:
        rid = int(resource["rid"])
        path = _signed_api_path(self._base_url, "mediaResources", str(rid))
        rname = resource.get("rname") or ""
        r = self._api.request("PUT", path, {"rname": f"{status} {rname}"[:250]})
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (rename resource)")
        return r.json()

    def add_measure_group(self, measureid: int, groupid: int) -> None:
        path = _signed_api_path(
            self._base_url,
            "measureGroups",
            str(groupid),
            "childMeasures",
            str(measureid),
        )
        r = self._api.request("POST", path, {})
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (add_measure_group)")

    def add_measure_user_group(self, measureid: int, groupid: int) -> None:
        path = _signed_api_path(
            self._base_url,
            "measureUserGroups",
            str(groupid),
            "childObjects",
            str(measureid),
        )
        r = self._api.request("POST", path, {})
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (add_measure_user_group)")

    def create_measure(self, data: pd.Series) -> dict[str, Any]:
        startdate = data.iloc[7]
        enddate = data.iloc[8]
        if pd.isna(data.iloc[9]):
            starttime = time()
        else:
            if isinstance(data.iloc[9], date) and not isinstance(data.iloc[9], datetime):
                starttime = time()
            elif isinstance(data.iloc[9], datetime):
                starttime = data.iloc[9].time()
            else:
                starttime = data.iloc[9]  # type: ignore[assignment]
        if pd.isna(data.iloc[10]):
            endtime = time(hour=23, minute=59)
        else:
            if isinstance(data.iloc[10], date) and not isinstance(data.iloc[10], datetime):
                endtime = time()
            elif isinstance(data.iloc[10], datetime):
                endtime = data.iloc[10].time()
            else:
                endtime = data.iloc[10]  # type: ignore[assignment]

        sd = startdate.date() if isinstance(startdate, datetime) else startdate
        ed = enddate.date() if isinstance(enddate, datetime) else enddate
        start = datetime.combine(sd, starttime).strftime("%Y-%m-%d %H:%M:%S.000")
        end = datetime.combine(ed, endtime).strftime("%Y-%m-%d %H:%M:%S.000")
        d: dict[str, Any] = {
            "mecontenttype": 4,
            "meeduform": 1,
            "mename": data.iloc[3],
            "meregistration": (1 if data.iloc[5] == "Саморегистрация" else "2"),
            "metype": 1,
            "mestartdate": start,
            "meenddate": end,
            "testid": int(data.iloc[2]),
            "medesc": data.iloc[12],
            "meautofinishconditions": 1 if data.iloc[11] == "да" else "0",
            "meautofinishmeasureenddate": 1,
        }
        if not pd.isna(data.iloc[6]):
            d["meattemptlimit"] = int(data.iloc[6])

        path = _signed_api_path(self._base_url, "measures")
        r = self._api.request("POST", path, d)
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (create measure)")
        return r.json()

    def unprotect_file(self, file_data: bytes) -> BytesIO:
        """Без Excel COM: пробуем читать напрямую (как в типичном Mirapolis после снятия защиты вручную)."""
        try:
            pd.read_excel(BytesIO(file_data), engine="openpyxl")
            return BytesIO(file_data)
        except Exception as e:
            raise ValueError(
                "Не удалось прочитать Excel без Excel/COM. "
                "Снимите защиту структуры книги вручную или загрузите незащищённый файл. "
                f"Исходная ошибка: {e}"
            ) from e

    def add_reestr(
        self,
        meid: str,
        mename: Any,
        startdate: str,
        enddate: str,
        manager: Any,
        createdate: str,
        status: str,
    ) -> None:
        wb = load_workbook(self.reestr_path)
        ws = wb.active
        row_num = 2
        cell = ws.cell(row=row_num, column=8).value
        while cell is not None and cell != "":
            row_num += 1
            cell = ws.cell(row=row_num, column=8).value
        ws[f"B{row_num}"] = meid
        ws[f"C{row_num}"] = mename
        ws[f"D{row_num}"] = startdate
        ws[f"E{row_num}"] = enddate
        ws[f"F{row_num}"] = manager
        ws[f"G{row_num}"] = createdate
        ws[f"H{row_num}"] = status
        wb.save(self.reestr_path)

    def install_tests(self, file: BytesIO) -> bool:
        error = False
        data = pd.read_excel(file, engine="openpyxl")
        data = data[data.iloc[:, 1] == "КОРРЕКТНО"]
        if len(data) == 0:
            return True
        for _i, d in data.iterrows():
            measureid = ""
            try:
                groupid = int(d.iloc[4])
                self.check_group(groupid)
                end_cell = d.iloc[8]
                end_dt = (
                    end_cell
                    if isinstance(end_cell, datetime)
                    else pd.Timestamp(end_cell).to_pydatetime()
                )
                if end_dt > self.end_date_deadline:
                    error = True
                    self.add_reestr(
                        measureid,
                        d.iloc[3],
                        _fmt_dm(d.iloc[7]),
                        _fmt_dm(d.iloc[8]),
                        d.iloc[12],
                        datetime.now().strftime("%d.%m.%Y"),
                        "ОШИБКА (Некорректная дата окончания)",
                    )
                    raise ValueError("Некорректная дата окончания мероприятия")
                measure_data = self.create_measure(d)
                measureid = str(measure_data["meid"])
                mid = int(measure_data["meid"])
                self.add_measure_group(mid, groupid)
                if d.iloc[5] == "Саморегистрация":
                    self.add_measure_user_group(mid, self.user_measure_group_id)
                self.add_reestr(
                    measureid,
                    d.iloc[3],
                    _fmt_dm(d.iloc[7]),
                    _fmt_dm(d.iloc[8]),
                    d.iloc[12],
                    datetime.now().strftime("%d.%m.%Y"),
                    "УСПЕШНО",
                )
            except Exception:
                error = True
                try:
                    self.add_reestr(
                        measureid,
                        d.iloc[3],
                        _fmt_dm(d.iloc[7]),
                        _fmt_dm(d.iloc[8]),
                        d.iloc[12],
                        datetime.now().strftime("%d.%m.%Y"),
                        "ОШИБКА",
                    )
                except Exception:
                    logger.exception("add_reestr ОШИБКА")
                continue
        return error

    def session_file_upload(self, session: httpx.Client, filename: Path) -> str:
        with open(filename, "rb") as f:
            r = session.post(
                f"{self._do_url}?doaction=UploadFileAction",
                data={
                    "formname": "entity",
                    "sysfolder": "resources",
                    "name": "e",
                    "customContentType": "text/plain",
                },
                files={
                    "file": (
                        filename.name[:125],
                        f,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        if not r.is_success:
            raise ValueError("Ошибка загрузки файла реестра")
        payload = r.json()
        return str(payload["value"]["fileId"])

    def session_resource_update(self, session: httpx.Client, resourceid: int, fileid: str) -> None:
        r = session.post(
            self._do_url,
            data={
                "doaction": "Save",
                "resourceid": str(resourceid),
                "versioniscurrent": "1",
                "fileid": fileid,
                "savetype": "mediaresourceversionadd",
            },
        )
        if not r.is_success or not r.text:
            raise ValueError("Ошибка обновления версии реестра")
        root = ET.fromstring(r.text)  # nosec B314
        st = root.find(".//status")
        if st is None or (st.text or "") != "OK":
            raise ValueError("Ошибка обновления версии реестра (status)")

    def session_logout(self, _session: httpx.Client) -> None:
        r = self._web.post(self._do_url, data={"doaction": "Logout"})
        if not r.is_success:
            raise ValueError("Ошибка выхода из веб-сессии")

    def check_group(self, groupid: int) -> dict[str, Any]:
        path = _signed_api_path(self._base_url, "measureGroups", str(groupid))
        r = self._api.request("GET", path, {})
        if r.status_code == 404:
            raise ValueError(f"Группа ID={groupid} не существует")
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (check_group)")
        payload = r.json()
        if payload.get("grkind") != "2":
            raise ValueError(f"Группа ID={groupid} не является статической")
        return payload

    def get_resources(self) -> list[dict[str, Any]]:
        path = _signed_api_path(
            self._base_url,
            "mediaUserGroups",
            str(self.user_group_id),
            "childObjects",
        )
        r = self._api.request("GET", path, {})
        if not r.is_success:
            logger.error(self._log_req(r))
            raise ValueError("Ошибка API СДО (get_resources)")
        data = r.json()
        return data if isinstance(data, list) else []

    def run_process_all(self) -> dict[str, Any]:
        resources_processed = 0
        errors: list[str] = []
        person_data = self.get_person_data(self.robot_id)
        login = str(person_data["pilogin"])
        password = str(person_data["pipassword"])
        resources = self.get_resources()
        total = len(resources)
        for idx, resource in enumerate(resources):
            pct = 10 + int(80 * idx / max(total, 1))
            self._progress(pct, f"Ресурс {idx + 1}/{total}…")
            try:
                token = self.auth_login(login, password)
                try:
                    raw = self.get_file_data(str(resource["fileid"]), token)
                finally:
                    self.auth_logout(token)
                buf = self.unprotect_file(raw)
                err = self.install_tests(buf)
                if err:
                    raise ValueError("Файл обработан с ошибкой")
            except Exception as e:
                msg = str(e)
                errors.append(f"resource {resource.get('rid')}: {msg}")
                try:
                    self.add_group(int(resource["rid"]), self.user_group_id_itog)
                    self.remove_group(int(resource["rid"]), self.user_group_id)
                    self.change_resource_name(resource, "ОШИБКА")
                    ensure_web_login(self._web, self._do_url, login, password)
                    try:
                        fid = self.session_file_upload(self._web, self.reestr_path)
                        self.session_resource_update(self._web, self.reestr_resource_id, fid)
                    finally:
                        self.session_logout(self._web)
                except Exception as e2:
                    errors.append(f"resource {resource.get('rid')} после ошибки: {e2}")
                continue
            self.add_group(int(resource["rid"]), self.user_group_id_itog)
            self.remove_group(int(resource["rid"]), self.user_group_id)
            self.change_resource_name(resource, "УСПЕШНО")
            ensure_web_login(self._web, self._do_url, login, password)
            try:
                fid = self.session_file_upload(self._web, self.reestr_path)
                self.session_resource_update(self._web, self.reestr_resource_id, fid)
            finally:
                self.session_logout(self._web)
            resources_processed += 1
        return {
            "resources_total": total,
            "resources_ok": resources_processed,
            "errors": errors[:200],
        }


def run_ucpk_measure_tests(
    api_client: SDOClient,
    base_url: str,
    web_login: str,
    web_password: str,
    verify_tls: bool,
    *,
    reestr_local_path: Path,
    robot_person_id: int,
    user_group_id: int,
    user_group_id_itog: int,
    user_measure_group_id: int,
    reestr_resource_id: int,
    end_date_deadline: datetime,
    progress: ProgressFn | None = None,
) -> dict[str, Any]:
    """
    Вход для Celery: один httpx-клиент с TLS на весь прогон (Do, скачивание файлов).
    """
    from app.core.config import get_settings
    from app.services.httpx_tls import httpx_verify

    do_url = lms_do_url(base_url)
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=120.0, follow_redirects=True) as web_client:
        proc = UcpkMeasureTestProcessor(
            api_client,
            base_url,
            web_client,
            do_url,
            user_group_id=user_group_id,
            user_group_id_itog=user_group_id_itog,
            user_measure_group_id=user_measure_group_id,
            robot_id=robot_person_id,
            reestr_resource_id=reestr_resource_id,
            reestr_path=reestr_local_path,
            end_date_deadline=end_date_deadline,
            progress=progress,
        )
        return proc.run_process_all()
