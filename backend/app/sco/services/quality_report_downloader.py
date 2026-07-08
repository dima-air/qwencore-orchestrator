"""
@file: quality_report_downloader.py
@description: Выгрузка CSV отчётов качества и динамики с сервера АИХ ИТ (NTLM).
@dependencies: requests, requests_ntlm, beautifulsoup4
@created: 2025-03-17
"""

from __future__ import annotations

import logging
import re
import time
from datetime import date, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from requests_ntlm import HttpNtlmAuth

from typing import TYPE_CHECKING

from app.core.config import get_settings
from app.sco.services.aihit_credentials import resolve_aihit_credentials
from app.sco.services.report_downloader import ReportDownloadError, _extract_form_data, _safe_string
from app.sco.services.settings_loader import (
    get_dynamics_report_cts,
    get_dynamics_report_path,
    get_dynamics_report_poligon,
    get_quality_report_path,
    get_rg_dashboard_poligon,
    get_rg_dashboard_request_type,
    get_timeliness_report_path,
    get_timeliness_report_sots,
)
from app.sco.utils.debug_log import dbg

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[3]


EXPORT_FORMAT = "CSV"
TIMEOUT = 60
MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 5
MAX_RETRY_DELAY = 60


def _period_clamped_to_week(
    week_start: date,
    sync_start: date | None,
    sync_end: date | None,
) -> tuple[date, date]:
    """
    Пересечение календарной недели [week_start .. week_start+6] с интервалом синхронизации.
    Если sync_* не заданы — полная неделя. Если пересечение пустое — полная неделя + warning.
    """
    week_end = week_start + timedelta(days=6)
    if sync_start is None and sync_end is None:
        return week_start, week_end
    ss = sync_start if sync_start is not None else week_start
    se = sync_end if sync_end is not None else week_end
    ps = max(week_start, ss)
    pe = min(week_end, se)
    if ps > pe:
        logger.warning(
            "Период синка [%s .. %s] не пересекается с неделей %s..%s — выгрузка за полную неделю",
            ss, se, week_start, week_end,
        )
        return week_start, week_end
    return ps, pe


def _quality_cache_dir() -> Path:
    p = Path(get_settings().sco_quality_cache_dir)
    if not p.is_absolute():
        p = (_BACKEND_DIR / p).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def clear_quality_cache(year: int | None = None) -> int:
    """
    Удаляет CSV-файлы из Doc/quality_cache/.
    year: если задан — только за этот год; иначе — все.
    Возвращает количество удалённых файлов.
    """
    cache_dir = _quality_cache_dir()
    if not cache_dir.exists():
        return 0
    deleted = 0
    for subdir in ("quality", "dynamics", "timeliness"):
        base = cache_dir / subdir
        if not base.exists():
            continue
        if year is not None:
            year_dir = base / str(year)
            if year_dir.exists():
                for f in year_dir.glob("*.csv"):
                    try:
                        f.unlink()
                        deleted += 1
                    except OSError as e:
                        logger.warning("Не удалось удалить %s: %s", f, e)
        else:
            for f in base.rglob("*.csv"):
                try:
                    f.unlink()
                    deleted += 1
                except OSError as e:
                    logger.warning("Не удалось удалить %s: %s", f, e)
    if deleted:
        logger.info("Кэш качества: удалено %d файлов", deleted)
    return deleted


# Алиасы подписей параметров на форме SSRS (отчёт «Дашборд с выбором РГ» и др.)
_PARAM_LABEL_ALIASES: dict[str, list[str]] = {
    "Фактическое завершение с": ["Фактическое завершение с", "Фактическое завершение", "Дата с"],
    "по": ["по"],
    "РГ": ["РГ", "Рабочая группа", "Рабочие группы"],
    "Тип обращения": ["Тип обращения"],
    "Детализация": ["Детализация"],
}


