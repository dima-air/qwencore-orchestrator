"""
@file: orchestrator_dispatch.py
@description: Запуск сценариев из оркестратора (те же проверки и очередь, что POST /api/scenarios/.../start).
@created: 2026-04-08
"""

from __future__ import annotations

import importlib.util
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.scenarios_helpers import (
    connection_signed_api,
    connection_web_and_signed_api,
    connection_web_creds,
    resolve_course_assets_directory,
    stored_directory_bundle_path,
    stored_excel_path,
    stored_text_export_path,
    stored_zip_path,
    validate_rpa_robin_body,
)
from app.models.scenario_definition import ScenarioDefinition
from app.models.user import User
from app.scenarios.infra.change_rd_web_password import parse_tab_separated_accounts
from app.scenarios.registry import get_scenario, get_scenario_with_db
from app.schemas.scenarios import (
    AnalyzeLoginExportRequest,
    ArchivePersonsFromReportRequest,
    AssignArhanRolesRequest,
    CertificatesExportRequest,
    ChangeRdWebPasswordRequest,
    DeleteLoadedFilesRequest,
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
from app.schemas.tasks import TaskStarted
from app.services.browser_celery_queue import resolve_browser_scenario_celery_queue
from app.services.celery_enqueue import (
    enqueue_celery_scenario_task,
    prepare_enqueue_celery_scenario_task,
)
from app.services.connection_resolver import build_connections_used_audit
from app.services.scenario_audit import create_queued_celery_run, parameters_summary_for
from app.services.scenario_execution_config import (
    get_execution_config_for_slug,
    merge_apply_async_time_limits,
    resolve_queue_from_execution_config,
)
from app.tasks.scenario_upload_courses_browser import upload_courses_browser_task


# slug → Pydantic-модель тела запроса
SLUG_REQUEST_MODEL: dict[str, type[BaseModel]] = {
    "delete-loaded-files": DeleteLoadedFilesRequest,
    "install-courses-folder": InstallCoursesFolderRequest,
    "set-content-current": SetContentCurrentRequest,
    "user-groups-change": UserGroupsChangeRequest,
    "ucpk-measure-tests": UcpkMeasureTestsRequest,
    "assign-arhan-roles": AssignArhanRolesRequest,
    "extend-measure-end": ExtendMeasureEndRequest,
    "analyze-login-export": AnalyzeLoginExportRequest,
    "change-rd-web-password": ChangeRdWebPasswordRequest,
    "archive-persons-from-report": ArchivePersonsFromReportRequest,
    "rpa-robin-run": RpaRobinRunRequest,
    "measure-enroll": MeasureEnrollRequest,
    "report-fetch": ReportFetchRequest,
    "persons-import-from-file": PersonsImportFromFileRequest,
    "certificates-export": CertificatesExportRequest,
    "person-groups-export": PersonGroupsExportRequest,
    "measure-progress-export": MeasureProgressExportRequest,
    "roles-import-from-file": RolesImportFromFileRequest,
    "install-courses-simple": InstallCoursesSimpleRequest,
    "install-courses-full": InstallCoursesFullRequest,
    "upload-courses-browser": UploadCoursesBrowserRequest,
}


def _invoke_generic_scenario_start(
    slug: str,
    body: BaseModel,
    db: Session,
    user: User,
    *,
    sdo_connection_id: UUID | None,
    trigger: str = "orchestrator",
    priority: int = 5,
    scenario_schedule_id: UUID | None = None,
) -> TaskStarted:
    from app.api.scenarios import _start_scenario_generic

    return _start_scenario_generic(
        slug,
        body,
        db,
        user,
        sdo_connection_id=sdo_connection_id,
        trigger=trigger,
        celery_priority=priority,
        scenario_schedule_id=scenario_schedule_id,
    )


def _precheck(slug: str, body: BaseModel, db: Session) -> None:
    if slug == "delete-loaded-files":
        b = body if isinstance(body, DeleteLoadedFilesRequest) else DeleteLoadedFilesRequest.model_validate(body)
        if not b.confirm_irreversible:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Отметьте подтверждение необратимости удаления",
            )
        connection_web_creds(db, b.sdo_connection_id)
        return
    if slug == "install-courses-folder":
        b = body if isinstance(body, InstallCoursesFolderRequest) else InstallCoursesFolderRequest.model_validate(body)
        if b.scorm_directory_bundle_id is not None:
            folder = stored_directory_bundle_path(db, b.scorm_directory_bundle_id)
        else:
            folder = resolve_course_assets_directory((b.content_folder or "").strip())
        excel_name = (b.excel_filename or "").strip() or "Шаблон для загрузки курсов.xlsx"
        excel_path = folder / excel_name
        if not excel_path.is_file():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=f"Файл Excel не найден в каталоге: {excel_path}",
            )
        connection_web_and_signed_api(db, b.sdo_connection_id)
        return
    if slug == "set-content-current":
        b = body if isinstance(body, SetContentCurrentRequest) else SetContentCurrentRequest.model_validate(body)
        connection_web_creds(db, b.sdo_connection_id)
        return
    if slug in ("user-groups-change", "assign-arhan-roles", "archive-persons-from-report"):
        sdo_id = getattr(body, "sdo_connection_id")
        connection_signed_api(db, sdo_id)
        return
    if slug == "extend-measure-end":
        b = body if isinstance(body, ExtendMeasureEndRequest) else ExtendMeasureEndRequest.model_validate(body)
        connection_web_and_signed_api(db, b.sdo_connection_id)
        return
    if slug == "ucpk-measure-tests":
        b = body if isinstance(body, UcpkMeasureTestsRequest) else UcpkMeasureTestsRequest.model_validate(body)
        stored_excel_path(db, b.reestr_stored_file_id)
        connection_web_and_signed_api(db, b.sdo_connection_id)
        return
    if slug == "analyze-login-export":
        b = body if isinstance(body, AnalyzeLoginExportRequest) else AnalyzeLoginExportRequest.model_validate(body)
        stored_text_export_path(db, b.stored_file_id)
        return
    if slug == "change-rd-web-password":
        b = body if isinstance(body, ChangeRdWebPasswordRequest) else ChangeRdWebPasswordRequest.model_validate(body)
        try:
            parse_tab_separated_accounts(b.accounts_multiline)
        except ValueError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
        return
    if slug == "rpa-robin-run":
        b = body if isinstance(body, RpaRobinRunRequest) else RpaRobinRunRequest.model_validate(body)
        validate_rpa_robin_body(b)
        connection_signed_api(db, b.sdo_connection_id)
        return
    if slug in (
        "measure-enroll",
        "report-fetch",
        "certificates-export",
        "person-groups-export",
        "measure-progress-export",
    ):
        sdo_id = getattr(body, "sdo_connection_id")
        connection_signed_api(db, sdo_id)
        return
    if slug == "persons-import-from-file":
        b = body if isinstance(body, PersonsImportFromFileRequest) else PersonsImportFromFileRequest.model_validate(body)
        stored_excel_path(db, b.stored_file_id)
        connection_signed_api(db, b.sdo_connection_id)
        return
    if slug == "roles-import-from-file":
        b = body if isinstance(body, RolesImportFromFileRequest) else RolesImportFromFileRequest.model_validate(body)
        stored_excel_path(db, b.stored_file_id)
        connection_signed_api(db, b.sdo_connection_id)
        return
    if slug == "install-courses-simple":
        b = body if isinstance(body, InstallCoursesSimpleRequest) else InstallCoursesSimpleRequest.model_validate(body)
        stored_excel_path(db, b.excel_stored_file_id)
        connection_web_and_signed_api(db, b.sdo_connection_id)
        return
    if slug == "install-courses-full":
        b = body if isinstance(body, InstallCoursesFullRequest) else InstallCoursesFullRequest.model_validate(body)
        stored_excel_path(db, b.excel_stored_file_id)
        stored_zip_path(db, b.course_assets_zip_stored_file_id)
        connection_web_and_signed_api(db, b.sdo_connection_id)
        return
    if slug == "upload-courses-browser":
        b = body if isinstance(body, UploadCoursesBrowserRequest) else UploadCoursesBrowserRequest.model_validate(body)
        if not get_scenario("upload-courses-browser"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий недоступен")
        if importlib.util.find_spec("playwright") is None:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Установите Playwright: pip install '.[browser]' и playwright install chromium",
            )
        connection_web_creds(db, b.sdo_connection_id)
        stored_excel_path(db, b.excel_stored_file_id)
        if b.scorm_directory_bundle_id is not None:
            stored_directory_bundle_path(db, b.scorm_directory_bundle_id)
        else:
            resolve_course_assets_directory((b.scorm_files_directory or "").strip())
        return
    raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Precheck не реализован: {slug}")


