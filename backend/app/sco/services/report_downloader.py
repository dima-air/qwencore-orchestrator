"""
@file: report_downloader.py
@description: Выгрузка CSV отчётов с сервера АИХ ИТ (SSRS, NTLM).
@dependencies: requests, requests_ntlm, beautifulsoup4
@created: 2025-03-17
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import requests
from bs4 import BeautifulSoup
from requests_ntlm import HttpNtlmAuth

from app.core.config import get_settings
from app.sco.services.aihit_credentials import resolve_aihit_credentials
from app.sco.services.settings_loader import (
    get_filter_report_cts,
    get_filter_report_path,
    get_filter_report_rakurs,
    get_filter_report_request_types,
    get_filter_zhed_list,
)
from app.sco.utils.debug_log import dbg

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parents[3]

logger = logging.getLogger(__name__)


def _dbg(msg: str, data: dict | None = None, hypothesis: str = "") -> None:
    dbg(msg, data, hypothesis, location="report_downloader.py")


EXPORT_FORMAT = "CSV"
TIMEOUT = 60
MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 5
MAX_RETRY_DELAY = 60
CONSECUTIVE_FAIL_PAUSE = 30


def _csv_cache_dir() -> Path:
    p = Path(get_settings().sco_csv_cache_dir)
    if not p.is_absolute():
        p = (_BACKEND_DIR / p).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _extract_form_data(form) -> dict:
    d = {}
    for e in form.find_all(["input", "select"], {"name": True}):
        if e.get("type") in ("image", "checkbox"):
            continue
        d[e["name"]] = e.get("value", "")
    return d


def _safe_string(s) -> str:
    if s is None:
        return ""
    t = str(s).strip()
    return t.replace("\u00a0", " ")


class ReportDownloadError(Exception):
    pass


class ReportDownloader:
    """Выгрузка CSV с сервера отчётов АИХ ИТ (NTLM)."""

    def __init__(self, db: Session | None = None) -> None:
        host, user, password, verify_tls = resolve_aihit_credentials(db)
        self.host = host.rstrip("/")
        self.user = user
        self.password = password
        self.verify_tls = verify_tls
        self.url = f"{self.host}/Reports/Pages/Report.aspx"
        self.params = {"ItemPath": get_filter_report_path()}

    def _session(self) -> requests.Session:
        s = requests.Session()
        s.auth = HttpNtlmAuth(self.user, self.password)
        s.headers["Accept-Language"] = "ru-RU,ru;q=0.9"
        s.verify = self.verify_tls
        return s

    def _get_report_params(self, d: date) -> dict:
        next_d = d + timedelta(days=1)
        return {
            "Тип периода": ["Произвольный период"],
            "Дата": ["не учитывается"],
            "с": [d.strftime("%d.%m.%Y")],
            "по": [next_d.strftime("%d.%m.%Y")],
            "Расчет ЦС": ["пропорционально трудозатратам"],
            "Ракурс": [get_filter_report_rakurs()],
            "ЦТС": [get_filter_report_cts()],
            "направление РГ": ["Не учитывается"],
            "РГ": ["Не учитывается"],
            "Тип обращения": get_filter_report_request_types(),
            "ЖД": get_filter_zhed_list(),
            "Услуга": ["__ALL__"],
        }

    def _resolve_param_value(self, form, param: str, value: list, d: dict) -> None:
        labels = form.find_all("label")
        elem_id = ""
        for lab in labels:
            if not lab.string:
                continue
            if _safe_string(lab.string) == param:
                if lab.get("for"):
                    elem_id = lab["for"].replace("_", "$")
                break
        if not elem_id:
            raise ReportDownloadError(f'Не найден ключ "{param}"')

        if "ddValue" in elem_id:
            sel = form.find("select", {"name": elem_id})
            if sel:
                options = sel.find_all("option")
                opt_val = ""
                for opt in options:
                    if opt.string and _safe_string(opt.string) == value[0]:
                        opt_val = opt.get("value", "")
                        break
                if not opt_val:
                    raise ReportDownloadError(
                        f'Не найдено значение "{value[0]}" для ключа "{param}"'
                    )
                d[elem_id] = opt_val
                return

        div = form.find("div", {"id": elem_id.replace("$", "_").replace("txtValue", "divDropDown")})
        if div:
            table = div.find("table")
            if not table:
                raise ReportDownloadError(
                    f'Таблица не найдена в div для параметра "{param}"'
                )
            values = []
            for lbl in table.find_all("label"):
                fid = lbl.get("for")
                if not fid:
                    continue
                inp = table.find("input", {"id": fid})
                if not inp:
                    continue
                onclick = str(inp.get("onclick", ""))
                if "SelectAll" in onclick:
                    continue
                if lbl.string:
                    values.append(_safe_string(lbl.string))
            if param == "Услуга" and (not value or value == ["__ALL__"]):
                value = values
            indexes = []
            skipped = []
            for v in value:
                try:
                    idx = values.index(v)
                    indexes.append(str(idx))
                except ValueError:
                    skipped.append(v)
            if skipped:
                logger.warning(
                    "Пропущены значения (не найдены в списке) для '%s': %s",
                    param, skipped,
                )
            if indexes:
                hid_id = elem_id.replace("txtValue", "divDropDown$ctl01$HiddenIndices")
                d[hid_id] = ",".join(indexes)
        else:
            d[elem_id] = value[0] if value else ""

    def download_day(self, d: date) -> Path | None:
        """
        Выгружает CSV за один день с экспоненциальным backoff.
        Возвращает Path к файлу или None при неудаче.
        """
        if not self.user or not self.password:
            logger.warning("REPORT_USER/REPORT_PASSWORD не заданы, пропуск")
            return None

        report_params = self._get_report_params(d)
        cache_dir = _csv_cache_dir() / str(d.year)
        cache_dir.mkdir(parents=True, exist_ok=True)
        out_path = cache_dir / f"{d.strftime('%d.%m.%Y')}.csv"

        if out_path.exists() and out_path.stat().st_size > 100:
            logger.info("Кэш: %s уже существует, пропуск загрузки", out_path.name)
            return out_path

        delay = INITIAL_RETRY_DELAY
        last_error = None

        for attempt in range(MAX_RETRIES + 1):
            step = "init"
            try:
                _dbg(f"download_day attempt", {"date": str(d), "attempt": attempt + 1}, "H1")
                with self._session() as session:
                    step = "GET report page"
                    resp = session.get(self.url, params=self.params, timeout=TIMEOUT)
                    if resp.status_code >= 400:
                        _dbg("download_day HTTP error", {
                            "step": step, "date": str(d), "status": resp.status_code,
                            "body_preview": resp.text[:2000] if resp.text else "",
                        }, "H2")
                    resp.raise_for_status()
                    soup = BeautifulSoup(resp.text, "html.parser")
                    form = soup.find("form")
                    if not form:
                        raise ReportDownloadError("Форма отчёта не найдена")

                    form_data = _extract_form_data(form)

                    for param, value in report_params.items():
                        self._resolve_param_value(form, param, value, form_data)
                        step = f"POST param '{param}'"
                        resp = session.post(
                            self.url, params=self.params, data=form_data, timeout=TIMEOUT
                        )
                        if resp.status_code >= 400:
                            _dbg("download_day HTTP error", {
                                "step": step, "date": str(d), "status": resp.status_code,
                                "body_preview": resp.text[:2000] if resp.text else "",
                            }, "H2")
                        resp.raise_for_status()
                        soup = BeautifulSoup(resp.text, "html.parser")
                        form = soup.find("form")
                        if not form:
                            raise ReportDownloadError("Форма потеряна после POST")
                        form_data = _extract_form_data(form)

                    form_data["ctl04"] = "ctl04|ctl32$ctl04$ctl00"
                    form_data["__ASYNCPOST"] = True  # как в оригинале download_otchet_cs.py
                    step = "POST async export"
                    resp = session.post(
                        self.url,
                        params=self.params,
                        data=form_data,
                        headers={"Accept-Language": "ru-RU,ru"},
                        timeout=TIMEOUT,
                    )
                    if resp.status_code >= 400:
                        _dbg("download_day HTTP error", {
                            "step": step, "date": str(d), "status": resp.status_code,
                            "body_preview": resp.text[:2000] if resp.text else "",
                        }, "H2")
                    resp.raise_for_status()

                    m = re.search(r'"ExportUrlBase":"(.+?)"', resp.text)
                    if not m:
                        raise ReportDownloadError("ExportUrlBase не найден в ответе")

                    export_url = self.host + m.group(1) + EXPORT_FORMAT
                    step = "GET CSV"
                    csv_resp = session.get(export_url, timeout=TIMEOUT)
                    if csv_resp.status_code >= 400:
                        preview = csv_resp.text[:500] if getattr(csv_resp, "text", None) else str(csv_resp.content[:200])
                        _dbg("download_day HTTP error", {
                            "step": step, "date": str(d), "status": csv_resp.status_code,
                            "body_preview": preview,
                        }, "H2")
                    csv_resp.raise_for_status()

                    if len(csv_resp.content) < 100:
                        raise ReportDownloadError("Пустой или некорректный CSV")

                    out_path.write_bytes(csv_resp.content)
                    logger.info("Выгружен %s", out_path.name)
                    _dbg(f"download_day OK", {"date": str(d), "size": len(csv_resp.content)}, "H1")
                    return out_path

            except requests.exceptions.ConnectionError as e:
                last_error = e
                logger.warning("Сервер недоступен: %s (попытка %d/%d)", e, attempt + 1, MAX_RETRIES + 1)
                _dbg("download_day ConnectionError", {"date": str(d), "attempt": attempt + 1, "error": str(e)[:200]}, "H2")
            except requests.exceptions.Timeout as e:
                last_error = e
                logger.warning("Таймаут %s (попытка %d/%d)", d, attempt + 1, MAX_RETRIES + 1)
            except requests.exceptions.HTTPError as e:
                last_error = e
                status_code = e.response.status_code if e.response is not None else 0
                body_preview = ""
                if e.response is not None and hasattr(e.response, "text") and e.response.text:
                    body_preview = e.response.text[:2000]
                logger.warning(
                    "HTTP %s на шаге '%s' для %s (попытка %d/%d)",
                    status_code, step, d, attempt + 1, MAX_RETRIES + 1,
                )
                _dbg("download_day HTTPError", {
                    "date": str(d), "status": status_code, "step": step,
                    "attempt": attempt + 1, "body_preview": body_preview[:2000] if body_preview else "",
                }, "H2")
                if status_code in (500, 502, 503):
                    delay = min(delay * 2, MAX_RETRY_DELAY)
            except (ReportDownloadError, ValueError, KeyError) as e:
                last_error = e
                logger.warning("Ошибка выгрузки %s: %s (попытка %d/%d)", d, e, attempt + 1, MAX_RETRIES + 1)
            except Exception as e:
                last_error = e
                logger.exception("Неожиданная ошибка при выгрузке %s", d)

            if attempt < MAX_RETRIES:
                logger.info("Ожидание %ds перед повторной попыткой...", delay)
                time.sleep(delay)
                delay = min(delay * 2, MAX_RETRY_DELAY)

        logger.error("Не удалось выгрузить %s после %d попыток: %s", d, MAX_RETRIES + 1, last_error)
        _dbg("download_day FAILED", {"date": str(d), "error": str(last_error)[:200]}, "H2")
        return None

    def download_day_by_day(
        self,
        start: date,
        end: date,
        on_progress: Callable[[date, bool, int, int], None] | None = None,
        skip_weekends: bool = False,
    ) -> tuple[list[Path], list[date], list[str]]:
        """
        Скачивает CSV день за днём. По умолчанию все календарные дни (режим 7×24);
        skip_weekends=True — только пн–пт.
        on_progress(day, success, done, total) вызывается после каждого дня.
        При 5+ последовательных ошибках — пауза и пометка оставшихся дней как failed.
        """
        workdays: list[date] = []
        current = start
        while current <= end:
            if not skip_weekends or current.weekday() < 5:
                workdays.append(current)
            current += timedelta(days=1)

        total = len(workdays)
        paths: list[Path] = []
        failed: list[date] = []
        errors: list[str] = []
        consecutive_fails = 0
        MAX_CONSECUTIVE = 5

        for idx, day in enumerate(workdays):
            if consecutive_fails >= MAX_CONSECUTIVE:
                remaining = workdays[idx:]
                failed.extend(remaining)
                errors.append(
                    f"ЕСПП перегружен: {consecutive_fails} ошибок подряд, "
                    f"отложено {len(remaining)} дн. для дозагрузки"
                )
                logger.warning(
                    "ЕСПП перегружен: %d ошибок подряд, откладываем %d дней",
                    consecutive_fails, len(remaining)
                )
                _dbg("consecutive_fail_threshold", {
                    "consecutive": consecutive_fails,
                    "remaining": len(remaining),
                    "first_remaining": str(remaining[0]) if remaining else None,
                }, "H2")
                if on_progress:
                    on_progress(day, False, total, total)
                break

            result = self.download_day(day)
            if result:
                paths.append(result)
                consecutive_fails = 0
            else:
                failed.append(day)
                errors.append(f"{day}: не удалось загрузить")
                consecutive_fails += 1
                if consecutive_fails >= 3:
                    logger.info(
                        "Пауза %ds после %d ошибок подряд",
                        CONSECUTIVE_FAIL_PAUSE, consecutive_fails
                    )
                    time.sleep(CONSECUTIVE_FAIL_PAUSE)

            if on_progress:
                on_progress(day, result is not None, idx + 1, total)

        return paths, failed, errors