def _resolve_param_value(form, param: str, value: list, d: dict) -> bool:
    """
    Заполняет параметр формы. Возвращает True если параметр найден и установлен.
    Не бросает исключение при отсутствии параметра (отчёт может не иметь его).
    """
    labels = form.find_all("label")
    aliases = _PARAM_LABEL_ALIASES.get(param, [param])
    elem_id = ""
    for lab in labels:
        t = _safe_string(lab.string) if lab.string else _safe_string(lab.get_text())
        if not t:
            continue
        for alias in aliases:
            if t == alias or (len(alias) > 4 and alias in t):
                if lab.get("for"):
                    elem_id = lab["for"].replace("_", "$")
                break
        if elem_id:
            break
    if not elem_id:
        logger.debug("Параметр '%s' не найден в форме, пропуск", param)
        return False

    if "ddValue" in elem_id:
        sel = form.find("select", {"name": elem_id})
        if sel:
            options = sel.find_all("option")
            opt_val = ""
            want = value[0].strip()
            for opt in options:
                s = _safe_string(opt.string) if opt.string else ""
                if s == want:
                    opt_val = opt.get("value", "")
                    break
            if not opt_val and want:
                for opt in options:
                    s = _safe_string(opt.string) if opt.string else ""
                    if want in s or s in want:
                        opt_val = opt.get("value", "")
                        logger.info("Параметр '%s': '%s' → '%s' (частичное совпадение)", param, want, s)
                        break
            if not opt_val:
                logger.warning("Значение '%s' не найдено для параметра '%s'", value[0], param)
                return False
            d[elem_id] = opt_val
            return True

    # SSRS: div с вариантами — id заканчивается на _divDropDown; поле значения — txtValue или ddValue
    _e = elem_id.replace("$", "_")
    if "txtValue" in elem_id:
        div_dom_id = _e.replace("txtValue", "divDropDown")
    elif "ddValue" in elem_id:
        div_dom_id = _e.replace("ddValue", "divDropDown")
    else:
        div_dom_id = _e.replace("txtValue", "divDropDown")

    div = form.find("div", {"id": div_dom_id})
    if div:
        table = div.find("table")
        roots = [table] if table else []
        roots.append(div)
        values: list[str] = []
        seen: set[str] = set()
        for root in roots:
            if not root:
                continue
            for lbl in root.find_all("label"):
                fid = lbl.get("for")
                if not fid:
                    continue
                inp = form.find("input", {"id": fid}) or root.find("input", {"id": fid})
                if not inp:
                    continue
                onclick = str(inp.get("onclick", ""))
                if "SelectAll" in onclick:
                    continue
                text = _safe_string(lbl.get_text())
                if text and text not in seen:
                    seen.add(text)
                    values.append(text)

        # Пустой список ЗО на форме ЕСПП (разметка без label/input) — не трогаем, сервер даёт дефолт
        if param == "ЗО инициатора/ИВЦ/ЦТС" and not values:
            logger.warning(
                "Список «ЗО инициатора/ИВЦ/ЦТС» пуст, параметр пропущен (дефолт отчёта)"
            )
            return True

        def _norm_label(x: str) -> str:
            return _safe_string(x).casefold()

        indexes = []
        for v in value:
            v = v.strip()
            found: int | None = None
            vn = _norm_label(v)
            for i, s in enumerate(values):
                if _norm_label(s) == vn:
                    found = i
                    break
            if found is None:
                for i, s in enumerate(values):
                    sn = _norm_label(s)
                    # только если подпись длиннее запроса (напр. «ПИК» в «ЦТС ПИК»), не наоборот
                    if vn in sn and len(sn) > len(vn):
                        found = i
                        logger.info("Параметр '%s': '%s' → '%s' (вхождение в подпись)", param, v, s)
                        break
            if found is not None:
                indexes.append(str(found))
            else:
                logger.warning("Значение '%s' не найдено в списке для '%s'", v, param)

        # СОТС: в форме часто нет «СЦО», но есть «ПИК» (как в логе ec62be)
        if not indexes and param == "по услугам СОТС" and values:
            for alt in ("ПИК", "СЦО"):
                if alt in values:
                    indexes.append(str(values.index(alt)))
                    logger.info("Фолбэк параметра '%s': запрошено %s → выбрано «%s»", param, value, alt)
                    break

        # ЗО: ЦПИК часто отсутствует в списке, ПИК — есть
        if not indexes and param == "ЗО инициатора/ИВЦ/ЦТС" and values:
            for alt in ("ПИК", "ЦПИК"):
                for i, s in enumerate(values):
                    if s == alt or alt in s:
                        indexes.append(str(i))
                        logger.info("Фолбэк параметра '%s': запрошено %s → выбрано «%s»", param, value, s)
                        break
                if indexes:
                    break
        if indexes:
            if "txtValue" in elem_id:
                hid_id = elem_id.replace("txtValue", "divDropDown$ctl01$HiddenIndices")
            elif "ddValue" in elem_id:
                hid_id = elem_id.replace("ddValue", "divDropDown$ctl01$HiddenIndices")
            else:
                hid_id = elem_id.replace("txtValue", "divDropDown$ctl01$HiddenIndices")
            d[hid_id] = ",".join(indexes)
            return True
        return False
    d[elem_id] = value[0] if value else ""
    return True


