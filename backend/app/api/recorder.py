"""
@file: recorder.py
@description: API сессий рекордера сценариев (шаги Playwright, анализ страницы, сохранение в каталог).
@dependencies: scenario_recorder, app_structure_parser, recorder_browser
@created: 2026-04-08
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.db.session import SessionLocal
from app.models.recording_session import RecordingSession
from app.models.scenario_definition import ScenarioDefinition
from app.models.user import User
from app.services.app_settings_service import get_bool_setting, get_int_setting
from app.services.app_structure_parser import ApplicationStructureParser
from app.services.audit_log import AuditAction, get_audit_logger
from app.services.recorder_browser import (
    recorder_browser_manager,
    replay_recorded_steps,
    sanitize_replay_results_for_response,
)
from app.services.scenario_recorder import recorder_service

logger = logging.getLogger(__name__)


def _require_recorder_enabled(db: Session) -> None:
    if not get_bool_setting(db, "recorder.enabled", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Рекордер отключён в настройках (recorder.enabled).",
        )


def _enforce_recorder_max_duration(db: Session, row: RecordingSession) -> None:
    if row.status != "recording":
        return
    max_min = get_int_setting(db, "recorder.max_session_duration_min", 30)
    if max_min <= 0:
        return
    sa = row.started_at
    if sa is None:
        return
    if sa.tzinfo is None:
        sa = sa.replace(tzinfo=UTC)
    if (datetime.now(UTC) - sa).total_seconds() > max_min * 60:
        raise HTTPException(
            status_code=status.HTTP_408_REQUEST_TIMEOUT,
            detail="Превышена длительность сессии (recorder.max_session_duration_min). Остановите запись.",
        )

router = APIRouter(prefix="/recorder", tags=["recorder"])

_structure_parser = ApplicationStructureParser()


# ---------------------------------------------------------------------------
# Схемы
# ---------------------------------------------------------------------------


class RecorderSessionStart(BaseModel):
    target_url: str = Field(..., min_length=8, max_length=500)
    mode: str = Field(default="both", description="record | analyze | both | autorun")
    headed: bool = Field(default=True, description="Показывать окно Chromium (на сервере с DISPLAY / Xvfb)")
    verify_tls: bool = True


class RecorderSessionOut(BaseModel):
    id: str
    session_id: str
    target_url: str
    status: str
    mode: str
    recorded_steps: list[dict[str, Any]] | None
    page_analysis: dict[str, Any] | None
    generated_code: str | None
    suggested_schema: dict[str, Any] | None
    saved_scenario_id: str | None
    saved_scenario_slug: str | None = None
    saved_scenario_title: str | None = None
    recording_artifact: dict[str, Any] | None = None
    started_at: str | None
    stopped_at: str | None
    screenshots: list[dict[str, Any]] | None = None
    total_steps: int = 0
    error_message: str | None = None
    browser_pid: int | None = None


class RecorderSessionListItem(BaseModel):
    id: str
    session_id: str
    target_url: str
    status: str
    mode: str
    total_steps: int
    started_at: str | None


class RecorderStepIn(BaseModel):
    action_description: str = ""
    playwright_code: str = ""
    kind: str = "web_ui"
    a11y_snapshot: dict[str, Any] | list[Any] | str | None = Field(
        default=None,
        description="Опционально: снимок accessibility tree (объект, массив или строка JSON/текст) для артефакта реплея.",
    )


class AnalyzeUrlBody(BaseModel):
    url: str = Field(..., min_length=8, max_length=500)
    verify_tls: bool = True


class AnalyzeSessionBody(BaseModel):
    """URL по умолчанию — target_url сессии."""

    url: str | None = Field(default=None, max_length=500)
    verify_tls: bool = True


class SaveScenarioBody(BaseModel):
    slug: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=255)


class SaveScenarioOut(BaseModel):
    scenario_id: str
    slug: str
    title: str


class ScreenshotBody(BaseModel):
    persist: bool = Field(default=True, description="Сохранить снимок в сессии")
    full_page: bool = False


class ScreenshotOut(BaseModel):
    image: str
    timestamp: str


class ExecuteStepBody(BaseModel):
    playwright_code: str = Field(..., min_length=1, max_length=50_000)


class AutoRunBody(BaseModel):
    headed: bool = False
    verify_tls: bool = True


class RecorderArtifactPut(BaseModel):
    ui_notes: str | None = None
    candidate_parameters: dict[str, Any] | None = None
    playback_reports: list[Any] | None = None
    steps_enriched: list[dict[str, Any]] | None = None


class RecorderBuilderDraftOut(BaseModel):
    session_id: str
    suggested_slug: str
    title: str
    scenario_type: str
    definition_json: dict[str, Any]
    compiled_python: str
    parameters_schema: dict[str, Any]


def _session_out(db: Session, row: Any) -> RecorderSessionOut:
    slug_out: str | None = getattr(row, "saved_scenario_slug", None)
    title_out: str | None = getattr(row, "saved_scenario_title", None)
    if row.saved_scenario_id and (not slug_out or not title_out):
        sd = (
            db.query(ScenarioDefinition)
            .filter(ScenarioDefinition.id == row.saved_scenario_id)
            .first()
        )
        if sd:
            slug_out = slug_out or sd.slug
            title_out = title_out or sd.title
    return RecorderSessionOut(
        id=str(row.id),
        session_id=row.session_id,
        target_url=row.target_url,
        status=row.status,
        mode=row.mode,
        recorded_steps=row.recorded_steps,
        page_analysis=row.page_analysis,
        generated_code=row.generated_code,
        suggested_schema=row.suggested_schema,
        saved_scenario_id=str(row.saved_scenario_id) if row.saved_scenario_id else None,
        saved_scenario_slug=slug_out,
        saved_scenario_title=title_out,
        recording_artifact=dict(row.recording_artifact) if getattr(row, "recording_artifact", None) else None,
        started_at=row.started_at.isoformat() if row.started_at else None,
        stopped_at=row.stopped_at.isoformat() if row.stopped_at else None,
        screenshots=row.screenshots,
        total_steps=getattr(row, "total_steps", 0) or 0,
        error_message=row.error_message,
        browser_pid=row.browser_pid,
    )


# ---------------------------------------------------------------------------
# Эндпоинты — список до /sessions/{id}
# ---------------------------------------------------------------------------


@router.get("/sessions", response_model=list[RecorderSessionListItem], summary="История сессий рекордера")
def list_recorder_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[RecorderSessionListItem]:
    rows = recorder_service.list_sessions(db, limit=limit, offset=offset)
    return [
        RecorderSessionListItem(
            id=str(r.id),
            session_id=r.session_id,
            target_url=r.target_url,
            status=r.status,
            mode=r.mode,
            total_steps=getattr(r, "total_steps", 0) or len(r.recorded_steps or []),
            started_at=r.started_at.isoformat() if r.started_at else None,
        )
        for r in rows
    ]


@router.post("/sessions/start", response_model=RecorderSessionOut, status_code=status.HTTP_201_CREATED)
async def start_recorder_session(
    body: RecorderSessionStart,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> RecorderSessionOut:
    _require_recorder_enabled(db)
    row = recorder_service.start_session(
        db,
        target_url=body.target_url,
        mode=body.mode,
        user_id=admin.id,
    )

    if row.mode in ("record", "both"):

        def on_step(sid: str, data: dict[str, Any]) -> None:
            ldb = SessionLocal()
            try:
                recorder_service.append_step(
                    ldb,
                    sid,
                    action_description=data.get("action_description", ""),
                    playwright_code=data.get("playwright_code", ""),
                    kind=str(data.get("kind", "auto_capture")),
                    a11y_snapshot=data.get("a11y_snapshot"),
                )
            except Exception as ex:
                logger.warning("recorder append_step: %s", ex)
            finally:
                ldb.close()

        try:
            meta = await recorder_browser_manager.start(
                row.session_id,
                row.target_url,
                headed=body.headed,
                verify_tls=body.verify_tls,
                on_step=on_step,
            )
            recorder_service.set_browser_pid(db, row.session_id, meta.get("browser_pid"))
        except Exception as e:
            logger.exception("recorder browser start")
            recorder_service.mark_session_error(db, row.session_id, str(e))
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(e),
            ) from e

    db.refresh(row)
    get_audit_logger(db).log(
        AuditAction.RECORDER_START,
        user_id=admin.id,
        resource_type="recording_session",
        resource_id=row.session_id,
        details={"target_url": row.target_url[:200], "mode": row.mode},
    )
    return _session_out(db, row)


@router.get("/sessions/{session_id}/artifact", summary="Артефакт записи v2 (заметки, шаги, отчёты)")
def get_recorder_artifact(
    session_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    row = recorder_service.get_by_session_id(db, session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    art = recorder_service.get_recording_artifact(db, session_id)
    return art or {}


@router.put("/sessions/{session_id}/artifact", summary="Обновить артефакт записи v2")
def put_recorder_artifact(
    session_id: str,
    body: RecorderArtifactPut,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    _require_recorder_enabled(db)
    payload = body.model_dump(exclude_unset=True)
    try:
        recorder_service.set_recording_artifact(db, session_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return recorder_service.get_recording_artifact(db, session_id) or {}


@router.get(
    "/sessions/{session_id}/builder-draft",
    response_model=RecorderBuilderDraftOut,
    summary="Черновик для конструктора сценариев (код рекордера)",
)
def get_recorder_builder_draft(
    session_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RecorderBuilderDraftOut:
    try:
        data = recorder_service.build_builder_draft_payload(db, session_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return RecorderBuilderDraftOut(**data)


@router.get("/sessions/{session_id}", response_model=RecorderSessionOut)
def get_recorder_session(
    session_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RecorderSessionOut:
    row = recorder_service.get_by_session_id(db, session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    return _session_out(db, row)


@router.delete("/sessions/{session_id}", summary="Удалить сессию")
async def delete_recorder_session(
    session_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, bool]:
    _require_recorder_enabled(db)
    if recorder_browser_manager.is_running(session_id):
        await recorder_browser_manager.stop(session_id)
    if not recorder_service.delete_session(db, session_id):
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    return {"ok": True}


@router.post("/sessions/{session_id}/steps", response_model=RecorderSessionOut)
def append_recorder_step(
    session_id: str,
    body: RecorderStepIn,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RecorderSessionOut:
    _require_recorder_enabled(db)
    existing = recorder_service.get_by_session_id(db, session_id)
    if existing:
        _enforce_recorder_max_duration(db, existing)
    try:
        row = recorder_service.append_step(
            db,
            session_id,
            action_description=body.action_description,
            playwright_code=body.playwright_code,
            kind=body.kind or "web_ui",
            a11y_snapshot=body.a11y_snapshot,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return _session_out(db, row)


@router.delete("/sessions/{session_id}/steps/{step_index}", response_model=RecorderSessionOut)
def remove_recorder_step(
    session_id: str,
    step_index: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RecorderSessionOut:
    _require_recorder_enabled(db)
    existing = recorder_service.get_by_session_id(db, session_id)
    if existing:
        _enforce_recorder_max_duration(db, existing)
    try:
        row = recorder_service.remove_step_at(db, session_id, step_index)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return _session_out(db, row)


@router.post("/sessions/{session_id}/screenshot", response_model=ScreenshotOut)
async def take_recorder_screenshot(
    session_id: str,
    body: ScreenshotBody | None = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> ScreenshotOut:
    _require_recorder_enabled(db)
    b = body or ScreenshotBody()
    persist = b.persist
    full_page = b.full_page
    try:
        png = await recorder_browser_manager.take_screenshot(session_id, full_page=full_page)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    b64 = base64.b64encode(png).decode("ascii")
    ts = datetime.now(UTC).isoformat()
    if persist:
        try:
            recorder_service.append_screenshot(db, session_id, base64_png=b64, step_index=None)
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
    return ScreenshotOut(image=f"data:image/png;base64,{b64}", timestamp=ts)


@router.post("/sessions/{session_id}/execute-step")
async def execute_recorder_step(
    session_id: str,
    body: ExecuteStepBody,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, bool]:
    _require_recorder_enabled(db)
    try:
        await recorder_browser_manager.execute_step(session_id, body.playwright_code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"ok": True}


@router.post("/sessions/{session_id}/auto-run", summary="Выполнить записанные шаги в новом браузере")
async def auto_run_recorder_session(
    session_id: str,
    body: AutoRunBody | None = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    _require_recorder_enabled(db)
    row = recorder_service.get_by_session_id(db, session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    steps = list(row.recorded_steps or [])
    if not steps:
        raise HTTPException(status_code=400, detail="Нет шагов для выполнения")
    headed = body.headed if body else False
    verify_tls = body.verify_tls if body else True
    try:
        results = await replay_recorded_steps(
            row.target_url,
            steps,
            headed=headed,
            verify_tls=verify_tls,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    for r in results:
        b64 = r.get("screenshot_b64")
        if b64:
            try:
                recorder_service.append_screenshot(
                    db,
                    session_id,
                    base64_png=b64,
                    step_index=r.get("step_index"),
                )
            except ValueError:
                break
    # Не отдаём base64 в JSON — иначе ответ на мегабайты подвешивает вкладку при res.json().
    return {
        "ok": True,
        "results": sanitize_replay_results_for_response(results),
        "steps_total": len(steps),
        "steps_played": len(results),
    }


@router.post("/sessions/{session_id}/stop", response_model=RecorderSessionOut)
async def stop_recorder_session(
    session_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> RecorderSessionOut:
    _require_recorder_enabled(db)
    if recorder_browser_manager.is_running(session_id):
        await recorder_browser_manager.stop(session_id)
        recorder_service.set_browser_pid(db, session_id, None)
    try:
        row = recorder_service.stop_session(db, session_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    get_audit_logger(db).log(
        AuditAction.RECORDER_STOP,
        user_id=admin.id,
        resource_type="recording_session",
        resource_id=session_id,
        details={},
    )
    return _session_out(db, row)


@router.post("/analyze", summary="Разобрать HTML по URL (без сессии)")
async def analyze_url_standalone(
    body: AnalyzeUrlBody,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    if not get_bool_setting(db, "recorder.parse_structure", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Анализ структуры страниц отключён (recorder.parse_structure).",
        )
    try:
        result = await _structure_parser.analyze_url(body.url, verify_tls=body.verify_tls)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Не удалось загрузить URL: {e}") from e
    return result.to_dict()


@router.post("/sessions/{session_id}/analyze", response_model=RecorderSessionOut)
async def analyze_session_url(
    session_id: str,
    body: AnalyzeSessionBody | None = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RecorderSessionOut:
    if not get_bool_setting(db, "recorder.parse_structure", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Анализ структуры страниц отключён (recorder.parse_structure).",
        )
    row = recorder_service.get_by_session_id(db, session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    url = (body.url.strip() if body and body.url else None) or row.target_url
    verify = body.verify_tls if body else True
    try:
        result = await _structure_parser.analyze_url(url, verify_tls=verify)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Не удалось загрузить URL: {e}") from e
    d = result.to_dict()
    row = recorder_service.set_page_analysis(db, session_id, d)
    return _session_out(db, row)


@router.get("/sessions/{session_id}/stream")
async def recorder_session_stream(
    session_id: str,
    _admin: User = Depends(require_admin),
) -> StreamingResponse:
    """SSE: статус, число шагов, последний шаг."""

    async def gen():
        last: str | None = None
        while True:
            db = SessionLocal()
            try:
                if not get_bool_setting(db, "recorder.enabled", True):
                    yield f"data: {json.dumps({'error': 'recorder_disabled'})}\n\n"
                    return
                row = recorder_service.get_by_session_id(db, session_id)
                if not row:
                    yield f"data: {json.dumps({'error': 'not_found'})}\n\n"
                    return
                try:
                    _enforce_recorder_max_duration(db, row)
                except HTTPException as he:
                    yield f"data: {json.dumps({'error': 'timeout', 'detail': he.detail})}\n\n"
                    return
                steps = row.recorded_steps or []
                n = len(steps)
                last_step = steps[-1] if steps else None
                payload = {
                    "event": "tick",
                    "status": row.status,
                    "steps": n,
                    "total_steps": getattr(row, "total_steps", n) or n,
                    "last_step": last_step,
                }
                dumped = json.dumps(payload, default=str)
                if dumped != last:
                    last = dumped
                    yield f"data: {dumped}\n\n"
                if row.status in ("stopped", "saved", "error"):
                    return
            finally:
                db.close()
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/sessions/{session_id}/save-as-scenario", response_model=SaveScenarioOut)
def save_recorder_as_scenario(
    session_id: str,
    body: SaveScenarioBody,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> SaveScenarioOut:
    _require_recorder_enabled(db)
    try:
        definition = recorder_service.save_as_scenario(
            db,
            session_id,
            slug=body.slug,
            title=body.title,
            user_id=admin.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    get_audit_logger(db).log(
        AuditAction.RECORDER_SAVE,
        user_id=admin.id,
        resource_type="recording_session",
        resource_id=session_id,
        details={"scenario_slug": definition.slug, "title": definition.title[:120]},
    )
    return SaveScenarioOut(
        scenario_id=str(definition.id),
        slug=definition.slug,
        title=definition.title,
    )
