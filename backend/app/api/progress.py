"""
@file: progress.py
@description: SSE-демо прогресса (заготовка под ProgressLoader и фоновые задачи).
@created: 2026-03-24
"""

import asyncio
import json
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import require_admin
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/demo")
async def progress_demo(_user: User = Depends(require_admin)) -> StreamingResponse:
    """Поток `text/event-stream`: процент 0–100 для отладки UI."""

    async def event_stream():
        try:
            for pct in range(0, 101, 5):
                payload = json.dumps({"pct": pct, "message": "Демонстрация прогресса"}, ensure_ascii=False)
                yield f"data: {payload}\n\n"
                await asyncio.sleep(0.06)
            done = json.dumps({"pct": 100, "message": "Готово", "done": True}, ensure_ascii=False)
            yield f"data: {done}\n\n"
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("progress_demo stream failed")
            err = json.dumps({"error": "Сбой потока прогресса", "done": True}, ensure_ascii=False)
            yield f"data: {err}\n\n"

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
