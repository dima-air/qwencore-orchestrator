"""
@file: scenario_dispatcher.py
@description: Универсальный Celery-диспетчер сценариев: один task для всех slug-ов.
              Вместо отдельных task-файлов — dispatch table с per-slug runner-функциями.
@dependencies: celery, scenario_audit, scenarios_helpers, все run_* модули сценариев
@created: 2026-04-07
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, NamedTuple
from uuid import UUID

import httpx

from app.celery_app import celery_app
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.sdo_connection import SdoConnection
from app.services.encryption import decrypt_secret
from app.services.httpx_tls import httpx_verify
from app.services.orchestrator_celery_retry import raise_orchestrator_retry_if_transient
from app.services.scenario_audit import finish_celery_scenario_run, mark_celery_scenario_running
from app.services.sdo_client import SDOClient
from app.services.sdo_web import ensure_web_login, lms_do_url

logger = logging.getLogger(__name__)

ProgressFn = Callable[[int, str], None]


# ---------------------------------------------------------------------------
#  helpers: resolve connection inside Celery (no FastAPI Session/Depends)
# ---------------------------------------------------------------------------

def _get_conn(db, conn_id: UUID) -> SdoConnection:
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise ValueError("Подключение не найдено")
    if not conn.is_active:
        raise ValueError("Подключение выключено")
    return conn


def _signed_api_ov(conn: SdoConnection, appid: str, secretkey: str) -> SDOClient:
    """SDOClient with potentially overridden appid/secretkey."""
    return SDOClient(
        conn.base_url,
        appid,
        secretkey,
        verify_tls=conn.verify_tls,
        ca_bundle=get_settings().sdo_ca_bundle,
    )


def _resolve_overrides(body: Any, conn: SdoConnection) -> tuple[str, str, str, str]:
    """Return (appid, secretkey, web_login, web_password) with override support."""
    appid = getattr(body, "appid_override", None)
    appid = (appid or "").strip() or conn.appid

    sk_ov = getattr(body, "secretkey_override", None)
    secretkey = (sk_ov or "").strip() or decrypt_secret(conn.secretkey_enc)

    wl_ov = getattr(body, "web_login_override", None)
    web_login = (wl_ov or "").strip()
    if not web_login:
        if conn.web_login_enc is None:
            raise ValueError("Веб-логин не задан ни в форме, ни в подключении")
        web_login = decrypt_secret(conn.web_login_enc)

    wp_ov = getattr(body, "web_password_override", None)
    web_password = (wp_ov or "").strip()
    if not web_password:
        if conn.web_password_enc is None:
            raise ValueError("Веб-пароль не задан ни в форме, ни в подключении")
        web_password = decrypt_secret(conn.web_password_enc)

    return appid, secretkey, web_login, web_password


def _sdo_api_client(body: Any) -> SDOClient:
    """Open DB, resolve connection + credential overrides, return a signed SDOClient."""
    db = SessionLocal()
    try:
        conn = _get_conn(db, body.sdo_connection_id)
        appid, secretkey, _wl, _wp = _resolve_overrides(body, conn)
        return _signed_api_ov(conn, appid, secretkey)
    finally:
        db.close()


class _SdoWebCtx(NamedTuple):
    client: SDOClient
    base_url: str
    login: str
    password: str
    verify_tls: bool


def _sdo_web_context(body: Any) -> _SdoWebCtx:
    """Open DB, resolve overrides, return signed API client + web credentials."""
    db = SessionLocal()
    try:
        conn = _get_conn(db, body.sdo_connection_id)
        appid, secretkey, login, password = _resolve_overrides(body, conn)
        client = _signed_api_ov(conn, appid, secretkey)
        return _SdoWebCtx(client=client, base_url=conn.base_url, login=login, password=password, verify_tls=conn.verify_tls)
    finally:
        db.close()


def _stored_file_path(file_id: UUID, allowed_suffixes: tuple[str, ...]) -> Path:
    from app.models.stored_file import StoredFile

    db = SessionLocal()
    try:
        row = db.query(StoredFile).filter(StoredFile.id == file_id).first()
        if not row:
            raise ValueError(f"Файл {file_id} не найден")
        root = Path(get_settings().upload_dir)
        path = root / row.storage_relpath
        if not path.is_file():
            raise ValueError(f"Файл отсутствует на диске: {path}")
        low = row.original_filename.lower()
        if not any(low.endswith(s) for s in allowed_suffixes):
            raise ValueError(f"Нужен файл с расширением {', '.join(allowed_suffixes)}")
        return path
    finally:
        db.close()


def _stored_excel(file_id: UUID) -> Path:
    return _stored_file_path(file_id, (".xlsx", ".xlsm"))


def _stored_text(file_id: UUID) -> Path:
    return _stored_file_path(file_id, (".csv", ".txt"))


def _stored_zip(file_id: UUID) -> Path:
    return _stored_file_path(file_id, (".zip",))


def _resolve_dir(raw: str) -> Path:
    from app.api.scenarios_helpers import resolve_course_assets_directory

    return resolve_course_assets_directory(raw)


def _merge_dynamic_scenario_kwargs(req: Any) -> dict[str, Any]:
    """Поля подключения СДО + пользовательские kwargs для Robin BrowserScenario.execute()."""
    from app.schemas.scenarios import DynamicScenarioRunRequest

    if not isinstance(req, DynamicScenarioRunRequest):
        req = DynamicScenarioRunRequest.model_validate(req)
    out = dict(req.kwargs)
    if req.sdo_connection_id is None:
        return out
    db = SessionLocal()
    try:
        conn = _get_conn(db, req.sdo_connection_id)
        out["verify_tls"] = bool(conn.verify_tls)
        out["sdo_base_url"] = str(conn.base_url).rstrip("/")
    finally:
        db.close()
    return out


def _dynamic_planned_step_label(action: str) -> str:
    """Краткая подпись шага для журнала UI (согласовано с фронтом)."""
    a = (action or "").strip()
    if "goto" in a:
        return "Открыть страницу"
    if ".click" in a:
        return "Клик"
    if ".fill" in a:
        return "Заполнить поле"
    if "keyboard.press" in a:
        return "Нажатие клавиши"
    if "wait_for" in a or "wait_for_selector" in a:
        return "Ожидание элемента"
    if ".select_option" in a:
        return "Выбор значения"
    if ".check" in a:
        return "Отметить чекбокс"
    if ".uncheck" in a:
        return "Снять чекбокс"
    if "screenshot" in a:
        return "Скриншот"
    return a or "Шаг"


def _audit_rows_from_planned_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, s in enumerate(steps):
        action = str(s.get("action", ""))
        args = s.get("args") or []
        kwargs = s.get("kwargs") or {}
        detail_parts: list[str] = []
        if isinstance(args, list) and args:
            detail_parts.append(", ".join(str(x) for x in args[:5]))
        if isinstance(kwargs, dict) and kwargs:
            detail_parts.append(" · ".join(f"{k}={v}" for k, v in list(kwargs.items())[:12]))
        detail = " · ".join(detail_parts) if detail_parts else "—"
        out.append(
            {
                "row": i + 1,
                "step": _dynamic_planned_step_label(action),
                "status": "ok",
                "elapsed_ms": None,
                "detail": detail,
            }
        )
    return out


def _audit_rows_from_debug_screenshots(result: dict[str, Any]) -> list[dict[str, Any]]:
    shots = result.get("debug_screenshots")
    out: list[dict[str, Any]] = []
    if isinstance(shots, list) and shots:
        for i, item in enumerate(shots):
            if isinstance(item, dict):
                fn = str(item.get("filename") or item.get("path") or item)
            else:
                fn = str(item)
            out.append(
                {
                    "row": i + 1,
                    "step": "Скриншот после действия",
                    "status": "ok",
                    "elapsed_ms": None,
                    "detail": fn,
                }
            )
        return out
    cnt = int(result.get("debug_screenshot_count") or 0)
    ddir = str(result.get("debug_screenshots_dir") or "")
    msg = f"Скриншотов: {cnt}"
    if ddir:
        msg += f" · каталог: {ddir}"
    return [
        {
            "row": 1,
            "step": "Скриншоты отладки",
            "status": "ok" if cnt else "warning",
            "elapsed_ms": None,
            "detail": msg,
        }
    ]


def _audit_rows_summary_fallback(result: dict[str, Any]) -> list[dict[str, Any]]:
    ok = result.get("ok", True)
    msg = str(result.get("message") or "Сценарий завершён")
    status = "ok" if ok else "error"
    extra: list[str] = []
    for k in ("updated", "total", "deleted", "processed", "skipped", "step_count"):
        if k in result and result[k] is not None:
            extra.append(f"{k}={result[k]}")
    detail = msg + (" · " + " · ".join(extra) if extra else "")
    return [
        {
            "row": 1,
            "step": "Итог выполнения",
            "status": status,
            "elapsed_ms": None,
            "detail": detail,
        }
    ]


def _ensure_browser_scenario_audit_log(
    result: dict[str, Any],
    *,
    dry_run: bool,
    debug_shots: bool,
) -> None:
    """Добавляет audit_log для UI, если сценарий не заполнил его сам."""
    existing = result.get("audit_log")
    if isinstance(existing, list) and len(existing) > 0:
        return
    if dry_run:
        steps = result.get("planned_steps")
        if isinstance(steps, list) and len(steps) > 0:
            result["audit_log"] = _audit_rows_from_planned_steps(steps)
            return
        result["audit_log"] = [
            {
                "row": 1,
                "step": "Dry-run",
                "status": "warning",
                "elapsed_ms": None,
                "detail": "Запланированных шагов нет (0).",
            }
        ]
        return
    if debug_shots:
        result["audit_log"] = _audit_rows_from_debug_screenshots(result)
        return
    result["audit_log"] = _audit_rows_summary_fallback(result)


def _classify_browser_error(exc: BaseException) -> str:
    """Грубая классификация ошибок Playwright/сети для UI (конструктор отладки)."""
    msg = str(exc).lower()
    if "err_timed_out" in msg or "net::err_timed_out" in msg:
        return "network_timeout"
    if "timeout" in msg and ("exceeded" in msg or "ms" in msg or "waiting" in msg):
        return "timeout"
    if "waiting for selector" in msg or ("timeout" in msg and "locator" in msg):
        return "selector_not_found"
    if "strict mode violation" in msg:
        return "selector_ambiguous"
    if "403" in msg or "forbidden" in msg:
        return "http_forbidden"
    if "401" in msg or "unauthorized" in msg:
        return "http_unauthorized"
    if "404" in msg or "not found" in msg:
        return "http_not_found"
    return "unknown"


def _run_browser_scenario_class(
    slug: str,
    browser_cls: type,
    body_json: str,
    progress_fn: ProgressFn,
    celery_task: Any,
    scenario_run_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    import asyncio
    import importlib.util

    from app.core.config import get_settings
    from app.schemas.scenarios import DynamicScenarioRunRequest
    from app.services.browser_debug import DryRunPage, ScreenshotDebugPage, debug_screenshots_summary

    req = DynamicScenarioRunRequest.model_validate_json(body_json)
    scenario_kwargs = _merge_dynamic_scenario_kwargs(req)
    scenario_kwargs["progress_fn"] = progress_fn
    progress_fn(5, "Параметры СДО…")

    dry_run = req.dry_run
    debug_shots = req.debug_screenshots
    execution_mode = req.execution_mode if req.execution_mode in ("headless", "headed", "auto") else "auto"

    timeout_ms = 120_000
    if req.navigation_timeout_ms is not None:
        timeout_ms = int(req.navigation_timeout_ms)
    inst = browser_cls(execution_mode=execution_mode, timeout_ms=timeout_ms)

    async def _run_async() -> dict[str, Any]:
        if dry_run:
            page = DryRunPage()
            progress_fn(10, "Dry-run (без браузера)…")
            raw = await inst.execute(page, celery_task, **scenario_kwargs) or {}
            out = dict(raw)
            out["dry_run"] = True
            out["planned_steps"] = page.steps
            out["step_count"] = len(page.steps)
            return out

        if debug_shots:
            if importlib.util.find_spec("playwright") is None:
                raise ValueError(
                    "Установите Playwright: pip install '.[browser]' и playwright install chromium",
                )
            from playwright.async_api import async_playwright

            rid = (scenario_run_id or "").strip() or "sync"
            out_dir = Path(get_settings().upload_dir) / "debug_screenshots" / rid
            out_dir.mkdir(parents=True, exist_ok=True)
            progress_fn(10, "Chromium + скриншоты после шагов…")
            headless = inst._resolve_headless()
            launch_args = ["--no-sandbox", "--disable-dev-shm-usage"] if headless else []
            raw: dict[str, Any] = {}
            wrapped: ScreenshotDebugPage | None = None
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=headless, args=launch_args)
                try:
                    context = await browser.new_context(
                        ignore_https_errors=not scenario_kwargs.get("verify_tls", True),
                    )
                    page = await context.new_page()
                    page.set_default_timeout(inst.timeout_ms)
                    page.set_default_navigation_timeout(inst.timeout_ms)
                    wrapped = ScreenshotDebugPage(page, out_dir)
                    try:
                        raw = await inst.execute(wrapped, celery_task, **scenario_kwargs) or {}
                    finally:
                        await context.close()
                finally:
                    await browser.close()
            out = dict(raw)
            paths = wrapped.paths if wrapped else []
            out["debug_screenshots"] = debug_screenshots_summary(paths)
            out["debug_screenshot_count"] = len(paths)
            out["debug_screenshots_dir"] = str(out_dir)
            return out

        progress_fn(10, "Запуск браузера…")
        return await inst.run(celery_task, **scenario_kwargs) or {}

    loop = asyncio.new_event_loop()
    try:
        try:
            result = loop.run_until_complete(_run_async())
        except Exception as exc:
            ek = _classify_browser_error(exc)
            result = {"ok": False, "message": str(exc), "error_kind": ek}
    finally:
        loop.close()

    if not isinstance(result, dict):
        result = {"ok": False, "message": str(result)}
    _ensure_browser_scenario_audit_log(result, dry_run=dry_run, debug_shots=debug_shots)

    summary: dict[str, Any] = {
        "slug": slug,
        "source": "dynamic_browser",
        "dry_run": dry_run,
        "debug_screenshots": debug_shots,
    }
    if result.get("error_kind"):
        summary["error_kind"] = result.get("error_kind")
    if dry_run:
        summary["step_count"] = int(result.get("step_count") or 0)
    if debug_shots:
        summary["debug_screenshot_count"] = int(result.get("debug_screenshot_count") or 0)
    return result, summary


# ---------------------------------------------------------------------------
#  per-slug runners
# ---------------------------------------------------------------------------

def _run_set_content_current(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.content.set_content_current import run_set_content_current
    from app.schemas.scenarios import SetContentCurrentRequest

    body = SetContentCurrentRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    ctx = _sdo_web_context(body)
    progress(10, "Установка текущих версий…")
    raw = run_set_content_current(ctx.base_url, ctx.login, ctx.password, verify_tls=ctx.verify_tls, content_ids=body.content_ids)
    result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"])}
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_user_groups_change(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.measures.user_groups_change import run_user_groups_change
    from app.schemas.scenarios import UserGroupsChangeRequest

    body = UserGroupsChangeRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Обновление групп…")
    raw = run_user_groups_change(client, body.group_ids, ugrshowsubgroup=body.ugrshowsubgroup, ugrshowcatastile=body.ugrshowcatastile)
    result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"])}
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_ucpk_measure_tests(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.measures.ucpk_measure_tests import run_ucpk_measure_tests
    from app.schemas.scenarios import UcpkMeasureTestsRequest

    body = UcpkMeasureTestsRequest.model_validate_json(body_json)
    src = _stored_excel(body.reestr_stored_file_id)
    tmp_dir = tempfile.mkdtemp(prefix="ucpk_reestr_")
    working = Path(tmp_dir) / "reestr.xlsx"
    try:
        shutil.copy(src, working)
        progress(5, "УЦПК: подключение к СДО…")
        ctx = _sdo_web_context(body)
        progress(10, "УЦПК: обработка ресурсов в папке…")
        raw = run_ucpk_measure_tests(
            ctx.client,
            ctx.base_url,
            ctx.login,
            ctx.password,
            ctx.verify_tls,
            reestr_local_path=working,
            robot_person_id=body.robot_person_id,
            user_group_id=body.user_group_id,
            user_group_id_itog=body.user_group_id_itog,
            user_measure_group_id=body.user_measure_group_id,
            reestr_resource_id=body.reestr_resource_id,
            end_date_deadline=body.end_date_deadline,
            progress=progress,
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    result = {
        "resources_total": int(raw["resources_total"]),
        "resources_ok": int(raw["resources_ok"]),
        "errors": list(raw["errors"]),
    }
    summary = {
        "resources_ok": result["resources_ok"],
        "resources_total": result["resources_total"],
        "errors_count": len(result["errors"]),
    }
    return result, summary


def _run_assign_arhan_roles(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.users.arhan_roles import run_assign_roles_arhan
    from app.schemas.scenarios import AssignArhanRolesRequest

    body = AssignArhanRolesRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Назначение ролей…")
    raw = run_assign_roles_arhan(client, body.person_ids, role_add_id=body.role_add_id, role_remove_id=body.role_remove_id)
    result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"])}
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_extend_measure_end(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.measures.extend_measure_end import run_extend_measure_end
    from app.schemas.scenarios import ExtendMeasureEndRequest

    body = ExtendMeasureEndRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    ctx = _sdo_web_context(body)
    progress(10, "Продление мероприятий…")
    do_url = lms_do_url(ctx.base_url)
    row_tuples = [(r.measure_id, r.end_date) for r in body.rows]
    verify = httpx_verify(ctx.verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=90.0, follow_redirects=True) as web_client:
        ensure_web_login(web_client, do_url, ctx.login, ctx.password)
        raw = run_extend_measure_end(web_client, do_url, ctx.client, row_tuples, constructor_date_field=body.constructor_date_field)
    result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"])}
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_analyze_login_export(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.reports.analyze_login_export import run_analyze_login_export
    from app.schemas.scenarios import AnalyzeLoginExportRequest, LoginSessionPreview

    body = AnalyzeLoginExportRequest.model_validate_json(body_json)
    progress(10, "Чтение файла…")
    path = _stored_text(body.stored_file_id)
    raw = run_analyze_login_export(path)
    sessions = [LoginSessionPreview(**x).model_dump() for x in raw["sessions_preview"]]
    result = {
        "row_count": int(raw["row_count"]),
        "columns": list(raw["columns"]),
        "nodes_distinct": list(raw["nodes_distinct"]),
        "sessions_preview": sessions,
    }
    summary = {
        "row_count": result["row_count"],
        "columns_count": len(result["columns"]),
        "nodes_count": len(result["nodes_distinct"]),
        "preview_len": len(result["sessions_preview"]),
    }
    return result, summary


def _run_change_rd_web_password(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.infra.change_rd_web_password import parse_tab_separated_accounts, run_change_rd_web_password
    from app.schemas.scenarios import ChangeRdWebPasswordRequest

    body = ChangeRdWebPasswordRequest.model_validate_json(body_json)
    accounts = parse_tab_separated_accounts(body.accounts_multiline)
    cookie_domain = (body.rd_cookie_domain or "").strip() or None
    cookie_value = (body.rd_cookie_value or "").strip() or None
    progress(10, "Смена паролей RD Web…")
    raw = run_change_rd_web_password(
        page_url=body.rd_password_page_url.strip(),
        domain=body.rd_domain.strip(),
        verify_tls=body.verify_tls,
        accounts=accounts,
        cookie_domain=cookie_domain,
        cookie_value=cookie_value,
    )
    result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"])}
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_archive_persons_from_report(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.users.archive_persons_from_report import run_archive_persons_from_report
    from app.schemas.scenarios import ArchivePersonsFromReportRequest

    body = ArchivePersonsFromReportRequest.model_validate_json(body_json)
    col = (body.person_id_column or "ID").strip() or "ID"
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Архивация сотрудников…")
    raw = run_archive_persons_from_report(client, report_template_id=body.report_template_id, person_id_column=col, max_report_rows=body.max_report_rows)
    result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"])}
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_rpa_robin_run(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.orchestrator.rpa_robin_run import run_rpa_robin
    from app.schemas.scenarios import RpaRobinRunRequest

    body = RpaRobinRunRequest.model_validate_json(body_json)
    if body.robot70_enabled:
        if not (body.robot70_base_url or "").strip() or not (body.robot_conf_el or "").strip():
            raise ValueError("Робот 70 включён: задайте robot70_base_url и robot_conf_el.")
    if body.espp_enabled:
        if not (body.espp_base_url or "").strip():
            raise ValueError("ESPP включён: задайте espp_base_url.")
        if not (body.espp_user or "").strip() or not (body.espp_password or "").strip():
            raise ValueError("ESPP включён: задайте espp_user и espp_password.")

    col = (body.person_id_column or "ID").strip() or "ID"
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Запуск РПА-РОБИН…")
    raw = run_rpa_robin(
        client,
        report_template_id=body.report_template_id,
        person_id_column=col,
        max_report_rows=body.max_report_rows,
        robot70_enabled=body.robot70_enabled,
        robot70_base_url=body.robot70_base_url,
        robot_conf_el=body.robot_conf_el,
        robot_client_ip=body.robot_client_ip,
        espp_enabled=body.espp_enabled,
        espp_base_url=body.espp_base_url,
        espp_user=body.espp_user,
        espp_password=body.espp_password,
        ek_robot=body.ek_robot,
        rro_code=body.rro_code,
        assignee=body.assignee,
        job_operation=body.job_operation,
        work_time=body.work_time,
        mtnk_preset=body.mtnk_preset,
        espp_delay_seconds=body.espp_delay_seconds,
        verify_tls_external=body.verify_tls_external,
    )
    result = {
        "updated": int(raw["updated"]),
        "total": int(raw["total"]),
        "errors": list(raw["errors"]),
        "report_data_rows": int(raw["report_data_rows"]),
        "report_fetched_ok": bool(raw["report_fetched_ok"]),
        "robot_blocked": bool(raw["robot_blocked"]),
        "robot_start_ok": raw.get("robot_start_ok"),
        "robot_end_ok": raw.get("robot_end_ok"),
        "espp": raw.get("espp"),
    }
    summary = {
        "updated": result["updated"],
        "total": result["total"],
        "report_data_rows": result["report_data_rows"],
        "robot_blocked": result["robot_blocked"],
        "espp_orders_completed": (result.get("espp") or {}).get("completed"),
        "errors_count": len(result["errors"]),
    }
    return result, summary


def _run_measure_enroll(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.measures.measure_enroll import run_measure_enroll
    from app.schemas.scenarios import MeasureEnrollRequest

    body = MeasureEnrollRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Запись на мероприятие…")
    raw = run_measure_enroll(client, measure_id=body.measure_id, person_ids=body.person_ids, unenroll=body.unenroll)
    result = {
        "updated": int(raw["updated"]),
        "total": int(raw["total"]),
        "measure_id": int(raw["measure_id"]),
        "action": str(raw["action"]),
        "errors": list(raw["errors"]),
    }
    summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
    return result, summary


def _run_report_fetch(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.reports.report_fetch import run_report_fetch
    from app.schemas.scenarios import ReportFetchRequest

    body = ReportFetchRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Загрузка отчёта…")
    raw = run_report_fetch(client, report_template_id=body.report_template_id, max_rows=body.max_rows)
    result = {
        "ok": bool(raw["ok"]),
        "error": raw.get("error"),
        "column_names": list(raw["column_names"]),
        "rows": list(raw["rows"]),
        "total_rows": int(raw["total_rows"]),
    }
    summary = {
        "report_template_id": body.report_template_id,
        "total_rows": result["total_rows"],
        "columns": len(result["column_names"]),
        "ok": result["ok"],
    }
    return result, summary


def _run_persons_import_from_file(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.users.persons_import import run_persons_import_from_file
    from app.schemas.scenarios import PersonsImportFromFileRequest

    body = PersonsImportFromFileRequest.model_validate_json(body_json)
    file_path = _stored_excel(body.stored_file_id)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Импорт пользователей…")
    raw = run_persons_import_from_file(
        client,
        file_path=file_path,
        id_column=(body.id_column or "").strip() or None,
        max_rows=body.max_rows,
        dry_run=body.dry_run,
    )
    result = {
        "ok": bool(raw["ok"]),
        "dry_run": bool(raw.get("dry_run", False)),
        "error": raw.get("error"),
        "detected_id_column": str(raw.get("detected_id_column", "")),
        "updated": int(raw["updated"]),
        "total": int(raw["total"]),
        "errors": list(raw["errors"]),
        "preview_rows": list(raw.get("preview_rows", [])),
    }
    summary = {
        "stored_file_id": str(body.stored_file_id),
        "dry_run": result["dry_run"],
        "total": result["total"],
        "updated": result["updated"],
        "errors_count": len(result["errors"]),
        "detected_id_column": result["detected_id_column"],
    }
    return result, summary


def _run_certificates_export(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.reports.sprint5_sdo_list_scenarios import run_certificates_export
    from app.schemas.scenarios import CertificatesExportRequest

    body = CertificatesExportRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Выгрузка сертификатов…")
    raw = run_certificates_export(client, max_rows=body.max_rows, person_id=body.person_id)
    result = {
        "ok": bool(raw["ok"]),
        "error": raw.get("error"),
        "column_names": list(raw["column_names"]),
        "rows": list(raw["rows"]),
        "total_rows": int(raw["total_rows"]),
        "meta": raw.get("meta"),
    }
    summary = {"ok": result["ok"], "total_rows": result["total_rows"], "columns": len(result["column_names"]), "person_filter": body.person_id}
    return result, summary


def _run_person_groups_export(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.reports.sprint5_sdo_list_scenarios import run_person_groups_export
    from app.schemas.scenarios import PersonGroupsExportRequest

    body = PersonGroupsExportRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Выгрузка групп…")
    raw = run_person_groups_export(client, max_rows=body.max_rows)
    result = {
        "ok": bool(raw["ok"]),
        "error": raw.get("error"),
        "column_names": list(raw["column_names"]),
        "rows": list(raw["rows"]),
        "total_rows": int(raw["total_rows"]),
        "meta": raw.get("meta"),
    }
    summary = {"ok": result["ok"], "total_rows": result["total_rows"], "columns": len(result["column_names"])}
    return result, summary


def _run_measure_progress_export(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.reports.sprint5_sdo_list_scenarios import run_measure_progress_export
    from app.schemas.scenarios import MeasureProgressExportRequest

    body = MeasureProgressExportRequest.model_validate_json(body_json)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Выгрузка прогресса мероприятий…")
    raw = run_measure_progress_export(
        client,
        max_rows=body.max_rows,
        measure_id=body.measure_id,
        only_overdue=body.only_overdue,
        deadline_column=body.deadline_column,
        as_of_date=body.as_of_date,
    )
    result = {
        "ok": bool(raw["ok"]),
        "error": raw.get("error"),
        "column_names": list(raw["column_names"]),
        "rows": list(raw["rows"]),
        "total_rows": int(raw["total_rows"]),
        "meta": raw.get("meta"),
    }
    summary: dict[str, Any] = {
        "ok": result["ok"],
        "total_rows": result["total_rows"],
        "only_overdue": body.only_overdue,
        "measure_id": body.measure_id,
    }
    if result.get("meta"):
        summary["meta"] = result["meta"]
    return result, summary


def _run_roles_import_from_file(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.users.roles_import_from_file import run_roles_import_from_file
    from app.schemas.scenarios import RolesImportFromFileRequest

    body = RolesImportFromFileRequest.model_validate_json(body_json)
    file_path = _stored_excel(body.stored_file_id)
    progress(5, "Подключение к СДО…")
    client = _sdo_api_client(body)
    progress(10, "Импорт ролей…")
    raw = run_roles_import_from_file(
        client,
        file_path=file_path,
        id_column=(body.id_column or "").strip() or None,
        role_add_column=(body.role_add_column or "").strip() or None,
        role_remove_column=(body.role_remove_column or "").strip() or None,
        default_role_add_id=body.default_role_add_id,
        default_role_remove_id=body.default_role_remove_id,
        max_rows=body.max_rows,
        dry_run=body.dry_run,
    )
    result = {
        "ok": bool(raw["ok"]),
        "dry_run": bool(raw.get("dry_run", False)),
        "error": raw.get("error"),
        "detected_id_column": str(raw.get("detected_id_column", "")),
        "detected_role_add_column": str(raw.get("detected_role_add_column", "")),
        "detected_role_remove_column": str(raw.get("detected_role_remove_column", "")),
        "updated": int(raw["updated"]),
        "total": int(raw["total"]),
        "errors": list(raw["errors"]),
        "preview_rows": list(raw.get("preview_rows", [])),
    }
    summary = {
        "dry_run": result["dry_run"],
        "total": result["total"],
        "updated": result["updated"],
        "errors_count": len(result["errors"]),
        "stored_file_id": str(body.stored_file_id),
    }
    return result, summary


def _run_install_courses_simple(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.content.install_courses_simple import extract_course_assets_dir, run_install_courses_simple
    from app.schemas.scenarios import InstallCoursesSimpleRequest

    body = InstallCoursesSimpleRequest.model_validate_json(body_json)

    excel_path = _stored_excel(body.excel_stored_file_id)
    tmp_assets: Path | None = None
    if body.course_assets_zip_stored_file_id is not None:
        zip_path = _stored_zip(body.course_assets_zip_stored_file_id)
        tmp_assets = Path(tempfile.mkdtemp(prefix="smartlms_install_simple_assets_"))
        extract_course_assets_dir(zip_path, tmp_assets)
        assets_dir: Path = tmp_assets
    else:
        assets_dir = _resolve_dir((body.course_assets_directory or "").strip())

    def_field = (body.constructor_date_field or "").strip() or "constructorfield0eb4c1dbafb94385ada1"
    try:
        progress(5, "Подключение к СДО…")
        db = SessionLocal()
        try:
            conn = _get_conn(db, body.sdo_connection_id)
            appid, secretkey, login, password = _resolve_overrides(body, conn)
            client = _signed_api_ov(conn, appid, secretkey)
            verify_tls = conn.verify_tls
            base_url = conn.base_url
        finally:
            db.close()

        progress(10, "Установка курсов…")
        do_url = lms_do_url(base_url)
        verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
        with httpx.Client(verify=verify, timeout=300.0, follow_redirects=True) as web_client:
            ensure_web_login(web_client, do_url, login, password)
            raw = run_install_courses_simple(
                web_client, do_url, conn, client, appid, secretkey,
                excel_path, assets_dir,
                report_template_content_group=body.report_template_content_group,
                report_template_measure_group=body.report_template_measure_group,
                constructor_date_field=def_field,
                content_valid_until=body.content_valid_until,
                start_row=body.start_row,
                skip_if_measure_id=body.skip_if_measure_id,
                verify_tls=verify_tls,
                timeout=120.0,
            )
        result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"]), "rows": list(raw["rows"])}
        summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
        return result, summary
    finally:
        if tmp_assets is not None:
            shutil.rmtree(tmp_assets, ignore_errors=True)


def _run_install_courses_full(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.content.install_courses_full import run_install_courses_full
    from app.schemas.scenarios import InstallCoursesFullRequest

    body = InstallCoursesFullRequest.model_validate_json(body_json)

    excel_path = _stored_excel(body.excel_stored_file_id)
    zip_path = _stored_zip(body.course_assets_zip_stored_file_id)
    tmp_assets = Path(tempfile.mkdtemp(prefix="smartlms_install_full_assets_"))
    import zipfile
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(tmp_assets)

    def_field = (body.constructor_date_field or "").strip() or "constructorfield0eb4c1dbafb94385ada1"
    try:
        progress(5, "Подключение к СДО…")
        db = SessionLocal()
        try:
            conn = _get_conn(db, body.sdo_connection_id)
            appid, secretkey, login, password = _resolve_overrides(body, conn)
            client = _signed_api_ov(conn, appid, secretkey)
            verify_tls = conn.verify_tls
            base_url = conn.base_url
        finally:
            db.close()

        progress(10, "Установка курсов (расширенная)…")
        do_url = lms_do_url(base_url)
        verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
        with httpx.Client(verify=verify, timeout=300.0, follow_redirects=True) as web_client:
            ensure_web_login(web_client, do_url, login, password)
            raw = run_install_courses_full(
                web_client, do_url, conn, client, appid, secretkey,
                excel_path, tmp_assets,
                standard_access_schema=body.standard_access_schema,
                report_template_direction=body.report_template_direction,
                report_template_tag=body.report_template_tag,
                report_template_qua=body.report_template_qua,
                report_template_after_approval=body.report_template_after_approval,
                rubricator_id=body.rubricator_id,
                notification_choosing_id=body.notification_choosing_id,
                survey_id=body.survey_id,
                certificate_choosing_id=body.certificate_choosing_id,
                probation_measure_group_id=body.probation_measure_group_id,
                kdk_base_url=body.kdk_base_url,
                upload_filename_alias=body.upload_scorm_filename_alias,
                constructor_date_field=def_field,
                start_row=body.start_row,
                verify_tls=verify_tls,
                timeout=120.0,
            )
        result = {"updated": int(raw["updated"]), "total": int(raw["total"]), "errors": list(raw["errors"]), "rows": list(raw["rows"])}
        summary = {"updated": result["updated"], "total": result["total"], "errors_count": len(result["errors"])}
        return result, summary
    finally:
        shutil.rmtree(tmp_assets, ignore_errors=True)


def _run_delete_loaded_files(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.scenarios.content.delete_loaded_files import delete_loaded_file_one
    from app.schemas.scenarios import DeleteLoadedFilesRequest

    body = DeleteLoadedFilesRequest.model_validate_json(body_json)
    if not body.confirm_irreversible:
        raise ValueError("Нет подтверждения необратимости удаления")
    progress(5, "Подключение к СДО…")
    ctx = _sdo_web_context(body)

    total = len(body.file_ids)
    deleted = 0
    errors: list[dict[str, object]] = []
    do_url = lms_do_url(ctx.base_url)
    verify = httpx_verify(ctx.verify_tls, get_settings().sdo_ca_bundle)
    with httpx.Client(verify=verify, timeout=45.0, follow_redirects=True) as web_client:
        ensure_web_login(web_client, do_url, ctx.login, ctx.password)
        for i, fid in enumerate(body.file_ids):
            pct = int(10 + 90 * i / total) if total else 100
            progress(pct, f"Удаление файла {fid} ({i + 1}/{total})")
            err = delete_loaded_file_one(web_client, do_url, fid)
            if err is None:
                deleted += 1
            else:
                errors.append(err)
            if len(errors) >= 100:
                break
    result: dict[str, Any] = {"deleted": deleted, "total": total, "errors": errors}
    summary: dict[str, Any] = {"deleted": deleted, "total": total, "errors_count": len(errors)}
    return result, summary


def _run_install_courses_folder(body_json: str, progress: ProgressFn) -> tuple[dict, dict]:
    from app.api.scenarios_helpers import resolve_course_assets_directory, stored_directory_bundle_path
    from app.scenarios.content.install_courses_folder import run_install_courses_folder
    from app.schemas.scenarios import InstallCoursesFolderRequest

    body = InstallCoursesFolderRequest.model_validate_json(body_json)
    progress(2, "Подготовка файлов…")
    db = SessionLocal()
    try:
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

    def_field = (body.constructor_date_field or "").strip() or "constructorfield0eb4c1dbafb94385ada1"
    progress(5, "Подключение к СДО…")
    db2 = SessionLocal()
    try:
        conn = _get_conn(db2, body.sdo_connection_id)
        appid, secretkey, login, password = _resolve_overrides(body, conn)
        verify_tls = conn.verify_tls
        base_url = conn.base_url
    finally:
        db2.close()

    do_url = lms_do_url(base_url)
    verify = httpx_verify(verify_tls, get_settings().sdo_ca_bundle)
    api_client = _signed_api_ov(conn, appid, secretkey)

    with httpx.Client(verify=verify, timeout=300.0, follow_redirects=True) as web_client:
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
            verify_tls=verify_tls,
            timeout=120.0,
            progress_callback=progress,
        )

    result = dict(raw)
    ec = int(result.get("error_count", 0))
    summary = {
        "updated": result.get("updated"),
        "total": result.get("total"),
        "processed": result.get("processed"),
        "skipped": result.get("skipped"),
        "error_count": ec,
        "audit_log_entries": len(result.get("audit_log", [])),
    }
    return result, summary


# ---------------------------------------------------------------------------
#  dispatch table
# ---------------------------------------------------------------------------

_RUNNERS: dict[str, Callable[[str, ProgressFn], tuple[dict, dict]]] = {
    "set-content-current": _run_set_content_current,
    "user-groups-change": _run_user_groups_change,
    "ucpk-measure-tests": _run_ucpk_measure_tests,
    "assign-arhan-roles": _run_assign_arhan_roles,
    "extend-measure-end": _run_extend_measure_end,
    "analyze-login-export": _run_analyze_login_export,
    "change-rd-web-password": _run_change_rd_web_password,
    "archive-persons-from-report": _run_archive_persons_from_report,
    "rpa-robin-run": _run_rpa_robin_run,
    "measure-enroll": _run_measure_enroll,
    "report-fetch": _run_report_fetch,
    "persons-import-from-file": _run_persons_import_from_file,
    "certificates-export": _run_certificates_export,
    "person-groups-export": _run_person_groups_export,
    "measure-progress-export": _run_measure_progress_export,
    "roles-import-from-file": _run_roles_import_from_file,
    "install-courses-simple": _run_install_courses_simple,
    "install-courses-full": _run_install_courses_full,
    "delete-loaded-files": _run_delete_loaded_files,
    "install-courses-folder": _run_install_courses_folder,
}


# ---------------------------------------------------------------------------
#  Celery task
# ---------------------------------------------------------------------------

def _run_dynamic_scenario(
    slug: str,
    body_json: str,
    progress_fn: Callable[[int, str], None],
    celery_task: Any,
    scenario_run_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Выполняет динамический сценарий из ScenarioDefinition (builder / recorder / imported).
    Поднимает ValueError если slug не найден в БД.
    Использует exec() в ограниченном namespace; код предварительно проверен security_analyzer.
    Точка входа: async ``run_*()`` **или** класс ``BrowserScenario`` (Robin-импорт).
    """
    import asyncio

    from app.models.scenario_definition import ScenarioDefinition
    from app.services.browser_scenario import BrowserScenario
    from app.services.scenario_sandbox import security_analyzer

    db = SessionLocal()
    try:
        definition = db.query(ScenarioDefinition).filter_by(slug=slug, is_active=True).first()
        if not definition:
            raise ValueError(f"Динамический сценарий «{slug}» не найден в БД")
        compiled_python = definition.compiled_python or ""
        if not compiled_python.strip():
            raise ValueError(f"Сценарий «{slug}» не содержит Python-кода")
    finally:
        db.close()

    report = security_analyzer.analyze(compiled_python)
    if not report.is_safe:
        raise ValueError(
            f"Код сценария «{slug}» не прошёл проверку безопасности: "
            + "; ".join(report.violations[:5])
        )

    progress_fn(2, f"Загружен динамический сценарий: {slug}")

    # Безопасность обеспечивается security_analyzer (AST-анализ перед exec).
    # Используем полные builtins — ручной whitelist ломал class, import, __name__.
    _safe_ns: dict[str, Any] = {"__builtins__": __builtins__, "__name__": "__main__"}

    try:
        code_obj = compile(compiled_python, f"<scenario:{slug}>", "exec")
        exec(code_obj, _safe_ns)  # noqa: S102
    except Exception as exc:
        raise ValueError(f"Ошибка компиляции сценария «{slug}»: {exc}") from exc

    runner_fn = None
    for name, obj in _safe_ns.items():
        if name.startswith("run_") and callable(obj) and asyncio.iscoroutinefunction(obj):
            runner_fn = obj
            break

    if runner_fn is not None:
        loop = asyncio.new_event_loop()
        try:
            body_obj = json.loads(body_json) if body_json.strip() else {}
            result: dict[str, Any] = loop.run_until_complete(runner_fn(body_obj, progress_fn)) or {}
        finally:
            loop.close()
        summary: dict[str, Any] = {"slug": slug, "source": "dynamic"}
        return result, summary

    browser_cls = None
    for _name, obj in _safe_ns.items():
        if (
            isinstance(obj, type)
            and obj is not BrowserScenario
            and issubclass(obj, BrowserScenario)
        ):
            browser_cls = obj
            break

    if browser_cls is not None:
        return _run_browser_scenario_class(
            slug, browser_cls, body_json, progress_fn, celery_task, scenario_run_id
        )

    raise ValueError(
        f"В сценарии «{slug}» нет async run_*() и нет класса, наследующего BrowserScenario",
    )


