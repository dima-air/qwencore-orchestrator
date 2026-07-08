"""
@file: tasks.py
@description: Запуск демо-задачи Celery и SSE по прогрессу (meta из result backend).
@created: 2026-03-24
"""

import asyncio
import json

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.deps import require_admin, require_labor_access
from app.celery_app import celery_app
from app.models.user import User
from app.schemas.tasks import TaskStarted

router = APIRouter(prefix="/tasks", tags=["tasks"])

_STREAM_POLL_SEC = 0.25
# Долгие Playwright-сценарии: до ~24 ч при опросе каждые 0.25 с
_STREAM_MAX_ITER = 350_000


@router.post("/{task_id}/revoke")
def revoke_task(
    task_id: str,
    _user: User = Depends(require_admin),
) -> dict[str, bool]:
    """Отмена Celery-задачи (SIGTERM воркеру при ``terminate=True``)."""
    if not task_id or len(task_id) > 128:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Некорректный task_id")
    celery_app.control.revoke(task_id, terminate=True)
    return {"ok": True}


@router.post("/demo-progress", response_model=TaskStarted)
def start_demo_progress(_user: User = Depends(require_admin)) -> TaskStarted:
    """Ставит в очередь демо-задачу; прогресс — через GET .../stream."""
    from app.tasks.demo_progress import run_demo

    async_result = run_demo.delay()
    return TaskStarted(task_id=async_result.id)


@router.get("/{task_id}/stream")
async def task_progress_stream(
    task_id: str,
    _user: User = Depends(require_labor_access),
) -> StreamingResponse:
    """SSE: события `data: { pct, message? }` и финал `{ done: true }` или `{ error, done }`."""

    async def event_stream():
        ar = AsyncResult(task_id, app=celery_app)
        last_pct = -1
        for _ in range(_STREAM_MAX_ITER):
            st = ar.state
            if st == "SUCCESS":
                done_payload: dict = {"pct": 100, "message": "Готово", "done": True}
                try:
                    res = ar.result
                    if isinstance(res, dict):
                        done_payload["result"] = res
                except Exception:
                    pass
                payload = json.dumps(done_payload, ensure_ascii=False, default=str)
                yield f"data: {payload}\n\n"
                return
            if st == "FAILURE":
                err = "Ошибка задачи"
                try:
                    if ar.failed():
                        err = str(ar.result)[:500]
                except Exception:
                    pass
                payload = json.dumps({"error": err, "done": True}, ensure_ascii=False)
                yield f"data: {payload}\n\n"
                return
            if st == "PROGRESS":
                meta = ar.info if isinstance(ar.info, dict) else {}
                pct = int(meta.get("pct", 0))
                if pct != last_pct:
                    last_pct = pct
                    msg = meta.get("message", "")
                    payload = json.dumps({"pct": pct, "message": msg}, ensure_ascii=False)
                    yield f"data: {payload}\n\n"
            elif st in ("PENDING", "STARTED"):
                pass
            else:
                payload = json.dumps(
                    {"error": f"Состояние задачи: {st}", "done": True},
                    ensure_ascii=False,
                )
                yield f"data: {payload}\n\n"
                return
            await asyncio.sleep(_STREAM_POLL_SEC)
        payload = json.dumps({"error": "Таймаут ожидания задачи", "done": True}, ensure_ascii=False)
        yield f"data: {payload}\n\n"

    if not task_id or len(task_id) > 128:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Некорректный task_id")

    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream; charset=utf-8",
        headers=headers,
    )