def _sdo_for_generic(body: BaseModel) -> UUID | None:
    return getattr(body, "sdo_connection_id", None)


def _prepare_run_scenario_chain_async_kw(
    db: Session,
    user: User,
    slug: str,
    params: dict[str, Any],
    *,
    priority: int = 5,
    scenario_schedule_id: UUID | None = None,
) -> dict[str, Any]:
    """Готовит kwargs для ``run_scenario_task`` (Celery chain), без ``apply_async``."""
    from app.api.scenarios import _dynamic_run_requires_sdo_connection, create_queued_run_for_generic_scenario
    from app.schemas.scenarios import DynamicScenarioRunRequest
    from app.tasks.scenario_dispatcher import run_scenario_task

    sr_trigger = "scheduled" if scenario_schedule_id is not None else "orchestrator"
    if slug not in SLUG_REQUEST_MODEL:
        meta = get_scenario_with_db(db, slug)
        if not meta:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                detail=f"Оркестратор: сценарий «{slug}» не найден",
            )
        if meta.get("scenario_type") == "browser":
            if importlib.util.find_spec("playwright") is None:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Установите Playwright: pip install '.[browser]' и playwright install chromium",
                )
        body = DynamicScenarioRunRequest.model_validate(params)
        needs_sdo = _dynamic_run_requires_sdo_connection(meta)
        if needs_sdo:
            if body.sdo_connection_id is None:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="Для этого сценария нужно подключение СДО (sdo_connection_id в params).",
                )
            connection_web_creds(db, body.sdo_connection_id)
        elif body.sdo_connection_id is not None:
            connection_web_creds(db, body.sdo_connection_id)
        run, celery_queue, apply_ex, body_json = create_queued_run_for_generic_scenario(
            slug,
            body,
            db,
            user,
            sdo_connection_id=body.sdo_connection_id,
            trigger=sr_trigger,
            scenario_schedule_id=scenario_schedule_id,
        )
    else:
        model_cls = SLUG_REQUEST_MODEL[slug]
        body = model_cls.model_validate(params)
        _precheck(slug, body, db)
        run, celery_queue, apply_ex, body_json = create_queued_run_for_generic_scenario(
            slug,
            body,
            db,
            user,
            sdo_connection_id=_sdo_for_generic(body),
            trigger=sr_trigger,
            scenario_schedule_id=scenario_schedule_id,
        )

    _tid, async_kw = prepare_enqueue_celery_scenario_task(
        run_scenario_task,
        (slug, body_json, str(run.id)),
        db=db,
        run=run,
        queue=celery_queue,
        celery_priority=priority,
        apply_async_extra=apply_ex,
    )
    return async_kw


