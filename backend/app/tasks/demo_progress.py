"""
@file: demo_progress.py
@description: Демонстрационная Celery-задача с метаданными прогресса (для SSE).
@created: 2026-03-24
"""

import time

from app.celery_app import celery_app


@celery_app.task(bind=True, name="app.tasks.demo_progress.run_demo")
def run_demo(self) -> dict[str, bool | int]:
    """Имитация длительной операции; состояние PROGRESS читается API по task_id."""
    for pct in range(0, 101, 5):
        self.update_state(
            state="PROGRESS",
            meta={"pct": pct, "message": f"Выполнено {pct}%"},
        )
        time.sleep(0.12)
    return {"ok": True, "pct": 100}
