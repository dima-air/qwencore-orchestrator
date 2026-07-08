"""
@file: scenarios.py
@description: Каталог и запуск сценариев (Sprint 2).
@created: 2026-03-24
"""

import importlib.util
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_admin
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
from app.api.scenarios_routes_catalog import router as scenarios_catalog_router
from app.db.session import get_db
from app.models.scenario_definition import ScenarioDefinition
from app.models.scenario_run import ScenarioRun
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
    DynamicScenarioRunRequest,
    ExtendMeasureEndRequest,
    InstallCoursesFolderRequest,
    InstallCoursesFullRequest,
    InstallCoursesSimpleRequest,
    MeasureEnrollRequest,
    MeasureProgressExportRequest,
    PersonGroupsExportRequest,
    PersonsImportFromFileRequest,
    PythonImportAnalyzeRequest,
    PythonImportAnalyzeResponse,
    PythonImportDebugLlmRequest,
    PythonImportDebugLlmResponse,
    PythonScriptImportRequest,
    PythonScriptImportResponse,
    ReportFetchRequest,
    RolesImportFromFileRequest,
    RpaRobinRunRequest,
    SetContentCurrentRequest,
    UploadCoursesBrowserRequest,
    UcpkMeasureTestsRequest,
    UserGroupsChangeRequest,
)
from app.schemas.tasks import TaskStarted
from app.services.browser_celery_queue import resolve_browser_scenario_celery_queue
from app.services.celery_enqueue import enqueue_celery_scenario_task
from app.services.connection_resolver import build_connections_used_audit
from app.services.scenario_audit import create_queued_celery_run, parameters_summary_for
from app.services.scenario_execution_config import (
    get_execution_config_for_slug,
    merge_apply_async_time_limits,
    resolve_queue_from_execution_config,
)
from app.services.scenario_io import register_scenario_in_catalog
from app.services.llm_unified import LLMChatError, effective_llm_provider_label
from app.services.python_import_llm import PROMPT_VERSION, analyze_import, debug_import
from app.services.scenario_sandbox import security_analyzer


def create_queued_run_for_generic_scenario(
    slug: str,
    body: Any,
    db: Session,
    user: User,
    *,
    sdo_connection_id: Any | None,
    trigger: str,
    scenario_schedule_id: uuid.UUID | None,
    scenario_type_override: str | None = None,
) -> tuple[ScenarioRun, str | None, dict[str, Any] | None, str]:
    """Создаёт ScenarioRun и параметры постановки ``run_scenario_task`` без ``apply_async``."""
    meta = get_scenario_with_db(db, slug)
    if not meta:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий недоступен")
    scenario_type = scenario_type_override or meta.get("scenario_type") or "api"
    ps = parameters_summary_for(slug, body)
    row_def = db.query(ScenarioDefinition).filter_by(slug=slug, is_active=True).first()
    conn_req = row_def.connection_requirements if row_def else None
    if conn_req is not None and not isinstance(conn_req, list):
        conn_req = None
    connections_used = build_connections_used_audit(
        sdo_connection_id=sdo_connection_id,
        connection_requirements=conn_req,
    )
    run = create_queued_celery_run(
        db,
        user=user,
        scenario_slug=slug,
        sdo_connection_id=sdo_connection_id,
        parameters_summary=ps,
        scenario_type=scenario_type,
        trigger=trigger,
        scenario_schedule_id=scenario_schedule_id,
        connections_used=connections_used,
    )
    celery_queue: str | None = None
    if scenario_type in ("browser", "hybrid"):
        celery_queue = resolve_browser_scenario_celery_queue()
    exec_cfg = get_execution_config_for_slug(db, slug)
    celery_queue = resolve_queue_from_execution_config(scenario_type, celery_queue, exec_cfg)
    apply_ex = merge_apply_async_time_limits({}, exec_cfg)
    body_json = body.model_dump_json()
    return run, celery_queue, apply_ex if apply_ex else None, body_json


