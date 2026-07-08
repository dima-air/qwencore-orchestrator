"""
@file: scenario_install_courses_folder.py
@description: Фоновая установка курсов из папки (Robin INSTALL) с прогрессом Celery.
@dependencies: celery, install_courses_folder, scenario_audit, scenarios_helpers
@created: 2026-04-07
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

from app.api.scenarios_helpers import (
    resolve_course_assets_directory,
    stored_directory_bundle_path,
)
from app.celery_app import celery_app
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.sdo_connection import SdoConnection
from app.scenarios.content.install_courses_folder import run_install_courses_folder
from app.schemas.scenarios import InstallCoursesFolderRequest
from app.services.encryption import decrypt_secret
from app.services.httpx_tls import httpx_verify
from app.services.orchestrator_celery_retry import raise_orchestrator_retry_if_transient
from app.services.scenario_audit import finish_celery_scenario_run, mark_celery_scenario_running

_INSTALL_FOLDER_SLUG = "install-courses-folder"
from app.services.sdo_client import SDOClient
from app.services.sdo_web import ensure_web_login, lms_do_url


@celery_app.task(
    bind=True,
    name="app.tasks.scenario_install_courses_folder.install_courses_folder_task",
    max_retries=20,
)
def install_courses_folder_task(
    self,
    body_dict: dict[str, Any],
    scenario_run_id: str | None,
) -> dict[str, Any]:
    """Прогресс: ``update_state(PROGRESS, meta={pct, message})``; результат — как у синхронного run."""
    result_holder: dict[str, Any] | None = None
    err_text: str | None = None
    try:
        body = InstallCoursesFolderRequest.model_validate(body_dict)
        db = SessionLocal()
        try:
            conn = db.query(SdoConnection).filter(SdoConnection.id == body.sdo_connection_id).first()
            if not conn:
                raise ValueError("Подключение не найдено")
            if not conn.is_active:
                raise ValueError("Подключение выключено")
            if body.scorm_directory_bundle_id is not None:
                folder = stored_directory_bundle_path(db, body.scorm_directory_bundle_id)
            else:
                folder = resolve_course_assets_directory((body.content_folder or "").strip())
        finally:
            db.close()

        excel_name = (body.excel_filename or "").strip() or "Шаблон для загрузки курсов.xlsx"
        excel_path = folder / excel_name
        if not excel_path.is_file():
            raise ValueError(f"Файл Excel не найден в каталоге: {excel_path}")

        db2 = SessionLocal()
        try:
            conn = db2.query(SdoConnection).filter(SdoConnection.id == body.sdo_connection_id).first()
            if not conn:
                raise ValueError("Подключение не найдено")
            login = (body.web_login_override or "").strip()
            password = (body.web_password_override or "").strip()
            if not login:
                if conn.web_login_enc is None:
                    raise ValueError(
                        "В подключении СДО не задан веб-логин; укажите поле «Веб-логин» в форме "
                        "или заполните подключение в админке."
                    )
                login = decrypt_secret(conn.web_login_enc)
            if not password:
                if conn.web_password_enc is None:
                    raise ValueError(
                        "В подключении СДО не задан веб-пароль; укажите поле «Веб-пароль» в форме "
                        "или заполните подключение в админке."
                    )
                password = decrypt_secret(conn.web_password_enc)
            appid = (body.appid_override or "").strip() or conn.appid
            sk_override = (body.secretkey_override or "").strip()
            if sk_override:
                secretkey = sk_override
            else:
                secretkey = decrypt_secret(conn.secretkey_enc)
        finally:
            db2.close()

        if scenario_run_id:
            db_mark = SessionLocal()
            try:
                mark_celery_scenario_running(db_mark, UUID(scenario_run_id))
            finally:
                db_mark.close()

        settings = get_settings()
        api_client = SDOClient(
            conn.base_url,
            appid,
            secretkey,
            verify_tls=conn.verify_tls,
            ca_bundle=settings.sdo_ca_bundle,
        )
        do_url = lms_do_url(conn.base_url)
        verify = httpx_verify(conn.verify_tls, settings.sdo_ca_bundle)
        def_field = (body.constructor_date_field or "").strip() or "constructorfield0eb4c1dbafb94385ada1"

        def _progress(pct: int, msg: str) -> None:
            self.update_state(state="PROGRESS", meta={"pct": pct, "message": msg})

        _progress(2, "Подключение к СДО…")

        with httpx.Client(
            verify=verify,
            timeout=300.0,
            follow_redirects=True,
        ) as web_client:
            ensure_web_login(web_client, do_url, login, password)
            raw = run_install_courses_folder(
                web_client,
                do_url,
                conn,
                api_client,
                appid,
                secretkey,
                str(folder),
                excel_name,
                report_template_content_group=body.report_template_content_group,
                report_template_measure_group=body.report_template_measure_group,
                constructor_date_field=def_field,
                content_valid_until=body.content_valid_until,
                start_row=body.start_row,
                skip_if_measure_id=body.skip_if_measure_id,
                verify_tls=conn.verify_tls,
                timeout=120.0,
                progress_callback=_progress,
            )

        result_holder = raw
        return raw
    except Exception as e:
        raise_orchestrator_retry_if_transient(self, _INSTALL_FOLDER_SLUG, e)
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
                    ec = int(result_holder.get("error_count", 0))
                    finish_celery_scenario_run(
                        db_fin,
                        rid,
                        status="success",
                        result_summary={
                            "updated": result_holder.get("updated"),
                            "total": result_holder.get("total"),
                            "processed": result_holder.get("processed"),
                            "skipped": result_holder.get("skipped"),
                            "error_count": ec,
                            "audit_log_entries": len(result_holder.get("audit_log", [])),
                        },
                        error_message=None,
                    )
            finally:
                db_fin.close()
