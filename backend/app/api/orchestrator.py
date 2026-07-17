"""
@file: orchestrator.py
@description: API оркестратора сценариев (очередь, тикеты, отмена).
@created: 2026-04-08
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.orchestrator_run import OrchestratorRun as OrchestratorRunRecord
from app.models.user import User
from app.schemas.orchestrator import (
    ExecutionMode,
    OrchestratorBatchRequest,
    OrchestratorHealthResponse,
    OrchestratorHistoryRow,
    OrchestratorLaunchParamsResponse,
    OrchestratorQueueDepthResponse,
    OrchestratorRunRow,
    OrchestratorSubmitRequest,
    OrchestratorTicketResponse,
)
from app.services.robin_orchestrator import (
    count_orchestrator_queued_over_sla,
    orchestrator_health_snapshot,
    resolve_orchestrator_queue_sla_seconds,
)
from app.services.scenario_orchestrator import orchestrator
from app.services.sensitive_params_redact import redact_orchestrator_launch_params

from app.agent_system.core_orchestrator import orchestrator_app

router = APIRouter(prefix="/orchestrator", tags=["orchestrator"])


@router.post("/submit", response_model=OrchestratorTicketResponse)
def orchestrator_submit(
    req: OrchestratorSubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> OrchestratorTicketResponse:
    """Постановка сценария в очередь (те же params, что тело POST /api/scenarios/{slug}/start)."""
    return orchestrator.submit(
        db,
        user,
        scenario_slug=req.scenario_slug,
        params=req.params,
        execution_mode=req.execution_mode,
        priority=req.priority,
        idempotency_key=idempotency_key,
        schedule_id=req.schedule_id,
        ui_trigger="manual",
    )


@router.post("/submit/batch", response_model=list[OrchestratorTicketResponse])
def orchestrator_submit_batch(
    req: OrchestratorBatchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> list[OrchestratorTicketResponse]:
    """Пакетный запуск. Заголовок **Idempotency-Key** дедуплицирует весь запрос (strategy + сценарии)."""
    items = [s.model_dump() for s in req.scenarios]
    return orchestrator.submit_batch(
        db, user, items, strategy=req.strategy, idempotency_key=idempotency_key
    )


@router.get("/runs", response_model=list[OrchestratorRunRow])
def orchestrator_runs(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[OrchestratorRunRow]:
    """Активные запуски: тикеты Redis + при недоступном Redis — незавершённые записи из БД и Celery."""
    return orchestrator.get_active_runs(db)


@router.get("/queue/depth", response_model=OrchestratorQueueDepthResponse)
def orchestrator_queue_depth(
    _admin: User = Depends(require_admin),
) -> OrchestratorQueueDepthResponse:
    return orchestrator.get_queue_depth()


@router.get("/health", response_model=OrchestratorHealthResponse)
def orchestrator_health(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> OrchestratorHealthResponse:
    """Сводка: Redis, глубина очереди, порог SLA и число «зависших» queued по БД."""
    snap = orchestrator_health_snapshot()
    sla_sec = resolve_orchestrator_queue_sla_seconds(db)
    over = count_orchestrator_queued_over_sla(db, sla_sec)
    return OrchestratorHealthResponse(
        **snap,
        queue_sla_seconds=sla_sec,
        queued_over_sla_count=over,
    )


@router.get("/history", response_model=list[OrchestratorHistoryRow])
def orchestrator_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[OrchestratorHistoryRow]:
    """Журнал тикетов из БД (`orchestrator_runs`), без Redis."""
    rows = (
        db.query(OrchestratorRunRecord)
        .order_by(OrchestratorRunRecord.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    out: list[OrchestratorHistoryRow] = []
    for r in rows:
        em: ExecutionMode = (
            r.execution_mode
            if r.execution_mode in ("auto", "headless", "headed")
            else "auto"
        )
        ex = r.extra if isinstance(r.extra, dict) else {}
        tr = str(ex.get("trigger") or "manual")
        sid = ex.get("schedule_id")
        schedule_id_str = str(sid) if sid is not None else None
        out.append(
            OrchestratorHistoryRow(
                id=r.id,
                ticket_id=r.ticket_id,
                scenario_slug=r.scenario_slug,
                scenario_run_id=r.scenario_run_id,
                celery_task_id=r.celery_task_id,
                execution_mode=em,
                priority=r.priority,
                is_browser=r.is_browser,
                status=r.status,
                created_at=r.created_at.isoformat() if r.created_at else "",
                finished_at=r.finished_at.isoformat() if r.finished_at else None,
                trigger=tr,
                schedule_id=schedule_id_str,
            )
        )
    return out


@router.post("/runs/{ticket_id}/cancel")
def orchestrator_cancel_run(
    ticket_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, bool | str]:
    ok = orchestrator.cancel(ticket_id, db=db)
    if not ok:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Тикет не найден")
    return {"cancelled": True, "ticket_id": ticket_id}


@router.get("/tickets/{ticket_id}/launch-params", response_model=OrchestratorLaunchParamsResponse)
def orchestrator_ticket_launch_params(
    ticket_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> OrchestratorLaunchParamsResponse:
    """Параметры запуска из журнала (для копирования / повторного запуска)."""
    raw = orchestrator.get_launch_params(db, ticket_id)
    if raw is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Тикет не найден")
    params = raw.get("params")
    if isinstance(params, dict):
        raw = {**raw, "params": redact_orchestrator_launch_params(dict(params))}
    return OrchestratorLaunchParamsResponse.model_validate(raw)


@router.get("/runs/{ticket_id}/stream")
async def orchestrator_run_stream(
    ticket_id: str,
    _admin: User = Depends(require_admin),
):
    """SSE: прогресс по celery_task_id из тикета (опрос AsyncResult)."""

    async def gen():
        # Не передаём сессию запроса: для StreamingResponse она может быть закрыта до старта генератора.
        celery_id = orchestrator.get_celery_task_id(ticket_id)
        if not celery_id:
            yield f"data: {json.dumps({'error': 'ticket not found'}, ensure_ascii=False)}\n\n"
            return

        from celery.result import AsyncResult

        from app.celery_app import celery_app

        for _ in range(600):
            ar = AsyncResult(celery_id, app=celery_app)
            st = ar.state
            payload: dict = {"status": st}
            if st == "PROGRESS" and isinstance(ar.info, dict):
                payload["progress"] = ar.info.get("pct", 0)
                payload["message"] = ar.info.get("message", "")
            elif st == "SUCCESS":
                payload["progress"] = 100
                payload["done"] = True
            elif st == "FAILURE":
                payload["done"] = True
                payload["error"] = True
            elif st == "REVOKED":
                payload["done"] = True
                payload["cancelled"] = True
            yield f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
            if payload.get("done"):
                return
            await asyncio.sleep(1.0)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

#Добавление ИИ-оркестратора
class AIOrchestratorRequest(BaseModel):
    request_text: str

@router.post("/ai-run")
def run_ai_orchestrator(
        payload: AIOrchestratorRequest,
        _admin: User = Depends(require_admin)
):
    """
    Интеллектуальный разбор задач с использованием локальной модели Qwen 2.5:7b
    Автоматически классифицирует запросы и динамически проектирует ИИ-агентов
    """
    if not payload.request_text.strip():
        raise HTTPException(status_code=400, detail="Запрос не может быть пустым")

    try:
        initial_state = {
            "original_request": payload.request_text,
            "errors": []
        }

        result = orchestrator_app.invoke(initial_state)

        return {
            "status": "success",
            "category": result.get("task_category"),
            "response": result.get("final_response"),
            "errors": result.get("errors", [])
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка графа ИИ: {str(e)}")