def _start_scenario_generic(
    slug: str,
    body: Any,
    db: Session,
    user: User,
    sdo_connection_id: Any | None = None,
    scenario_type_override: str | None = None,
    trigger: str = "celery",
    celery_priority: int | None = None,
    scenario_schedule_id: uuid.UUID | None = None,
) -> TaskStarted:
    """Общий хелпер: создаёт ScenarioRun, ставит generic-задачу в Celery, возвращает task_id."""
    from app.tasks.scenario_dispatcher import run_scenario_task

    run, celery_queue, apply_ex, body_json = create_queued_run_for_generic_scenario(
        slug,
        body,
        db,
        user,
        sdo_connection_id=sdo_connection_id,
        trigger=trigger,
        scenario_schedule_id=scenario_schedule_id,
        scenario_type_override=scenario_type_override,
    )

    task_id = enqueue_celery_scenario_task(
        run_scenario_task,
        (slug, body_json, str(run.id)),
        db=db,
        run=run,
        queue=celery_queue,
        celery_priority=celery_priority,
        apply_async_extra=apply_ex if apply_ex else None,
    )
    return TaskStarted(task_id=task_id, scenario_run_id=run.id, scenario_slug=slug)

router = APIRouter(prefix="/scenarios", tags=["scenarios"])
router.include_router(scenarios_catalog_router)


# ---------------------------------------------------------------------------
#  /start endpoints (Celery + SSE)
# ---------------------------------------------------------------------------


