"""
@file: scenario_upload_courses_browser.py
@description: Фоновый Playwright-сценарий «Загрузка курсов в СДО» с прогрессом в result backend.
@dependencies: celery, upload_courses_browser, scenario_audit, scenarios_helpers
@created: 2026-03-27
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from app.api.scenarios_helpers import (
    resolve_course_assets_directory,
    stored_directory_bundle_path,
    stored_excel_path,
)
from app.celery_app import celery_app
from app.db.session import SessionLocal
from app.models.sdo_connection import SdoConnection
from app.scenarios.orchestrator.upload_courses_browser import UploadCoursesBrowserScenario
from app.services.encryption import decrypt_secret
from app.services.orchestrator_celery_retry import raise_orchestrator_retry_if_transient
from app.services.scenario_audit import finish_celery_scenario_run, mark_celery_scenario_running

_UPLOAD_BROWSER_SLUG = "upload-courses-browser"


@celery_app.task(
    bind=True,
    name="app.tasks.scenario_upload_courses_browser.upload_courses_browser_task",
    max_retries=20,
)
def upload_courses_browser_task(
    self,
    sdo_connection_id: str,
    excel_stored_file_id: str,
    content_root_url: str,
    start_row: int,
    max_rows: int,
    excel_layout: str,
    excel_sheet_name: str,
    scenario_run_id: str | None,
    scorm_files_directory: str = "",
    scorm_directory_bundle_id: str | None = None,
    web_login_override: str | None = None,
    web_password_override: str | None = None,
) -> dict[str, Any]:
    result_holder: dict[str, Any] | None = None
    err_text: str | None = None
    try:
        db = SessionLocal()
        try:
            excel_path = stored_excel_path(db, UUID(excel_stored_file_id))
            conn = db.query(SdoConnection).filter(SdoConnection.id == UUID(sdo_connection_id)).first()
            if not conn or not conn.is_active:
                result_holder = {
                    "ok": False,
                    "reference": False,
                    "message": "Подключение не найдено или выключено",
                    "excel_max_row": 0,
                    "start_row": start_row,
                    "processed": 0,
                    "errors": [{"error": "Подключение не найдено или выключено"}],
                }
                return result_holder
            if web_login_override and web_password_override:
                login = web_login_override
                password = web_password_override
            elif conn.web_login_enc is None or conn.web_password_enc is None:
                result_holder = {
                    "ok": False,
                    "reference": False,
                    "message": "Нет веб-логина/пароля в подключении",
                    "excel_max_row": 0,
                    "start_row": start_row,
                    "processed": 0,
                    "errors": [{"error": "Нет веб-логина/пароля в подключении"}],
                }
                return result_holder
            else:
                try:
                    login = decrypt_secret(conn.web_login_enc)
                    password = decrypt_secret(conn.web_password_enc)
                except ValueError as e:
                    result_holder = {
                        "ok": False,
                        "reference": False,
                        "message": str(e),
                        "excel_max_row": 0,
                        "start_row": start_row,
                        "processed": 0,
                        "errors": [{"error": str(e)}],
                    }
                    return result_holder
            base_url = conn.base_url
            verify_tls = conn.verify_tls
            if scorm_directory_bundle_id:
                scorm_root = stored_directory_bundle_path(db, UUID(scorm_directory_bundle_id))
            else:
                scorm_root = resolve_course_assets_directory(scorm_files_directory.strip())
        finally:
            db.close()

        if scenario_run_id:
            db_mark = SessionLocal()
            try:
                mark_celery_scenario_running(db_mark, UUID(scenario_run_id))
            finally:
                db_mark.close()

        self.update_state(
            state="PROGRESS",
            meta={"pct": 0, "message": "Запуск браузера…"},
        )
        scenario = UploadCoursesBrowserScenario(execution_mode="auto", timeout_ms=600_000)
        sheet_nm = excel_sheet_name.strip() or None
        raw = asyncio.run(
            scenario.run(
                self,
                base_url=base_url,
                web_login=login,
                web_password=password,
                excel_path=str(excel_path),
                content_root_url=content_root_url.strip(),
                scorm_files_directory=str(scorm_root),
                start_row=start_row,
                max_rows=max_rows,
                excel_layout=excel_layout,
                excel_sheet_name=sheet_nm,
                verify_tls=verify_tls,
            ),
        )
        self.update_state(
            state="PROGRESS",
            meta={"pct": 100, "message": "Готово"},
        )
        result_holder = raw
        return raw
    except Exception as e:
        raise_orchestrator_retry_if_transient(self, _UPLOAD_BROWSER_SLUG, e)
        err_text = str(e)
        raise
    finally:
        if scenario_run_id:
            rid = UUID(scenario_run_id)
            db_fin = SessionLocal()
            try:
                if err_text:
                    finish_celery_scenario_run(
                        db_fin,
                        rid,
                        status="failure",
                        result_summary=None,
                        error_message=err_text[:4000],
                    )
                elif result_holder is not None:
                    errs = result_holder.get("errors") or []
                    ec = len(errs) if isinstance(errs, list) else 0
                    proc = int(result_holder.get("processed", 0))
                    st = "failure" if proc == 0 and ec > 0 else "success"
                    finish_celery_scenario_run(
                        db_fin,
                        rid,
                        status=st,
                        result_summary={
                            "processed": result_holder.get("processed"),
                            "errors_count": ec,
                            "ok": result_holder.get("ok"),
                            "excel_max_row": result_holder.get("excel_max_row"),
                        },
                        error_message=None,
                    )
            finally:
                db_fin.close()
