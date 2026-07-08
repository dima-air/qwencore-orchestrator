"""
@file: upload_courses_browser.py
@description: Сценарий Playwright — перенос Robin «Загрузка курсов в СДО v2» (Интерфейсный RPA).
@dependencies: openpyxl, browser_scenario, upload_courses_browser_flow, sdo_web
@created: 2026-03-25
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from app.scenarios.orchestrator import upload_courses_browser_flow as flow
from app.services.browser_scenario import BrowserScenario
from app.services.sdo_web import lms_do_url

# install_simple* — как install_courses_simple.py (шаблон «Техучеба» / INSTALL); interface_rpa — Doc/«Интерфейсный RPA».
_EXCEL_LAYOUTS: dict[str, dict[str, str]] = {
    "interface_rpa": {
        "gate": "A",
        "package": "C",
        "section": "F",
        "group_measure": "J",
        "date_start": "N",
        "date_end": "O",
        "course_id_out": "Q",
    },
    "install_simple": {
        "gate": "A",
        "package": "D",
        "section": "E",
        "group_measure": "G",
        "date_start": "K",
        "date_end": "L",
        "course_id_out": "N",
    },
    "install_simple_by_filename": {
        "gate": "D",
        "package": "D",
        "section": "E",
        "group_measure": "G",
        "date_start": "K",
        "date_end": "L",
        "course_id_out": "N",
    },
}


def _resolve_package_file(scorm_dir: Path, nazv: str) -> Path | None:
    """Файл в корне каталога или единственный/самый верхний совпадающий по имени (вложенные папки после upload-directory)."""
    direct = scorm_dir / nazv
    if direct.is_file():
        return direct
    base_name = Path(nazv).name
    if not base_name:
        return None
    matches = [p for p in scorm_dir.rglob(base_name) if p.is_file()]
    if not matches:
        return None
    matches.sort(key=lambda p: len(p.relative_to(scorm_dir.resolve()).parts))
    return matches[0]


class _SyncCeleryTaskStub:
    """Заглушка request.id для BrowserScenario.run вне Celery."""

    class _Req:
        id = "upload-courses-browser-sync"

    request = _Req()


def _report_progress(celery_task: Any, pct: int, message: str) -> None:
    if celery_task is None:
        return
    update = getattr(celery_task, "update_state", None)
    if not callable(update):
        return
    try:
        celery_task.update_state(
            state="PROGRESS",
            meta={"pct": max(0, min(100, pct)), "message": message},
        )
    except Exception:
        pass


class UploadCoursesBrowserScenario(BrowserScenario):
    """
    Цикл по Excel (колонки A,C,F,J,N,O,Q) как в Doc/«Загрузка курсов — Интерфейсный RPA».
    Пустая A — строка пропускается; после успеха A очищается, в Q пишется ID курса.
    """

    async def execute(self, page: Any, celery_task: Any, **kwargs: Any) -> dict[str, Any]:
        base_url: str = kwargs["base_url"]
        web_login: str = kwargs["web_login"]
        web_password: str = kwargs["web_password"]
        excel_path_s = kwargs["excel_path"]
        content_root_url: str = kwargs["content_root_url"]
        scorm_dir_s = kwargs["scorm_files_directory"]
        start_row: int = int(kwargs.get("start_row", 2))
        max_rows: int = int(kwargs.get("max_rows", 100))
        layout_key = str(kwargs.get("excel_layout") or "interface_rpa").strip().lower()
        cols = _EXCEL_LAYOUTS.get(layout_key, _EXCEL_LAYOUTS["interface_rpa"])
        sheet_raw = kwargs.get("excel_sheet_name")
        sheet_name: str | None = None
        if sheet_raw is not None and str(sheet_raw).strip():
            sheet_name = str(sheet_raw).strip()

        excel_path = Path(excel_path_s)
        scorm_dir = Path(scorm_dir_s)
        if not scorm_dir.is_dir():
            raise ValueError(f"Каталог SCORM не найден: {scorm_dir}")

        errors: list[dict[str, Any]] = []
        processed = 0
        excel_max_row = 0

        wb, ws, row_indices = flow.iter_excel_rows(
            excel_path,
            start_row=start_row,
            max_rows=max_rows,
            sheet_name=sheet_name,
        )
        excel_max_row = int(ws.max_row or 0)
        n_rows = max(len(row_indices), 1)
        _report_progress(celery_task, 5, "Вход в Mirapolis…")
        do_url = lms_do_url(base_url)
        await flow._login_mirapolis(page, do_url, web_login, web_password)
        _report_progress(celery_task, 10, "Цикл по строкам Excel…")

        c_gate = cols["gate"]
        c_pkg = cols["package"]
        c_sec = cols["section"]
        c_grp = cols["group_measure"]
        c_d1 = cols["date_start"]
        c_d2 = cols["date_end"]
        c_out = cols["course_id_out"]

        for idx, row in enumerate(row_indices):
            pct_row = 10 + int(85 * idx / n_rows)
            _report_progress(
                celery_task,
                pct_row,
                f"Строка {row} ({idx + 1}/{len(row_indices) or 1})",
            )
            gate_val = flow._cell_str(ws, c_gate, row)
            if not gate_val:
                continue
            nazv = flow._cell_str(ws, c_pkg, row)
            kod = flow._cell_str(ws, c_sec, row)
            grp = flow._cell_str(ws, c_grp, row)
            d1 = flow._cell_str(ws, c_d1, row)
            d2 = flow._cell_str(ws, c_d2, row)
            if not nazv:
                errors.append(
                    {"row": row, "error": f"Пустой столбец {c_pkg} (имя файла пакета)"},
                )
                continue
            pkg = _resolve_package_file(scorm_dir, nazv)
            if pkg is None:
                errors.append({"row": row, "error": f"Нет файла пакета «{nazv}» в загруженном каталоге"})
                continue
            if not kod or not grp or not d1 or not d2:
                errors.append(
                    {
                        "row": row,
                        "error": (
                            f"Заполните {c_sec}, {c_grp}, {c_d1}, {c_d2} "
                            "(код раздела, группа мероприятий, даты начала и окончания)"
                        ),
                    },
                )
                continue
            try:
                cid = await flow.run_row_upload_courses_ui(
                    page,
                    content_root_url=content_root_url,
                    scorm_path=pkg,
                    kod_razdela=kod,
                    group_measure=grp,
                    date_start=d1,
                    date_stop=d2,
                )
                flow.apply_row_result(
                    ws,
                    row,
                    cid,
                    gate_col=c_gate,
                    course_id_col=c_out,
                )
                wb.save(excel_path)
                processed += 1
            except Exception as ex:
                err = str(ex)[:500]
                errors.append({"row": row, "error": err})

        _report_progress(celery_task, 98, "Формирование отчёта…")
        ok = processed > 0 and len(errors) == 0
        msg = (
            f"Обработано строк: {processed}. Ошибок: {len(errors)}. "
            "Шаги UI — из «Загрузка курсов в СДО v2.itrobot»; при смене вёрстки СДО правьте XPath в "
            "upload_courses_browser_flow.py."
        )
        return {
            "ok": ok,
            "reference": False,
            "message": msg,
            "excel_max_row": excel_max_row,
            "start_row": start_row,
            "processed": processed,
            "errors": errors[:100],
        }


def run_upload_courses_browser(
    *,
    base_url: str,
    web_login: str,
    web_password: str,
    excel_path: Path,
    content_root_url: str,
    scorm_files_directory: Path,
    start_row: int = 2,
    max_rows: int = 100,
    excel_layout: str = "install_simple",
    excel_sheet_name: str | None = None,
    verify_tls: bool = True,
) -> dict[str, Any]:
    """Синхронная обёртка (asyncio.run). Требуется optional-deps [browser]."""
    scenario = UploadCoursesBrowserScenario(execution_mode="auto", timeout_ms=600_000)
    return asyncio.run(
        scenario.run(
            _SyncCeleryTaskStub(),
            base_url=base_url,
            web_login=web_login,
            web_password=web_password,
            excel_path=str(excel_path),
            content_root_url=content_root_url,
            scorm_files_directory=str(scorm_files_directory),
            start_row=start_row,
            max_rows=max_rows,
            excel_layout=excel_layout,
            excel_sheet_name=excel_sheet_name,
            verify_tls=verify_tls,
        )
    )