@router.post("/delete-loaded-files/start", response_model=TaskStarted)
def start_delete_loaded_files_scenario(
    body: DeleteLoadedFilesRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    """Фоновое удаление; прогресс: GET /api/tasks/{task_id}/stream."""
    if not body.confirm_irreversible:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Отметьте подтверждение необратимости удаления",
        )
    connection_web_creds(db, body.sdo_connection_id)
    return _start_scenario_generic("delete-loaded-files", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/install-courses-folder/start", response_model=TaskStarted)
def start_install_courses_folder_scenario(
    body: InstallCoursesFolderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    """Фоновая установка; прогресс: GET /api/tasks/{task_id}/stream, журнал — Мониторинг."""
    if body.scorm_directory_bundle_id is not None:
        folder = stored_directory_bundle_path(db, body.scorm_directory_bundle_id)
    else:
        folder = resolve_course_assets_directory((body.content_folder or "").strip())
    excel_name = (body.excel_filename or "").strip() or "Шаблон для загрузки курсов.xlsx"
    excel_path = folder / excel_name
    if not excel_path.is_file():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Файл Excel не найден в каталоге: {excel_path}",
        )
    connection_web_and_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("install-courses-folder", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/set-content-current/start", response_model=TaskStarted)
def start_set_content_current(
    body: SetContentCurrentRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_web_creds(db, body.sdo_connection_id)
    return _start_scenario_generic("set-content-current", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/user-groups-change/start", response_model=TaskStarted)
def start_user_groups_change(
    body: UserGroupsChangeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("user-groups-change", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/ucpk-measure-tests/start", response_model=TaskStarted)
def start_ucpk_measure_tests(
    body: UcpkMeasureTestsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    stored_excel_path(db, body.reestr_stored_file_id)
    connection_web_and_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("ucpk-measure-tests", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/assign-arhan-roles/start", response_model=TaskStarted)
def start_assign_arhan_roles(
    body: AssignArhanRolesRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("assign-arhan-roles", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/extend-measure-end/start", response_model=TaskStarted)
def start_extend_measure_end(
    body: ExtendMeasureEndRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_web_and_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("extend-measure-end", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/analyze-login-export/start", response_model=TaskStarted)
def start_analyze_login_export(
    body: AnalyzeLoginExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    stored_text_export_path(db, body.stored_file_id)
    return _start_scenario_generic("analyze-login-export", body, db, user, sdo_connection_id=None)


@router.post("/change-rd-web-password/start", response_model=TaskStarted)
def start_change_rd_web_password(
    body: ChangeRdWebPasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    try:
        parse_tab_separated_accounts(body.accounts_multiline)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return _start_scenario_generic("change-rd-web-password", body, db, user, sdo_connection_id=None)


@router.post("/archive-persons-from-report/start", response_model=TaskStarted)
def start_archive_persons_from_report(
    body: ArchivePersonsFromReportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("archive-persons-from-report", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/rpa-robin-run/start", response_model=TaskStarted)
def start_rpa_robin_run(
    body: RpaRobinRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    validate_rpa_robin_body(body)
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("rpa-robin-run", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/measure-enroll/start", response_model=TaskStarted)
def start_measure_enroll(
    body: MeasureEnrollRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("measure-enroll", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/report-fetch/start", response_model=TaskStarted)
def start_report_fetch(
    body: ReportFetchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("report-fetch", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/persons-import-from-file/start", response_model=TaskStarted)
def start_persons_import_from_file(
    body: PersonsImportFromFileRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    stored_excel_path(db, body.stored_file_id)
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("persons-import-from-file", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/certificates-export/start", response_model=TaskStarted)
def start_certificates_export(
    body: CertificatesExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("certificates-export", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/person-groups-export/start", response_model=TaskStarted)
def start_person_groups_export(
    body: PersonGroupsExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("person-groups-export", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/measure-progress-export/start", response_model=TaskStarted)
def start_measure_progress_export(
    body: MeasureProgressExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("measure-progress-export", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/roles-import-from-file/start", response_model=TaskStarted)
def start_roles_import_from_file(
    body: RolesImportFromFileRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    stored_excel_path(db, body.stored_file_id)
    connection_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("roles-import-from-file", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/install-courses-simple/start", response_model=TaskStarted)
def start_install_courses_simple(
    body: InstallCoursesSimpleRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    stored_excel_path(db, body.excel_stored_file_id)
    connection_web_and_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("install-courses-simple", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/install-courses-full/start", response_model=TaskStarted)
def start_install_courses_full(
    body: InstallCoursesFullRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    stored_excel_path(db, body.excel_stored_file_id)
    stored_zip_path(db, body.course_assets_zip_stored_file_id)
    connection_web_and_signed_api(db, body.sdo_connection_id)
    return _start_scenario_generic("install-courses-full", body, db, user, sdo_connection_id=body.sdo_connection_id)


@router.post("/upload-courses-browser/start", response_model=TaskStarted)
def start_upload_courses_browser_scenario(
    body: UploadCoursesBrowserRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    """Фоновая загрузка курсов (Playwright); прогресс: GET /api/tasks/{task_id}/stream, журнал — Мониторинг."""
    if not get_scenario("upload-courses-browser"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий недоступен")
    if importlib.util.find_spec("playwright") is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Установите Playwright: pip install '.[browser]' и playwright install chromium",
        )
    connection_web_creds(db, body.sdo_connection_id)
    stored_excel_path(db, body.excel_stored_file_id)
    if body.scorm_directory_bundle_id is not None:
        stored_directory_bundle_path(db, body.scorm_directory_bundle_id)
    else:
        resolve_course_assets_directory((body.scorm_files_directory or "").strip())

    from app.tasks.scenario_upload_courses_browser import upload_courses_browser_task

    ps = parameters_summary_for("upload-courses-browser", body)
    run = create_queued_celery_run(
        db,
        user=user,
        scenario_slug="upload-courses-browser",
        sdo_connection_id=body.sdo_connection_id,
        parameters_summary=ps,
        scenario_type="browser",
        trigger="celery",
    )
    sheet_nm = (body.excel_sheet_name or "").strip()
    bundle_s = str(body.scorm_directory_bundle_id) if body.scorm_directory_bundle_id else None
    web_login_ov = (body.web_login_override or "").strip() or None
    web_password_ov = (body.web_password_override or "").strip() or None
    task_id = enqueue_celery_scenario_task(
        upload_courses_browser_task,
        (
            str(body.sdo_connection_id),
            str(body.excel_stored_file_id),
            (body.content_root_url or "").strip(),
            body.start_row,
            body.max_rows,
            str(body.excel_layout),
            sheet_nm,
            str(run.id),
            (body.scorm_files_directory or "").strip(),
            bundle_s,
            web_login_ov,
            web_password_ov,
        ),
        db=db,
        run=run,
        queue=resolve_browser_scenario_celery_queue(),
    )
    return TaskStarted(task_id=task_id, scenario_run_id=run.id, scenario_slug="upload-courses-browser")


def _upsert_python_script_definition(
    req: PythonScriptImportRequest,
    db: Session,
    user: User,
) -> ScenarioDefinition:
    """Сохраняет или обновляет ScenarioDefinition для импортированного Python-кода."""
    now = datetime.now(timezone.utc)
    desc = (req.description or "").strip() or f"Импортированный Python-сценарий «{req.title}»."
    ui_meta = req.ui_meta if isinstance(req.ui_meta, dict) and req.ui_meta else _python_import_ui_meta(desc, req.scenario_type)
    definition_json = {
        "kind": "python_import",
        "imported_at": now.isoformat(),
    }
    existing = db.query(ScenarioDefinition).filter_by(slug=req.slug).first()
    if existing:
        existing.title = req.title
        existing.description = desc
        existing.scenario_type = req.scenario_type
        existing.category = req.category
        existing.definition_json = definition_json
        existing.compiled_python = req.compiled_python
        existing.parameters_schema = req.parameters_schema or {}
        existing.source = "python_import"
        existing.ui_meta = ui_meta
        existing.updated_at = now
        existing.is_active = True
        if user.id:
            existing.created_by = existing.created_by or user.id
        db.commit()
        db.refresh(existing)
        return existing

    defn = ScenarioDefinition(
        slug=req.slug,
        title=req.title,
        description=desc,
        version="1.0.0",
        scenario_type=req.scenario_type,
        category=req.category,
        source="python_import",
        definition_json=definition_json,
        compiled_python=req.compiled_python,
        parameters_schema=req.parameters_schema or {},
        ui_meta=ui_meta,
        is_active=True,
        created_by=user.id,
    )
    db.add(defn)
    db.commit()
    db.refresh(defn)
    return defn


@router.post("/import-python/analyze", response_model=PythonImportAnalyzeResponse)
def import_python_analyze_llm(
    req: PythonImportAnalyzeRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> PythonImportAnalyzeResponse:
    """LLM: автозаполнение полей импорта и предпросмотр кода по шаблону SmartLMS (без сохранения в БД)."""
    try:
        out = analyze_import(req.source_code, filename=req.filename, db=db)
    except LLMChatError as e:
        msg = str(e)
        if "отключён" in msg:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg) from e
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=msg) from e
    return PythonImportAnalyzeResponse(
        suggested_slug=out["suggested_slug"],
        suggested_title=out["suggested_title"],
        suggested_description=out["suggested_description"],
        suggested_scenario_type=out["suggested_scenario_type"],
        suggested_parameters_schema=out["suggested_parameters_schema"],
        suggested_kwargs_example=out["suggested_kwargs_example"],
        suggested_ui_meta=out["suggested_ui_meta"],
        rewritten_python_preview=out["rewritten_python_preview"],
        llm_findings=out["llm_findings"],
        prompt_version=PROMPT_VERSION,
        llm_provider=effective_llm_provider_label(db),
        truncated=bool(out.get("truncated")),
        truncation_note=str(out.get("truncation_note") or ""),
    )


@router.post("/import-python/debug-llm", response_model=PythonImportDebugLlmResponse)
def import_python_debug_llm(
    req: PythonImportDebugLlmRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> PythonImportDebugLlmResponse:
    """Синтаксис + AST + LLM-отчёт перед финальным импортом."""
    from app.services.app_settings_service import get_bool_setting_db

    if not get_bool_setting_db(db, "python_import.llm_enabled"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="LLM-этап отладки импорта Python отключён (python_import.llm_enabled=false).",
        )
    try:
        out = debug_import(req.compiled_python, req.kwargs_sample or {}, db=db)
    except LLMChatError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e
    return PythonImportDebugLlmResponse(
        syntax_ok=out["syntax_ok"],
        syntax_error=out.get("syntax_error"),
        security_is_safe=out["security_is_safe"],
        security_violations=out["security_violations"],
        security_warnings=out["security_warnings"],
        llm_debug_report=out["llm_debug_report"],
        ready_for_import=out["ready_for_import"],
        ready_blockers=out["ready_blockers"],
        prompt_version=PROMPT_VERSION,
        llm_provider=effective_llm_provider_label(db),
    )


@router.post("/import-python", response_model=PythonScriptImportResponse)
def import_python_scenario(
    req: PythonScriptImportRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> PythonScriptImportResponse:
    """Импортирует Python-скрипт в каталог как динамический сценарий (выполнение через Celery)."""
    try:
        compile(req.compiled_python, f"<import:{req.slug}>", "exec")
    except SyntaxError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "Синтаксическая ошибка в Python", "detail": str(e)},
        ) from e

    security_warnings: list[str] = []
    if req.compiled_python.strip() and not req.skip_security_check:
        report = security_analyzer.analyze(req.compiled_python)
        if not report.is_safe:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error": "Код не прошёл проверку безопасности",
                    "violations": report.violations,
                    "warnings": report.warnings,
                },
            )
        security_warnings = list(report.warnings)

    defn = _upsert_python_script_definition(req, db, admin)

    register_scenario_in_catalog(
        slug=defn.slug,
        title=defn.title,
        description=defn.description,
        category=defn.category,
        scenario_type=defn.scenario_type,
        parameters_schema=defn.parameters_schema or {},
        source="python_import",
    )

    return PythonScriptImportResponse(
        scenario_id=str(defn.id),
        slug=defn.slug,
        title=defn.title,
        url=f"/scenarios/{defn.slug}",
        message=f"Сценарий «{defn.title}» импортирован и доступен в каталоге",
        security_warnings=security_warnings,
    )


def _python_import_ui_meta(description: str, scenario_type: str) -> dict[str, Any]:
    """Тексты каталога + флаги для UI: когда обязательно подключение СДО."""
    desc = (description or "").strip()
    if scenario_type == "api":
        return {
            "sdo_usage": "none",
            "requires_sdo_connection": False,
            "catalog_risk": "info",
            "guide": {
                "summary": desc,
                "prerequisites": (
                    "Сценарий типа API не использует веб-логин Mirapolis; при необходимости задайте поля в parameters_schema."
                ),
                "steps": (
                    "1. При необходимости настройте параметры формы.\n"
                    "2. Запуск: POST /api/scenarios/{slug}/start (DynamicScenarioRunRequest, подключение СДО не требуется)."
                ),
                "warnings": "",
            },
        }
    if scenario_type == "browser":
        return {
            "sdo_usage": "required",
            "requires_sdo_connection": True,
            "catalog_risk": "info",
            "guide": {
                "summary": desc,
                "prerequisites": (
                    "В коде должен быть async run_*(...) и/или класс, наследующий BrowserScenario. "
                    "Нужны веб-логин и пароль в подключении СДО."
                ),
                "steps": (
                    "1. Настройте parameters_schema при необходимости.\n"
                    "2. Выберите подключение СДО и запустите: POST /api/scenarios/{slug}/start (DynamicScenarioRunRequest)."
                ),
                "warnings": "",
            },
        }
    return {
        "sdo_usage": "optional",
        "requires_sdo_connection": True,
        "catalog_risk": "info",
        "guide": {
            "summary": desc,
            "prerequisites": (
                "Гибридный сценарий: уточните в коде, нужен ли Mirapolis; при необходимости задайте подключение СДО."
            ),
            "steps": (
                "1. Настройте parameters_schema при необходимости.\n"
                "2. Запуск: POST /api/scenarios/{slug}/start (DynamicScenarioRunRequest)."
            ),
            "warnings": "",
        },
    }


def _dynamic_run_requires_sdo_connection(meta: dict[str, Any]) -> bool:
    """Сценарии с Playwright вынужденно требуют подключение; API-only — по ui_meta."""
    st = meta.get("scenario_type") or "api"
    if st == "browser":
        return True
    um = meta.get("ui_meta")
    if isinstance(um, dict):
        if um.get("requires_sdo_connection") is False:
            return False
        if um.get("sdo_usage") == "none":
            return False
    return True


# ---------------------------------------------------------------------------
#  Универсальный старт (в т.ч. только из БД: Robin-импорт) — после всех конкретных /…/start
# ---------------------------------------------------------------------------


@router.post("/{slug}/start", response_model=TaskStarted)
def start_dynamic_scenario(
    slug: str,
    body: DynamicScenarioRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> TaskStarted:
    """
    Запуск сценария по slug из реестра или из ``scenario_definitions`` (импорт Robin и др.).
    Для browser-сценариев нужен установленный Playwright.
    """
    meta = get_scenario_with_db(db, slug)
    if not meta:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий недоступен")
    if meta.get("scenario_type") == "browser":
        if importlib.util.find_spec("playwright") is None:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Установите Playwright: pip install '.[browser]' и playwright install chromium",
            )
    needs_sdo = _dynamic_run_requires_sdo_connection(meta)
    if needs_sdo:
        if body.sdo_connection_id is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Для этого сценария нужно подключение СДО (параметр sdo_connection_id).",
            )
        connection_web_creds(db, body.sdo_connection_id)
    elif body.sdo_connection_id is not None:
        connection_web_creds(db, body.sdo_connection_id)
    return _start_scenario_generic(
        slug,
        body,
        db,
        user,
        sdo_connection_id=body.sdo_connection_id,
        scenario_type_override=meta.get("scenario_type"),
    )