def _discover_rg_sco_options(form, param_label: str = "РГ") -> list[str]:
    """
    Извлекает из формы отчёта все варианты РГ, начинающиеся с «СЦО-».
    Возвращает список подписей для передачи в _resolve_param_value.
    """
    labels = form.find_all("label")
    aliases = _PARAM_LABEL_ALIASES.get(param_label, [param_label])
    elem_id = ""
    for lab in labels:
        t = _safe_string(lab.string) if lab.string else _safe_string(lab.get_text())
        if not t:
            continue
        for alias in aliases:
            if t == alias or (len(alias) > 4 and alias in t):
                if lab.get("for"):
                    elem_id = lab["for"].replace("_", "$")
                break
        if elem_id:
            break
    if not elem_id:
        return []

    _e = elem_id.replace("$", "_")
    div_dom_id = _e.replace("txtValue", "divDropDown").replace("ddValue", "divDropDown")
    div = form.find("div", {"id": div_dom_id})
    if not div:
        div = form.find("div", {"id": lambda x: x and "divDropDown" in str(x) and "рг" in str(x).lower()})
    if not div:
        return []

    table = div.find("table")
    roots = [table] if table else []
    roots.append(div)
    values: list[str] = []
    seen: set[str] = set()
    for root in roots:
        if not root:
            continue
        for lbl in root.find_all("label"):
            fid = lbl.get("for")
            if not fid:
                continue
            inp = form.find("input", {"id": fid}) or root.find("input", {"id": fid})
            if not inp:
                continue
            if "SelectAll" in str(inp.get("onclick", "")):
                continue
            text = _safe_string(lbl.get_text())
            if text and text not in seen:
                seen.add(text)
                values.append(text)

    sco = [v for v in values if v.strip().upper().startswith("СЦО-")]
    if not sco:
        sco = [v for v in values if "СЦО" in v.upper()]
    if not sco and values:
        logger.warning("РГ: ни одна группа СЦО-* не найдена, доступно: %s", values[:20])
    return sco