def orchestrator_prepare_sequential_chain_link(
    db: Session,
    user: User,
    slug: str,
    params: dict[str, Any],
    *,
    priority: int = 5,
    scenario_schedule_id: UUID | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Готовит ``(celery_task, async_kw)`` для sequential chain: ``run_scenario_task`` или ``upload_courses_browser_task``."""
    from app.tasks.scenario_dispatcher import run_scenario_task

    sr_trigger = "scheduled" if scenario_schedule_id is not None else "orchestrator"

    if slug == "upload-courses-browser":
        model_cls = SLUG_REQUEST_MODEL[slug]
        body = model_cls.model_validate(params)
        _precheck(slug, body, db)
        b = body if isinstance(body, UploadCoursesBrowserRequest) else UploadCoursesBrowserRequest.model_validate(body)
        ps = parameters_summary_for("upload-courses-browser", b)
        row_def = db.query(ScenarioDefinition).filter_by(slug="upload-courses-browser", is_active=True).first()
        conn_req = row_def.connection_requirements if row_def else None
        if conn_req is not None and not isinstance(conn_req, list):
            conn_req = None
        connections_used = build_connections_used_audit(
            sdo_connection_id=b.sdo_connection_id,
            connection_requirements=conn_req,
        )
        run = create_queued_celery_run(
            db,
            user=user,
            scenario_slug="upload-courses-browser",
            sdo_connection_id=b.sdo_connection_id,
            parameters_summary=ps,
            scenario_type="browser",
            trigger=sr_trigger,
            scenario_schedule_id=scenario_schedule_id,
            connections_used=connections_used,
        )
        sheet_nm = (b.excel_sheet_name or "").strip()
        bundle_s = str(b.scorm_directory_bundle_id) if b.scorm_directory_bundle_id else None
        web_login_ov = (b.web_login_override or "").strip() or None
        web_password_ov = (b.web_password_override or "").strip() or None
        celery_queue = resolve_browser_scenario_celery_queue()
        exec_cfg = get_execution_config_for_slug(db, "upload-courses-browser")
        celery_queue = resolve_queue_from_execution_config("browser", celery_queue, exec_cfg)
        apply_ex = merge_apply_async_time_limits({}, exec_cfg)
        args_tuple = (
            str(b.sdo_connection_id),
            str(b.excel_stored_file_id),
            (b.content_root_url or "").strip(),
            b.start_row,
            b.max_rows,
            str(b.excel_layout),
            sheet_nm,
            str(run.id),
            (b.scorm_files_directory or "").strip(),
            bundle_s,
            web_login_ov,
            web_password_ov,
        )
        _tid, async_kw = prepare_enqueue_celery_scenario_task(
            upload_courses_browser_task,
            args_tuple,
            db=db,
            run=run,
            queue=celery_queue,
            celery_priority=priority,
            apply_async_extra=apply_ex if apply_ex else None,
        )
        return upload_courses_browser_task, async_kw

    async_kw = _prepare_run_scenario_chain_async_kw(
        db,
        user,
        slug,
        params,
        priority=priority,
        scenario_schedule_id=scenario_schedule_id,
    )
    return run_scenario_task, async_kw


def orchestrator_start_scenario(
    db: Session,
    user: User,
    slug: str,
    params: dict[str, Any],
    *,
    priority: int = 5,
    scenario_schedule_id: UUID | None = None,
) -> TaskStarted:
    """
    Запуск сценария с теми же проверками, что и POST /api/scenarios/{slug}/start.
    params — JSON-объект полей тела запроса.
    """
    sr_trigger = "scheduled" if scenario_schedule_id is not None else "orchestrator"
    if slug not in SLUG_REQUEST_MODEL:
        return _orchestrator_start_dynamic_scenario(
            db, user, slug, params, priority=priority, scenario_schedule_id=scenario_schedule_id
        )

    model_cls = SLUG_REQUEST_MODEL[slug]
    body = model_cls.model_validate(params)
    _precheck(slug, body, db)

    if slug == "upload-courses-browser":
        b = body if isinstance(body, UploadCoursesBrowserRequest) else UploadCoursesBrowserRequest.model_validate(body)
        ps = parameters_summary_for("upload-courses-browser", b)
        row_def = db.query(ScenarioDefinition).filter_by(slug="upload-courses-browser", is_active=True).first()
        conn_req = row_def.connection_requirements if row_def else None
        if conn_req is not None and not isinstance(conn_req, list):
            conn_req = None
        connections_used = build_connections_used_audit(
            sdo_connection_id=b.sdo_connection_id,
            connection_requirements=conn_req,
        )
        run = create_queued_celery_run(
            db,
            user=user,
            scenario_slug="upload-courses-browser",
            sdo_connection_id=b.sdo_connection_id,
            parameters_summary=ps,
            scenario_type="browser",
            trigger=sr_trigger,
            scenario_schedule_id=scenario_schedule_id,
            connections_used=connections_used,
        )
        sheet_nm = (b.excel_sheet_name or "").strip()
        bundle_s = str(b.scorm_directory_bundle_id) if b.scorm_directory_bundle_id else None
        web_login_ov = (b.web_login_override or "").strip() or None
        web_password_ov = (b.web_password_override or "").strip() or None
        celery_queue = resolve_browser_scenario_celery_queue()
        exec_cfg = get_execution_config_for_slug(db, "upload-courses-browser")
        celery_queue = resolve_queue_from_execution_config("browser", celery_queue, exec_cfg)
        apply_ex = merge_apply_async_time_limits({}, exec_cfg)
        task_id = enqueue_celery_scenario_task(
            upload_courses_browser_task,
            (
                str(b.sdo_connection_id),
                str(b.excel_stored_file_id),
                (b.content_root_url or "").strip(),
                b.start_row,
                b.max_rows,
                str(b.excel_layout),
                sheet_nm,
                str(run.id),
                (b.scorm_files_directory or "").strip(),
                bundle_s,
                web_login_ov,
                web_password_ov,
            ),
            db=db,
            run=run,
            queue=celery_queue,
            celery_priority=priority,
            apply_async_extra=apply_ex if apply_ex else None,
        )
        return TaskStarted(task_id=task_id, scenario_run_id=run.id, scenario_slug="upload-courses-browser")

    return _invoke_generic_scenario_start(
        slug,
        body,
        db,
        user,
        sdo_connection_id=_sdo_for_generic(body),
        priority=priority,
        trigger=sr_trigger,
        scenario_schedule_id=scenario_schedule_id,
    )


def _orchestrator_start_dynamic_scenario(
    db: Session,
    user: User,
    slug: str,
    params: dict[str, Any],
    *,
    priority: int = 5,
    scenario_schedule_id: UUID | None = None,
) -> TaskStarted:
    """Сценарии только из БД (Robin / import-python / конструктор) — тело как DynamicScenarioRunRequest."""
    import importlib.util

    from app.api.scenarios import _dynamic_run_requires_sdo_connection
    from app.schemas.scenarios import DynamicScenarioRunRequest

    meta = get_scenario_with_db(db, slug)
    if not meta:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail=f"Оркестратор: сценарий «{slug}» не найден",
        )
    if meta.get("scenario_type") == "browser":
        if importlib.util.find_spec("playwright") is None:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Установите Playwright: pip install '.[browser]' и playwright install chromium",
            )
    body = DynamicScenarioRunRequest.model_validate(params)
    needs_sdo = _dynamic_run_requires_sdo_connection(meta)
    if needs_sdo:
        if body.sdo_connection_id is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Для этого сценария нужно подключение СДО (sdo_connection_id в params).",
            )
        connection_web_creds(db, body.sdo_connection_id)
    elif body.sdo_connection_id is not None:
        connection_web_creds(db, body.sdo_connection_id)
    sr_trigger = "scheduled" if scenario_schedule_id is not None else "orchestrator"
    return _invoke_generic_scenario_start(
        slug,
        body,
        db,
        user,
        sdo_connection_id=body.sdo_connection_id,
        priority=priority,
        trigger=sr_trigger,
        scenario_schedule_id=scenario_schedule_id,
    )
