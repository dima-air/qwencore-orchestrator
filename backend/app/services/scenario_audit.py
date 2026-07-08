"""
@file: scenario_audit.py
@description: Сводки параметров и запись строк журнала сценариев (без сырых ID-списков в логах).
@created: 2026-03-23
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.scenario_run import ScenarioRun
from app.models.user import User
from app.schemas.scenarios import (
    AnalyzeLoginExportRequest,
    ArchivePersonsFromReportRequest,
    AssignArhanRolesRequest,
    CertificatesExportRequest,
    ChangeRdWebPasswordRequest,
    DeleteLoadedFilesRequest,
    DynamicScenarioRunRequest,
    ExtendMeasureEndRequest,
    InstallCoursesFolderRequest,
    InstallCoursesFullRequest,
    InstallCoursesSimpleRequest,
    MeasureEnrollRequest,
    MeasureProgressExportRequest,
    PersonGroupsExportRequest,
    PersonsImportFromFileRequest,
    ReportFetchRequest,
    RolesImportFromFileRequest,
    RpaRobinRunRequest,
    SetContentCurrentRequest,
    UcpkMeasureTestsRequest,
    UploadCoursesBrowserRequest,
    UserGroupsChangeRequest,
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Attach UTC tzinfo to naive datetimes coming from SQLite."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def parameters_summary_for(slug: str, body: BaseModel) -> dict[str, Any]:
    """Только агрегаты и безопасные поля (без массивов идентификаторов)."""
    if slug == "delete-loaded-files" and isinstance(body, DeleteLoadedFilesRequest):
        return {
            "file_ids_count": len(body.file_ids),
            "confirm_irreversible": body.confirm_irreversible,
        }
    if slug == "set-content-current" and isinstance(body, SetContentCurrentRequest):
        return {"content_ids_count": len(body.content_ids)}
    if slug == "user-groups-change" and isinstance(body, UserGroupsChangeRequest):
        return {
            "group_ids_count": len(body.group_ids),
            "ugrshowsubgroup": body.ugrshowsubgroup,
            "ugrshowcatastile": body.ugrshowcatastile,
        }
    if slug == "assign-arhan-roles" and isinstance(body, AssignArhanRolesRequest):
        return {
            "person_ids_count": len(body.person_ids),
            "role_add_id": body.role_add_id,
            "role_remove_id": body.role_remove_id,
        }
    if slug == "archive-persons-from-report" and isinstance(body, ArchivePersonsFromReportRequest):
        return {
            "report_template_id": body.report_template_id,
            "person_id_column": (body.person_id_column or "ID").strip() or "ID",
            "max_report_rows": body.max_report_rows,
        }
    if slug == "extend-measure-end" and isinstance(body, ExtendMeasureEndRequest):
        return {
            "rows_count": len(body.rows),
            "constructor_date_field": body.constructor_date_field,
        }
    if slug == "analyze-login-export" and isinstance(body, AnalyzeLoginExportRequest):
        return {"stored_file_id": str(body.stored_file_id)}
    if slug == "change-rd-web-password" and isinstance(body, ChangeRdWebPasswordRequest):
        return {
            "accounts_lines_count": len(
                [
                    ln
                    for ln in body.accounts_multiline.splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
            ),
            "rd_domain": body.rd_domain,
            "verify_tls": body.verify_tls,
            "has_cookie": bool((body.rd_cookie_value or "").strip()),
        }
    if slug == "rpa-robin-run" and isinstance(body, RpaRobinRunRequest):
        return {
            "report_template_id": body.report_template_id,
            "person_id_column": (body.person_id_column or "ID").strip() or "ID",
            "max_report_rows": body.max_report_rows,
            "robot70_enabled": body.robot70_enabled,
            "espp_enabled": body.espp_enabled,
            # пароль ESPP — не пишем
            "espp_user": body.espp_user if body.espp_enabled else None,
            "mtnk_preset": body.mtnk_preset,
            "verify_tls_external": body.verify_tls_external,
        }
    if slug == "measure-enroll" and isinstance(body, MeasureEnrollRequest):
        return {
            "measure_id": body.measure_id,
            "person_ids_count": len(body.person_ids),
            "unenroll": body.unenroll,
        }
    if slug == "report-fetch" and isinstance(body, ReportFetchRequest):
        return {
            "report_template_id": body.report_template_id,
            "max_rows": body.max_rows,
        }
    if slug == "persons-import-from-file" and isinstance(body, PersonsImportFromFileRequest):
        return {
            "stored_file_id": str(body.stored_file_id),
            "id_column": (body.id_column or "").strip() or "(auto)",
            "max_rows": body.max_rows,
            "dry_run": body.dry_run,
        }
    if slug == "certificates-export" and isinstance(body, CertificatesExportRequest):
        return {
            "max_rows": body.max_rows,
            "person_id": body.person_id,
        }
    if slug == "person-groups-export" and isinstance(body, PersonGroupsExportRequest):
        return {"max_rows": body.max_rows}
    if slug == "measure-progress-export" and isinstance(body, MeasureProgressExportRequest):
        return {
            "measure_id": body.measure_id,
            "max_rows": body.max_rows,
            "only_overdue": body.only_overdue,
            "deadline_column": (body.deadline_column or "").strip() or None,
            "as_of_date": body.as_of_date.isoformat() if body.as_of_date else None,
        }
    if slug == "roles-import-from-file" and isinstance(body, RolesImportFromFileRequest):
        return {
            "stored_file_id": str(body.stored_file_id),
            "id_column": (body.id_column or "").strip() or "(auto)",
            "max_rows": body.max_rows,
            "dry_run": body.dry_run,
            "default_role_add_id": body.default_role_add_id,
            "default_role_remove_id": body.default_role_remove_id,
        }
    if slug == "install-courses-simple" and isinstance(body, InstallCoursesSimpleRequest):
        out: dict[str, Any] = {
            "excel_stored_file_id": str(body.excel_stored_file_id),
            "report_template_content_group": body.report_template_content_group,
            "report_template_measure_group": body.report_template_measure_group,
            "start_row": body.start_row,
            "skip_if_measure_id": body.skip_if_measure_id,
            "content_valid_until": body.content_valid_until.isoformat()
            if body.content_valid_until
            else None,
        }
        if body.course_assets_zip_stored_file_id is not None:
            out["course_assets_zip_stored_file_id"] = str(body.course_assets_zip_stored_file_id)
        else:
            d = (body.course_assets_directory or "").strip()
            if d:
                out["course_assets_directory"] = d[:240]
        return out
    if slug == "install-courses-folder" and isinstance(body, InstallCoursesFolderRequest):
        summary: dict[str, Any] = {
            "excel_filename": (body.excel_filename or "").strip()[:120],
            "has_appid_override": bool((body.appid_override or "").strip()),
            "has_secretkey_override": bool((body.secretkey_override or "").strip()),
            "has_web_login_override": bool((body.web_login_override or "").strip()),
            "has_web_password_override": bool((body.web_password_override or "").strip()),
        }
        if body.scorm_directory_bundle_id is not None:
            summary["scorm_directory_bundle_id"] = str(body.scorm_directory_bundle_id)
        else:
            summary["content_folder"] = (body.content_folder or "").strip()[:240]
        return summary
    if slug == "install-courses-full" and isinstance(body, InstallCoursesFullRequest):
        return {
            "excel_stored_file_id": str(body.excel_stored_file_id),
            "course_assets_zip_stored_file_id": str(body.course_assets_zip_stored_file_id),
            "standard_access_schema": body.standard_access_schema,
            "report_template_direction": body.report_template_direction,
            "report_template_after_approval": body.report_template_after_approval,
            "start_row": body.start_row,
            "probation_measure_group_id": body.probation_measure_group_id,
        }
    if slug == "upload-courses-browser" and isinstance(body, UploadCoursesBrowserRequest):
        out: dict[str, Any] = {
            "excel_stored_file_id": str(body.excel_stored_file_id),
            "start_row": body.start_row,
            "max_rows": body.max_rows,
            "excel_layout": body.excel_layout,
            "excel_sheet_name": (body.excel_sheet_name or "").strip()[:120],
            "content_root_url": (body.content_root_url or "").strip()[:200],
        }
        if body.scorm_directory_bundle_id is not None:
            out["scorm_directory_bundle_id"] = str(body.scorm_directory_bundle_id)
        else:
            out["scorm_files_directory"] = (body.scorm_files_directory or "").strip()[:200]
        return out
    if slug == "ucpk-measure-tests" and isinstance(body, UcpkMeasureTestsRequest):
        return {
            "reestr_stored_file_id": str(body.reestr_stored_file_id),
            "robot_person_id": body.robot_person_id,
            "user_group_id": body.user_group_id,
            "user_group_id_itog": body.user_group_id_itog,
            "user_measure_group_id": body.user_measure_group_id,
            "reestr_resource_id": body.reestr_resource_id,
            "end_date_deadline": body.end_date_deadline.isoformat(),
            "has_appid_override": bool((body.appid_override or "").strip()),
            "has_secretkey_override": bool((body.secretkey_override or "").strip()),
            "has_web_login_override": bool((body.web_login_override or "").strip()),
            "has_web_password_override": bool((body.web_password_override or "").strip()),
        }
    if isinstance(body, DynamicScenarioRunRequest):
        keys = list(body.kwargs.keys())[:24]
        out: dict[str, Any] = {
            "dry_run": body.dry_run,
            "debug_screenshots": body.debug_screenshots,
            "execution_mode": body.execution_mode,
            "kwargs_keys": keys,
            "kwargs_keys_count": len(body.kwargs),
        }
        if body.sdo_connection_id is not None:
            out["sdo_connection_id"] = str(body.sdo_connection_id)
        return out
    return {"note": "unknown_slug_or_body", "slug": slug}


def create_queued_celery_run(
    db: Session,
    *,
    user: User,
    scenario_slug: str,
    sdo_connection_id: uuid.UUID | None,
    parameters_summary: dict[str, Any],
    scenario_type: str = "api",
    trigger: str = "celery",
    scenario_schedule_id: uuid.UUID | None = None,
    connections_used: dict[str, Any] | None = None,
) -> ScenarioRun:
    """trigger: celery | orchestrator | … (до 16 символов, см. scenario_runs.trigger)."""
    run = ScenarioRun(
        user_id=user.id,
        scenario_slug=scenario_slug,
        scenario_type=scenario_type,
        sdo_connection_id=sdo_connection_id,
        scenario_schedule_id=scenario_schedule_id,
        trigger=trigger[:16],
        celery_task_id=None,
        status="queued",
        duration_ms=None,
        parameters_summary=parameters_summary,
        result_summary=None,
        error_message=None,
        finished_at=None,
        connections_used=connections_used,
        artifacts=None,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def attach_celery_task_id(db: Session, run: ScenarioRun, celery_task_id: str) -> None:
    run.celery_task_id = celery_task_id
    db.commit()


def _record_celery_queue_wait_metrics(db: Session, run: ScenarioRun) -> None:
    """Один раз при первом queued→running: гистограмма ожидания; SLA — только orchestrator."""
    try:
        if not run.created_at:
            return
        now = datetime.now(UTC)
        created = _ensure_utc(run.created_at)
        if created is None:
            return
        wait_sec = max(0.0, (now - created).total_seconds())
        trigger = (run.trigger or "celery")[:32]
        from app.core.config import get_settings  # noqa: PLC0415
        from app.monitoring.metrics import (  # noqa: PLC0415
            orchestrator_queue_sla_exceeded_total,
            orchestrator_queue_wait_seconds,
        )
        from app.services.app_settings_service import get_int_setting  # noqa: PLC0415

        orchestrator_queue_wait_seconds.labels(trigger=trigger).observe(wait_sec)
        if trigger == "orchestrator":
            base = int(get_settings().orchestrator_queue_sla_seconds)
            sla_sec = float(get_int_setting(db, "orchestrator.queue_sla_sec", base))
            sla_sec = max(30.0, min(86400.0, sla_sec))
            if wait_sec > sla_sec:
                orchestrator_queue_sla_exceeded_total.inc()
    except Exception:
        logger.debug("queue wait metrics skipped", exc_info=True)


def mark_celery_scenario_running(db: Session, scenario_run_id: uuid.UUID) -> None:
    """Worker отметил начало работы (после queued)."""
    run = db.query(ScenarioRun).filter(ScenarioRun.id == scenario_run_id).first()
    if not run or run.finished_at is not None:
        return
    was_queued = run.status == "queued"
    run.status = "running"
    db.commit()
    if was_queued:
        _record_celery_queue_wait_metrics(db, run)


def finish_celery_scenario_run(
    db: Session,
    scenario_run_id: uuid.UUID,
    *,
    status: str,
    result_summary: dict[str, Any] | None,
    error_message: str | None,
) -> None:
    run = db.query(ScenarioRun).filter(ScenarioRun.id == scenario_run_id).first()
    if not run:
        return
    now = datetime.now(UTC)
    run.finished_at = now
    run.status = status
    run.result_summary = result_summary
    run.error_message = error_message
    if run.created_at:
        created_utc = _ensure_utc(run.created_at)
        run.duration_ms = int((now - created_utc).total_seconds() * 1000)
    db.commit()


def mark_celery_enqueue_failed(
    db: Session,
    run: ScenarioRun,
    message: str,
) -> None:
    now = datetime.now(UTC)
    run.status = "failure"
    run.finished_at = now
    run.error_message = message[:4000]
    if run.created_at:
        created_utc = _ensure_utc(run.created_at)
        run.duration_ms = int((now - created_utc).total_seconds() * 1000)
    db.commit()