class QualityReportDownloader:
    """Выгрузка CSV отчётов качества с сервера АИХ ИТ (SSRS, NTLM)."""

    def __init__(self, db: Session | None = None) -> None:
        host, user, password, verify_tls = resolve_aihit_credentials(db)
        self.host = host.rstrip("/")
        self.user = user
        self.password = password
        self.verify_tls = verify_tls
        self.url = f"{self.host}/Reports/Pages/Report.aspx"

    def _session(self) -> requests.Session:
        s = requests.Session()
        s.auth = HttpNtlmAuth(self.user, self.password)
        s.headers["Accept-Language"] = "ru-RU,ru;q=0.9"
        s.verify = self.verify_tls
        return s

    def _get_quality_params(self, period_start: date, period_end: date) -> dict:
        """Параметры для отчёта «Уровень качества и лояльности» (legacy)."""
        from app.sco.services.settings_loader import (
            get_quality_report_breakdown,
            get_quality_report_detail,
            get_quality_report_zhic,
        )
        breakdown = get_quality_report_breakdown()
        zhic = get_quality_report_zhic()
        detail = get_quality_report_detail()
        params: dict = {
            "Дата с": [period_start.strftime("%d.%m.%Y")],
            "по": [period_end.strftime("%d.%m.%Y") + " 23:59:59"],
        }
        if breakdown:
            params["В разрезе"] = [breakdown]
        if zhic:
            params["ЗО инициатора/ИВЦ/ЦТС"] = [zhic]
        if detail:
            params["Детализация"] = [detail]
        return params

    def _get_rg_dashboard_params(self, period_start: date, period_end: date) -> dict:
        """Параметры для отчёта «Дашборд с выбором РГ».
        РГ заполняется динамически через __discover_RG__ в _download_report.
        """
        poligon = get_rg_dashboard_poligon()
        request_type = get_rg_dashboard_request_type()
        params: dict = {
            "Фактическое завершение с": [period_start.strftime("%d.%m.%Y")],
            "по": [period_end.strftime("%d.%m.%Y") + " 23:59:59"],
            "ЦТС": ["ПИК"],
            "__discover_RG__": "РГ",
            "Тип обращения": [request_type],
            "ВП": ["с ВП", "без ВП"],
            "ОСК": ["с ОСК", "без ОСК"],
            "ЦС": ["ЦС", "не ЦС"],
            "Детализация": ["Да"],
        }
        if poligon:
            params["Полигон инициатора"] = poligon
        return params

    def _get_timeliness_params(self, period_start: date, period_end: date) -> dict:
        """Параметры для отчёта «Своевременность» (группы СЦО)."""
        sots = get_timeliness_report_sots()
        return {
            "Дата с": [period_start.strftime("%d.%m.%Y")],
            "по": [period_end.strftime("%d.%m.%Y") + " 23:59:59"],
            "по услугам СОТС": [sots] if sots else [],
            "Группировка строк": ["РГ"],
        }

    def _get_dynamics_params(self, period_start: date, period_end: date) -> dict:
        """Параметры для отчёта «Динамика обращений_ОЦТС»."""
        poligon = get_dynamics_report_poligon()
        cts = get_dynamics_report_cts()
        params: dict = {
            "Период с": [period_start.strftime("%d.%m.%Y")],
            "по": [period_end.strftime("%d.%m.%Y") + " 23:59:59"],
            "ЦТС": [cts],
            "Активность РГ": ["Активные", "Неактивные"],
            "Тип обращения": ["АСОЗ", "не АСОЗ"],
            "ВП": ["с ВП", "без ВП"],
            "ОСК": ["с ОСК", "без ОСК"],
            "ЦС": ["Не ЦС"],
            "Тип ЦС": ["Не ЦС"],
        }
        if poligon:
            params["Полигон инициатора"] = poligon
        return params

    def _download_report(
        self,
        report_path: str,
        params: dict,
        cache_path: Path,
    ) -> tuple[Path | None, str | None]:
        """
        Выгружает CSV отчёта с заданными параметрами.
        Возвращает (Path к файлу, None) при успехе или (None, сообщение об ошибке) при неудаче.
        """
        if not self.user or not self.password:
            msg = "REPORT_USER/REPORT_PASSWORD не заданы"
            logger.warning("%s, пропуск", msg)
            return (None, msg)

        if cache_path.exists() and cache_path.stat().st_size > 100:
            logger.info("Кэш: %s уже существует, пропуск", cache_path.name)
            return (cache_path, None)

        request_params = {"ItemPath": report_path}
        delay = INITIAL_RETRY_DELAY
        last_error: str | None = None

        for attempt in range(MAX_RETRIES + 1):
            step = "init"
            try:
                dbg(
                    "quality_download attempt",
                    {"path": report_path[:50], "attempt": attempt + 1},
                    "H1",
                    location="quality_report_downloader.py",
                )
                with self._session() as session:
                    step = "GET report page"
                    resp = session.get(self.url, params=request_params, timeout=TIMEOUT)
                    resp.raise_for_status()
                    soup = BeautifulSoup(resp.text, "html.parser")
                    form = soup.find("form")
                    if not form:
                        raise ReportDownloadError("Форма отчёта не найдена")

                    form_data = _extract_form_data(form)

                    if "__discover_RG__" in params:
                        target = params.pop("__discover_RG__")
                        rg_options = _discover_rg_sco_options(form, param_label=target)
                        params[target] = rg_options
                        logger.info("РГ: выбрано %d групп СЦО-*", len(rg_options))

                    for param, value in params.items():
                        resolved_ok = False
                        if value:
                            resolved_ok = _resolve_param_value(form, param, value, form_data)
                        step = f"POST param '{param}'"
                        resp = session.post(
                            self.url, params=request_params, data=form_data, timeout=TIMEOUT
                        )
                        resp.raise_for_status()
                        soup = BeautifulSoup(resp.text, "html.parser")
                        form = soup.find("form")
                        if not form:
                            raise ReportDownloadError("Форма потеряна после POST")
                        form_data = _extract_form_data(form)

                    form_data["ctl04"] = "ctl04|ctl32$ctl04$ctl00"
                    form_data["__ASYNCPOST"] = "true"
                    step = "POST async export"
                    resp = session.post(
                        self.url,
                        params=request_params,
                        data=form_data,
                        headers={"Accept-Language": "ru-RU,ru"},
                        timeout=TIMEOUT,
                    )
                    resp.raise_for_status()

                    m = re.search(r'"ExportUrlBase":"(.+?)"', resp.text)
                    if not m:
                        raise ReportDownloadError("ExportUrlBase не найден в ответе")

                    export_url = self.host + m.group(1) + EXPORT_FORMAT
                    step = "GET CSV"
                    csv_resp = session.get(export_url, timeout=TIMEOUT)
                    csv_resp.raise_for_status()

                    if len(csv_resp.content) < 100:
                        raise ReportDownloadError("Пустой или некорректный CSV")

                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    cache_path.write_bytes(csv_resp.content)
                    logger.info("Выгружен %s", cache_path.name)
                    return (cache_path, None)

            except requests.exceptions.RequestException as e:
                last_error = str(e)
                logger.warning(
                    "Ошибка выгрузки (попытка %d/%d): %s",
                    attempt + 1, MAX_RETRIES + 1, e,
                )
            except (ReportDownloadError, ValueError, KeyError) as e:
                last_error = str(e)
                logger.warning(
                    "Ошибка выгрузки %s (попытка %d/%d)",
                    e, attempt + 1, MAX_RETRIES + 1,
                )
            except Exception as e:
                last_error = str(e)
                logger.exception("Неожиданная ошибка при выгрузке")

            if attempt < MAX_RETRIES:
                logger.info("Ожидание %ds перед повторной попыткой...", delay)
                time.sleep(delay)
                delay = min(delay * 2, MAX_RETRY_DELAY)

        logger.error("Не удалось выгрузить после %d попыток: %s", MAX_RETRIES + 1, last_error)
        return (None, last_error or "Неизвестная ошибка")

    def download_rg_dashboard_week(
        self,
        week_start: date,
        *,
        sync_start: date | None = None,
        sync_end: date | None = None,
    ) -> tuple[Path | None, str | None]:
        """
        Выгружает CSV отчёта «Дашборд с выбором РГ» за интервал внутри недели.
        РГ — все группы СЦО-* (выбираются динамически из формы).
        """
        report_path = get_quality_report_path()
        if not report_path:
            msg = "quality_report_path не задан в настройках"
            logger.error(msg)
            return (None, msg)

        ps, pe = _period_clamped_to_week(week_start, sync_start, sync_end)

        year = week_start.year
        week_num = week_start.isocalendar()[1]
        cache_dir = _quality_cache_dir() / "quality" / str(year)
        cache_path = cache_dir / f"W{week_num:02d}_{ps:%Y%m%d}_{pe:%Y%m%d}.csv"

        params = self._get_rg_dashboard_params(ps, pe)
        return self._download_report(report_path, params, cache_path)

    def download_quality_week(
        self,
        week_start: date,
        *,
        sync_start: date | None = None,
        sync_end: date | None = None,
    ) -> tuple[Path | None, str | None]:
        """Алиас: выгрузка «Дашборд с выбором РГ» (замена «Уровень качества и лояльности»)."""
        return self.download_rg_dashboard_week(
            week_start, sync_start=sync_start, sync_end=sync_end
        )

    def download_dynamics_week(
        self,
        week_start: date,
        *,
        sync_start: date | None = None,
        sync_end: date | None = None,
    ) -> tuple[Path | None, str | None]:
        """
        Выгружает CSV отчёта «Динамика обращений» за интервал внутри недели.
        """
        report_path = get_dynamics_report_path()
        if not report_path:
            msg = "dynamics_report_path не задан в настройках"
            logger.error(msg)
            return (None, msg)

        ps, pe = _period_clamped_to_week(week_start, sync_start, sync_end)
        year = week_start.year
        week_num = week_start.isocalendar()[1]
        cache_dir = _quality_cache_dir() / "dynamics" / str(year)
        cache_path = cache_dir / f"W{week_num:02d}_{ps:%Y%m%d}_{pe:%Y%m%d}.csv"

        params = self._get_dynamics_params(ps, pe)
        return self._download_report(report_path, params, cache_path)

    def download_timeliness_week(
        self,
        week_start: date,
        *,
        sync_start: date | None = None,
        sync_end: date | None = None,
    ) -> tuple[Path | None, str | None]:
        """
        Выгружает CSV отчёта «Своевременность» за интервал внутри недели.
        """
        report_path = get_timeliness_report_path()
        if not report_path:
            msg = "timeliness_report_path не задан в настройках"
            logger.error(msg)
            return (None, msg)

        ps, pe = _period_clamped_to_week(week_start, sync_start, sync_end)
        year = week_start.year
        week_num = week_start.isocalendar()[1]
        cache_dir = _quality_cache_dir() / "timeliness" / str(year)
        cache_path = cache_dir / f"W{week_num:02d}_{ps:%Y%m%d}_{pe:%Y%m%d}.csv"

        params = self._get_timeliness_params(ps, pe)
        return self._download_report(report_path, params, cache_path)