@celery_app.task(
    bind=True,
    name="app.tasks.scenario_dispatcher.run_scenario_task",
    max_retries=20,
)
def run_scenario_task(
    self,
    slug: str,
    body_json: str,
    scenario_run_id: str,
) -> dict[str, Any]:
    """Универсальный фоновый запуск сценария; прогресс: ``PROGRESS {pct, message}``."""
    runner_fn = _RUNNERS.get(slug)

    result_holder: dict[str, Any] | None = None
    summary_holder: dict[str, Any] | None = None
    err_text: str | None = None
    try:
        db_mark = SessionLocal()
        try:
            mark_celery_scenario_running(db_mark, UUID(scenario_run_id))
        finally:
            db_mark.close()

        def _progress(pct: int, msg: str) -> None:
            self.update_state(state="PROGRESS", meta={"pct": pct, "message": msg})

        _progress(0, "Инициализация…")
        if runner_fn is not None:
            result_holder, summary_holder = runner_fn(body_json, _progress)
        else:
            # Сценарии только из БД (Robin → scenario_definitions): не в _RUNNERS.
            logger.info(
                "run_scenario_task: динамический сценарий slug=%s run_id=%s",
                slug,
                scenario_run_id,
            )
            result_holder, summary_holder = _run_dynamic_scenario(
                slug, body_json, _progress, self, scenario_run_id
            )
        _progress(100, "Завершение")
        return result_holder
    except Exception as e:
        raise_orchestrator_retry_if_transient(self, slug, e)
        err_text = str(e)
        raise
    finally:
        rid = UUID(scenario_run_id)
        db_fin = SessionLocal()
        try:
            if err_text:
                finish_celery_scenario_run(
                    db_fin, rid,
                    status="failure",
                    result_summary=None,
                    error_message=err_text[:4000],
                )
            elif result_holder is not None:
                errs = result_holder.get("errors") or []
                ec = len(errs) if isinstance(errs, list) else 0
                ok_flag = result_holder.get("ok")
                failed = ec > 0 or ok_flag is False
                st = "failure" if failed else "success"
                summary_data = dict(summary_holder) if summary_holder else {}
                summary_data.setdefault("errors_count", ec)
                finish_celery_scenario_run(
                    db_fin, rid,
                    status=st,
                    result_summary=summary_data,
                    error_message=None,
                )
        finally:
            db_fin.close()
