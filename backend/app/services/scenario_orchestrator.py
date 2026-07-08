"""
@file: scenario_orchestrator.py
@description: Оркестратор фоновых сценариев: тикеты в Redis, лимит browser-задач, отмена Celery.
@created: 2026-04-08
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

from celery.result import AsyncResult
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.orchestrator_idempotency import OrchestratorIdempotency
from app.models.orchestrator_run import OrchestratorRun
from app.models.scenario_run import ScenarioRun
from app.models.user import User
from app.scenarios.registry import get_scenario_with_db
from app.monitoring.metrics import (
    orchestrator_batch_canvas_applies_total,
    orchestrator_batch_sequential_http_block_seconds,
    orchestrator_batch_submits_total,
    orchestrator_submit_http_errors_total,
    orchestrator_tasks_total,
)
from app.schemas.orchestrator import (
    OrchestratorQueueDepthResponse,
    OrchestratorRunRow,
    OrchestratorTicketResponse,
)
from app.services.celery_enqueue import (
    apply_orchestrator_celery_chain,
    apply_orchestrator_celery_chord,
    apply_orchestrator_celery_group,
)
from app.services.orchestrator_dispatch import (
    SLUG_REQUEST_MODEL,
    orchestrator_prepare_sequential_chain_link,
    orchestrator_start_scenario,
)

logger = logging.getLogger(__name__)

REDIS_PREFIX = "slms:orch"
DEFAULT_TICKET_TTL_SEC = 86400 * 7

OrchestratorStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


def _scenario_run_id_from_chain_link(task: Any, async_kw: dict[str, Any]) -> UUID | None:
    """``scenario_run_id`` в args: ``run_scenario_task`` — индекс 2; ``upload_courses_browser_task`` — 7."""
    args = async_kw.get("args") or []
    name = str(getattr(task, "name", "") or "")
    if "upload_courses_browser" in name:
        if len(args) > 7:
            try:
                return UUID(str(args[7]))
            except ValueError:
                return None
        return None
    if len(args) > 2:
        try:
            return UUID(str(args[2]))
        except ValueError:
            return None
    return None


def _orchestrator_batch_item_bucket(n: int) -> str:
    """Грубые корзины размера batch для метрик (без высокой кардинальности)."""
    if n <= 0:
        return "0"
    if n == 1:
        return "1"
    if n <= 5:
        return "2_5"
    return "6plus"


@dataclass
class _TicketData:
    ticket_id: str
    scenario_slug: str
    celery_task_id: str
    scenario_run_id: str | None
    execution_mode: str
    priority: int
    status: OrchestratorStatus
    is_browser: bool
    created_at: str
    created_by: str
    ui_trigger: str = "manual"
    schedule_id: str | None = None


def _redis_client():
    try:
        import redis

        r = redis.Redis.from_url(get_settings().celery_broker_url, decode_responses=True)
        r.ping()
        return r
    except Exception as e:
        logger.warning("Redis недоступен для оркестратора: %s", e)
        return None


def _ticket_key(ticket_id: str) -> str:
    return f"{REDIS_PREFIX}:ticket:{ticket_id}"


def _ticket_ids_key() -> str:
    return f"{REDIS_PREFIX}:ticket_ids"


def _queue_key() -> str:
    return f"{REDIS_PREFIX}:queue"


def _sanitize_idempotency_key(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    if len(s) > 128:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key: максимум 128 символов.",
        )
    return s


def _request_fingerprint(
    scenario_slug: str,
    params: dict[str, Any],
    execution_mode: str,
    priority: int,
) -> str:
    payload = json.dumps(
        {
            "scenario_slug": scenario_slug,
            "params": params,
            "execution_mode": execution_mode,
            "priority": priority,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _idempotency_storage_key(user_id: UUID, client_key: str) -> str:
    return f"{REDIS_PREFIX}:idempotency:{user_id}:{client_key}"


def _idempotency_batch_storage_key(user_id: UUID, client_key: str) -> str:
    """Redis-ключ для Idempotency-Key пакета (отдельно от одиночного submit)."""
    return f"{REDIS_PREFIX}:idempotency:batch:{user_id}:{client_key}"


def _batch_idempotency_db_client_key(idem: str) -> str:
    """Ключ в orchestrator_idempotency_keys для batch (не пересекается с POST /submit)."""
    prefix = "batch:"
    if len(prefix) + len(idem) > 128:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key для пакета: не более 122 символов.",
        )
    return f"{prefix}{idem}"


def _batch_request_fingerprint(
    strategy: Literal["parallel", "sequential", "parallel_then"],
    items: list[dict[str, Any]],
) -> str:
    """Отпечаток тела пакета: strategy + порядок и содержимое элементов (без per-item idempotency_key)."""
    normalized: list[dict[str, Any]] = []
    for it in items:
        sid_raw = it.get("schedule_id")
        schedule_part = str(sid_raw) if sid_raw is not None else None
        normalized.append(
            {
                "scenario_slug": it.get("scenario_slug"),
                "params": it.get("params") or {},
                "execution_mode": it.get("execution_mode", "auto"),
                "priority": int(it.get("priority", 5)),
                "schedule_id": schedule_part,
            }
        )
    payload = json.dumps(
        {"strategy": strategy, "items": normalized},
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _ticket_responses_from_batch_stored(resp: dict[str, Any]) -> list[OrchestratorTicketResponse]:
    if resp.get("kind") != "batch":
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Некорректный снимок idempotency batch.",
        )
    items = resp.get("items")
    if not isinstance(items, list):
        return []
    return [_ticket_response_from_stored_response(x) for x in items if isinstance(x, dict)]


def _idem_db_lookup_batch(
    db: Session,
    user: User,
    client_key: str,
    fp: str,
) -> list[OrchestratorTicketResponse] | None:
    now = datetime.now(timezone.utc)
    row = (
        db.query(OrchestratorIdempotency)
        .filter(
            OrchestratorIdempotency.user_id == user.id,
            OrchestratorIdempotency.client_key == client_key,
            OrchestratorIdempotency.expires_at > now,
        )
        .first()
    )
    if row is None:
        return None
    if row.fingerprint != fp:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Idempotency-Key уже использован с другим телом запроса.",
        )
    raw = row.response_json
    if not isinstance(raw, dict):
        return []
    return _ticket_responses_from_batch_stored(raw)


def _idem_db_store_batch(
    db: Session,
    user: User,
    client_key: str,
    fp: str,
    batch_inner: dict[str, Any],
    ttl_sec: int,
) -> None:
    exp = datetime.now(timezone.utc) + timedelta(seconds=ttl_sec)
    row = (
        db.query(OrchestratorIdempotency)
        .filter(
            OrchestratorIdempotency.user_id == user.id,
            OrchestratorIdempotency.client_key == client_key,
        )
        .first()
    )
    if row:
        row.fingerprint = fp
        row.response_json = batch_inner
        row.expires_at = exp
    else:
        db.add(
            OrchestratorIdempotency(
                user_id=user.id,
                client_key=client_key,
                fingerprint=fp,
                response_json=batch_inner,
                expires_at=exp,
            )
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("orchestrator idempotency batch: concurrent insert for same key (ignored)")


def _ticket_response_from_stored_response(resp: dict[str, Any]) -> OrchestratorTicketResponse:
    """Восстанавливает ответ из JSON (Redis idempotency или orchestrator_idempotency_keys)."""
    sr_raw = resp.get("scenario_run_id")
    sr_uuid: UUID | None = None
    if sr_raw:
        try:
            sr_uuid = UUID(str(sr_raw))
        except ValueError:
            sr_uuid = None
    return OrchestratorTicketResponse(
        ticket_id=str(resp["ticket_id"]),
        scenario_slug=str(resp["scenario_slug"]),
        celery_task_id=str(resp["celery_task_id"]),
        scenario_run_id=sr_uuid,
        execution_mode=resp.get("execution_mode", "auto"),  # type: ignore[arg-type]
        priority=int(resp.get("priority", 5)),
        status=resp.get("status", "running"),  # type: ignore[arg-type]
    )


def _idem_db_lookup(
    db: Session,
    user: User,
    client_key: str,
    fp: str,
) -> OrchestratorTicketResponse | None:
    """Повтор при совпадении отпечатка; 409 при том же ключе и другом теле; None если записи нет."""
    now = datetime.now(timezone.utc)
    row = (
        db.query(OrchestratorIdempotency)
        .filter(
            OrchestratorIdempotency.user_id == user.id,
            OrchestratorIdempotency.client_key == client_key,
            OrchestratorIdempotency.expires_at > now,
        )
        .first()
    )
    if row is None:
        return None
    if row.fingerprint != fp:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Idempotency-Key уже использован с другим телом запроса.",
        )
    return _ticket_response_from_stored_response(row.response_json)


def _idem_db_store(
    db: Session,
    user: User,
    client_key: str,
    fp: str,
    inner: dict[str, Any],
    ttl_sec: int,
) -> None:
    exp = datetime.now(timezone.utc) + timedelta(seconds=ttl_sec)
    row = (
        db.query(OrchestratorIdempotency)
        .filter(
            OrchestratorIdempotency.user_id == user.id,
            OrchestratorIdempotency.client_key == client_key,
        )
        .first()
    )
    if row:
        row.fingerprint = fp
        row.response_json = inner
        row.expires_at = exp
    else:
        db.add(
            OrchestratorIdempotency(
                user_id=user.id,
                client_key=client_key,
                fingerprint=fp,
                response_json=inner,
                expires_at=exp,
            )
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("orchestrator idempotency: concurrent insert for same key (ignored)")


def _ticket_ttl_sec(db: Session) -> int:
    """TTL тикета в Redis из app_settings `orchestrator.ticket_ttl_days` (fallback 7 дней)."""
    try:
        from app.services.app_settings_service import get_int_setting

        days = get_int_setting(db, "orchestrator.ticket_ttl_days", 7)
        days = max(1, min(int(days), 365))
        return days * 86400
    except Exception:
        return DEFAULT_TICKET_TTL_SEC


def _wait_for_celery_terminal(task_id: str) -> None:
    """Блокирует до SUCCESS/FAILURE/REVOKED (для sequential batch). Таймаут — celery_task_time_limit."""
    if not task_id:
        return
    settings = get_settings()
    deadline = time.monotonic() + float(settings.celery_task_time_limit)
    while time.monotonic() < deadline:
        try:
            ar = AsyncResult(task_id, app=celery_app)
            st = ar.state
            if st in ("SUCCESS", "FAILURE", "REVOKED"):
                return
        except Exception:
            pass
        time.sleep(0.5)


def _count_browser_in_flight(r: Any) -> int:
    """Тикеты browser-сценариев в статусе queued/running."""
    ids = r.smembers(_ticket_ids_key())
    n = 0
    for tid in ids or []:
        raw = r.get(_ticket_key(tid))
        if not raw:
            continue
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not d.get("is_browser"):
            continue
        if d.get("status") in ("queued", "running"):
            n += 1
    return n


class ScenarioOrchestrator:
    """Оркестратор: постановка сценариев в Celery + учёт тикетов в Redis."""

    def submit(
        self,
        db: Session,
        user: User,
        *,
        scenario_slug: str,
        params: dict[str, Any],
        execution_mode: Literal["headless", "headed", "auto"] = "auto",
        priority: int = 5,
        idempotency_key: str | None = None,
        schedule_id: UUID | None = None,
        ui_trigger: Literal["manual", "scheduled"] = "manual",
    ) -> OrchestratorTicketResponse:
        settings = get_settings()
        meta = get_scenario_with_db(db, scenario_slug)
        if not meta:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий не найден")

        idem = _sanitize_idempotency_key(idempotency_key)
        fp = _request_fingerprint(scenario_slug, params, execution_mode, priority)
        r = _redis_client()
        if idem is not None:
            if r is not None:
                sk = _idempotency_storage_key(user.id, idem)
                try:
                    raw_prev = r.get(sk)
                except Exception as e:
                    logger.warning("idempotency get: %s", e)
                    raw_prev = None
                if raw_prev:
                    try:
                        prev = json.loads(raw_prev)
                    except json.JSONDecodeError:
                        prev = {}
                    if prev.get("fingerprint") == fp:
                        return _ticket_response_from_stored_response(prev.get("response") or {})
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        detail="Idempotency-Key уже использован с другим телом запроса.",
                    )
            else:
                hit = _idem_db_lookup(db, user, idem, fp)
                if hit is not None:
                    return hit

        is_browser = (meta.get("scenario_type") or "api") == "browser"

        if is_browser and r is not None:
            if _count_browser_in_flight(r) >= settings.max_concurrent_browsers:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"Достигнут лимит параллельных browser-сценариев "
                        f"({settings.max_concurrent_browsers}). Подождите завершения или отмените задачи."
                    ),
                )

        eff_ui = "scheduled" if schedule_id is not None else ui_trigger
        try:
            started = orchestrator_start_scenario(
                db,
                user,
                scenario_slug,
                params,
                priority=priority,
                scenario_schedule_id=schedule_id,
            )
        except HTTPException as e:
            try:
                orchestrator_submit_http_errors_total.labels(
                    scenario_slug=scenario_slug,
                    status_code=str(e.status_code),
                ).inc()
            except Exception:
                pass
            raise
        except Exception as e:
            logger.exception("orchestrator_start_scenario failed")
            try:
                orchestrator_submit_http_errors_total.labels(
                    scenario_slug=scenario_slug,
                    status_code=str(int(status.HTTP_422_UNPROCESSABLE_ENTITY)),
                ).inc()
            except Exception:
                pass
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(e)[:2000],
            ) from e

        orchestrator_tasks_total.labels(
            execution_mode=execution_mode, status="queued"
        ).inc()

        ticket_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        ttl_sec = _ticket_ttl_sec(db)
        td = _TicketData(
            ticket_id=ticket_id,
            scenario_slug=scenario_slug,
            celery_task_id=started.task_id,
            scenario_run_id=str(started.scenario_run_id) if started.scenario_run_id else None,
            execution_mode=execution_mode,
            priority=priority,
            status="running",
            is_browser=is_browser,
            created_at=now,
            created_by=user.login,
            ui_trigger=eff_ui,
            schedule_id=str(schedule_id) if schedule_id else None,
        )

        if r is not None:
            try:
                pipe = r.pipeline()
                pipe.setex(_ticket_key(ticket_id), ttl_sec, json.dumps(asdict(td), default=str))
                pipe.sadd(_ticket_ids_key(), ticket_id)
                pipe.zadd(_queue_key(), {ticket_id: float(priority)})
                pipe.execute()
            except Exception as e:
                logger.warning("Не удалось сохранить тикет в Redis: %s", e)

        orch_extra: dict[str, Any] = {
            "trigger": eff_ui,
            "schedule_id": str(schedule_id) if schedule_id else None,
            "params": dict(params),
        }
        self._persist_db_ticket(
            db,
            ticket_id=ticket_id,
            scenario_slug=scenario_slug,
            scenario_run_id=started.scenario_run_id,
            celery_task_id=started.task_id,
            execution_mode=execution_mode,
            priority=priority,
            is_browser=is_browser,
            user_id=user.id,
            extra=orch_extra,
        )

        inner: dict[str, Any] = {
            "ticket_id": ticket_id,
            "scenario_slug": scenario_slug,
            "celery_task_id": started.task_id,
            "scenario_run_id": str(started.scenario_run_id) if started.scenario_run_id else None,
            "execution_mode": execution_mode,
            "priority": priority,
            "status": "running",
        }

        if idem is not None and r is not None:
            sk = _idempotency_storage_key(user.id, idem)
            try:
                r.setex(
                    sk,
                    ttl_sec,
                    json.dumps(
                        {"fingerprint": fp, "response": inner},
                        default=str,
                    ),
                )
            except Exception as e:
                logger.warning("idempotency setex: %s", e)

        if idem is not None and r is None:
            _idem_db_store(db, user, idem, fp, inner, ttl_sec)

        return OrchestratorTicketResponse(
            ticket_id=ticket_id,
            scenario_slug=scenario_slug,
            celery_task_id=started.task_id,
            scenario_run_id=started.scenario_run_id,
            execution_mode=execution_mode,
            priority=priority,
            status="running",
        )

    def _submit_batch_celery_canvas(
        self,
        db: Session,
        user: User,
        items: list[dict[str, Any]],
        *,
        canvas: Literal["chain", "group"],
    ) -> list[OrchestratorTicketResponse]:
        """
        Подготовка ``(task, async_kw)`` для каждого элемента, тикеты Redis/БД,
        затем один вызов Celery ``chain`` или ``group``.
        """
        settings = get_settings()
        r = _redis_client()
        canvas_links: list[tuple[Any, dict[str, Any]]] = []
        out: list[OrchestratorTicketResponse] = []

        if r is not None:
            has_browser = False
            for it in items:
                meta = get_scenario_with_db(db, it["scenario_slug"])
                if meta and (meta.get("scenario_type") or "api") == "browser":
                    has_browser = True
                    break
            if has_browser and _count_browser_in_flight(r) >= settings.max_concurrent_browsers:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"Достигнут лимит параллельных browser-сценариев "
                        f"({settings.max_concurrent_browsers}). Подождите завершения или отмените задачи."
                    ),
                )

        run_id_msg = (
            "Не удалось определить scenario_run_id для тикета sequential chain."
            if canvas == "chain"
            else "Не удалось определить scenario_run_id для тикета parallel group."
        )

        for it in items:
            sid_raw = it.get("schedule_id")
            schedule_uuid: UUID | None = None
            if sid_raw:
                try:
                    schedule_uuid = UUID(str(sid_raw))
                except ValueError:
                    schedule_uuid = None
            slug = it["scenario_slug"]
            params = it.get("params") or {}
            execution_mode = it.get("execution_mode", "auto")
            priority = int(it.get("priority", 5))
            meta = get_scenario_with_db(db, slug)
            if not meta:
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий не найден")
            is_browser = (meta.get("scenario_type") or "api") == "browser"

            try:
                celery_task, async_kw = orchestrator_prepare_sequential_chain_link(
                    db,
                    user,
                    slug,
                    params,
                    priority=priority,
                    scenario_schedule_id=schedule_uuid,
                )
            except HTTPException:
                raise
            except Exception as e:
                logger.exception("orchestrator_prepare_sequential_chain_link failed")
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(e)[:2000],
                ) from e

            canvas_links.append((celery_task, async_kw))
            try:
                orchestrator_tasks_total.labels(
                    execution_mode=execution_mode, status="queued"
                ).inc()
            except Exception:
                pass

            task_id = str(async_kw.get("task_id") or "")
            run_uuid = _scenario_run_id_from_chain_link(celery_task, async_kw)
            if run_uuid is None:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=run_id_msg,
                )
            ticket_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc).isoformat()
            ttl_sec = _ticket_ttl_sec(db)
            eff_ui = "scheduled" if schedule_uuid else "manual"
            td = _TicketData(
                ticket_id=ticket_id,
                scenario_slug=slug,
                celery_task_id=task_id,
                scenario_run_id=str(run_uuid) if run_uuid else None,
                execution_mode=execution_mode,
                priority=priority,
                status="running",
                is_browser=is_browser,
                created_at=now,
                created_by=user.login,
                ui_trigger=eff_ui,
                schedule_id=str(schedule_uuid) if schedule_uuid else None,
            )
            if r is not None:
                try:
                    pipe = r.pipeline()
                    pipe.setex(_ticket_key(ticket_id), ttl_sec, json.dumps(asdict(td), default=str))
                    pipe.sadd(_ticket_ids_key(), ticket_id)
                    pipe.zadd(_queue_key(), {ticket_id: float(priority)})
                    pipe.execute()
                except Exception as e:
                    logger.warning("Не удалось сохранить тикет в Redis: %s", e)

            orch_extra: dict[str, Any] = {
                "trigger": eff_ui,
                "schedule_id": str(schedule_uuid) if schedule_uuid else None,
                "params": dict(params),
            }
            self._persist_db_ticket(
                db,
                ticket_id=ticket_id,
                scenario_slug=slug,
                scenario_run_id=run_uuid,
                celery_task_id=task_id,
                execution_mode=execution_mode,
                priority=priority,
                is_browser=is_browser,
                user_id=user.id,
                extra=orch_extra,
            )
            out.append(
                OrchestratorTicketResponse(
                    ticket_id=ticket_id,
                    scenario_slug=slug,
                    celery_task_id=task_id,
                    scenario_run_id=run_uuid,
                    execution_mode=execution_mode,
                    priority=priority,
                    status="running",
                )
            )

        try:
            if canvas == "chain":
                apply_orchestrator_celery_chain(canvas_links)
            else:
                apply_orchestrator_celery_group(canvas_links)
        except Exception as e:
            logger.exception("apply_orchestrator_celery_%s failed", canvas)
            from app.services.scenario_audit import mark_celery_enqueue_failed

            for celery_task, async_kw in canvas_links:
                rid = _scenario_run_id_from_chain_link(celery_task, async_kw)
                if rid is None:
                    continue
                db2 = SessionLocal()
                try:
                    r2 = db2.query(ScenarioRun).filter(ScenarioRun.id == rid).first()
                    if r2 is not None and r2.finished_at is None:
                        mark_celery_enqueue_failed(db2, r2, str(e)[:2000])
                finally:
                    db2.close()
            err_detail = (
                f"Не удалось поставить sequential chain: {e}"
                if canvas == "chain"
                else f"Не удалось поставить parallel group: {e}"
            )
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=err_detail[:2000],
            ) from e

        try:
            orchestrator_batch_canvas_applies_total.labels(canvas=canvas).inc()
        except Exception:
            logger.debug("orchestrator_batch_canvas_applies_total skipped", exc_info=True)

        return out

    def _submit_batch_sequential_celery_chain(
        self,
        db: Session,
        user: User,
        items: list[dict[str, Any]],
    ) -> list[OrchestratorTicketResponse]:
        """Sequential batch через Celery ``chain`` (без ``_wait_for_celery_terminal`` в HTTP)."""
        return self._submit_batch_celery_canvas(db, user, items, canvas="chain")

    def _submit_batch_parallel_celery_group(
        self,
        db: Session,
        user: User,
        items: list[dict[str, Any]],
    ) -> list[OrchestratorTicketResponse]:
        """Parallel batch ≥2 элементов через Celery ``group`` (одна постановка вместо N потоков ``apply_async``)."""
        return self._submit_batch_celery_canvas(db, user, items, canvas="group")

    def _submit_batch_parallel_celery_chord(
        self,
        db: Session,
        user: User,
        items: list[dict[str, Any]],
    ) -> list[OrchestratorTicketResponse]:
        """
        Celery ``chord``: parallel ``group`` по всем элементам кроме последнего,
        затем callback ставит ``run_scenario_task`` для последнего с ``orchestrator_chord_header_results``.
        """
        from app.tasks.orchestrator_chord import orchestrator_chord_finalize_task
        from app.tasks.scenario_dispatcher import run_scenario_task

        header_items = items[:-1]
        final_item = items[-1]
        last_slug = final_item["scenario_slug"]
        if last_slug in SLUG_REQUEST_MODEL:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="parallel_then: последний сценарий должен быть динамическим (slug не из фиксированного каталога оркестратора).",
            )

        settings = get_settings()
        r = _redis_client()
        canvas_links: list[tuple[Any, dict[str, Any]]] = []
        out: list[OrchestratorTicketResponse] = []

        if r is not None:
            has_browser = False
            for it in items:
                meta = get_scenario_with_db(db, it["scenario_slug"])
                if meta and (meta.get("scenario_type") or "api") == "browser":
                    has_browser = True
                    break
            if has_browser and _count_browser_in_flight(r) >= settings.max_concurrent_browsers:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"Достигнут лимит параллельных browser-сценариев "
                        f"({settings.max_concurrent_browsers}). Подождите завершения или отмените задачи."
                    ),
                )

        run_id_msg = "Не удалось определить scenario_run_id для тикета parallel chord header."

        for it in header_items:
            sid_raw = it.get("schedule_id")
            schedule_uuid: UUID | None = None
            if sid_raw:
                try:
                    schedule_uuid = UUID(str(sid_raw))
                except ValueError:
                    schedule_uuid = None
            slug = it["scenario_slug"]
            params = it.get("params") or {}
            execution_mode = it.get("execution_mode", "auto")
            priority = int(it.get("priority", 5))
            meta = get_scenario_with_db(db, slug)
            if not meta:
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий не найден")
            is_browser = (meta.get("scenario_type") or "api") == "browser"

            try:
                celery_task, async_kw = orchestrator_prepare_sequential_chain_link(
                    db,
                    user,
                    slug,
                    params,
                    priority=priority,
                    scenario_schedule_id=schedule_uuid,
                )
            except HTTPException:
                raise
            except Exception as e:
                logger.exception("orchestrator_prepare_sequential_chain_link failed (chord header)")
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(e)[:2000],
                ) from e

            canvas_links.append((celery_task, async_kw))
            try:
                orchestrator_tasks_total.labels(execution_mode=execution_mode, status="queued").inc()
            except Exception:
                pass

            task_id = str(async_kw.get("task_id") or "")
            run_uuid = _scenario_run_id_from_chain_link(celery_task, async_kw)
            if run_uuid is None:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=run_id_msg,
                )
            ticket_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc).isoformat()
            ttl_sec = _ticket_ttl_sec(db)
            eff_ui = "scheduled" if schedule_uuid else "manual"
            td = _TicketData(
                ticket_id=ticket_id,
                scenario_slug=slug,
                celery_task_id=task_id,
                scenario_run_id=str(run_uuid) if run_uuid else None,
                execution_mode=execution_mode,
                priority=priority,
                status="running",
                is_browser=is_browser,
                created_at=now,
                created_by=user.login,
                ui_trigger=eff_ui,
                schedule_id=str(schedule_uuid) if schedule_uuid else None,
            )
            if r is not None:
                try:
                    pipe = r.pipeline()
                    pipe.setex(_ticket_key(ticket_id), ttl_sec, json.dumps(asdict(td), default=str))
                    pipe.sadd(_ticket_ids_key(), ticket_id)
                    pipe.zadd(_queue_key(), {ticket_id: float(priority)})
                    pipe.execute()
                except Exception as e:
                    logger.warning("Не удалось сохранить тикет в Redis: %s", e)

            orch_extra: dict[str, Any] = {
                "trigger": eff_ui,
                "schedule_id": str(schedule_uuid) if schedule_uuid else None,
                "params": dict(params),
            }
            self._persist_db_ticket(
                db,
                ticket_id=ticket_id,
                scenario_slug=slug,
                scenario_run_id=run_uuid,
                celery_task_id=task_id,
                execution_mode=execution_mode,
                priority=priority,
                is_browser=is_browser,
                user_id=user.id,
                extra=orch_extra,
            )
            out.append(
                OrchestratorTicketResponse(
                    ticket_id=ticket_id,
                    scenario_slug=slug,
                    celery_task_id=task_id,
                    scenario_run_id=run_uuid,
                    execution_mode=execution_mode,
                    priority=priority,
                    status="running",
                )
            )

        sid_raw_f = final_item.get("schedule_id")
        schedule_uuid_f: UUID | None = None
        if sid_raw_f:
            try:
                schedule_uuid_f = UUID(str(sid_raw_f))
            except ValueError:
                schedule_uuid_f = None
        fslug = final_item["scenario_slug"]
        fparams = final_item.get("params") or {}
        f_execution_mode = final_item.get("execution_mode", "auto")
        f_priority = int(final_item.get("priority", 5))
        fmeta = get_scenario_with_db(db, fslug)
        if not fmeta:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сценарий не найден")
        f_is_browser = (fmeta.get("scenario_type") or "api") == "browser"

        try:
            ftask, fkw = orchestrator_prepare_sequential_chain_link(
                db,
                user,
                fslug,
                fparams,
                priority=f_priority,
                scenario_schedule_id=schedule_uuid_f,
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.exception("orchestrator_prepare_sequential_chain_link failed (chord final)")
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(e)[:2000],
            ) from e

        if ftask is not run_scenario_task:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="parallel_then: финальный сценарий не может быть upload-courses-browser (ожидается run_scenario_task).",
            )

        frun_uuid = _scenario_run_id_from_chain_link(ftask, fkw)
        if frun_uuid is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Не удалось определить scenario_run_id для финального шага chord.",
            )

        try:
            orchestrator_tasks_total.labels(execution_mode=f_execution_mode, status="queued").inc()
        except Exception:
            pass

        fticket_id = str(uuid.uuid4())
        now_f = datetime.now(timezone.utc).isoformat()
        ttl_sec_f = _ticket_ttl_sec(db)
        eff_ui_f = "scheduled" if schedule_uuid_f else "manual"
        f_task_id = str(fkw.get("task_id") or "")
        ftd = _TicketData(
            ticket_id=fticket_id,
            scenario_slug=fslug,
            celery_task_id=f_task_id,
            scenario_run_id=str(frun_uuid) if frun_uuid else None,
            execution_mode=f_execution_mode,
            priority=f_priority,
            status="running",
            is_browser=f_is_browser,
            created_at=now_f,
            created_by=user.login,
            ui_trigger=eff_ui_f,
            schedule_id=str(schedule_uuid_f) if schedule_uuid_f else None,
        )
        if r is not None:
            try:
                pipe = r.pipeline()
                pipe.setex(_ticket_key(fticket_id), ttl_sec_f, json.dumps(asdict(ftd), default=str))
                pipe.sadd(_ticket_ids_key(), fticket_id)
                pipe.zadd(_queue_key(), {fticket_id: float(f_priority)})
                pipe.execute()
            except Exception as e:
                logger.warning("Не удалось сохранить тикет в Redis: %s", e)

        forch_extra: dict[str, Any] = {
            "trigger": eff_ui_f,
            "schedule_id": str(schedule_uuid_f) if schedule_uuid_f else None,
            "params": dict(fparams),
            "orchestrator_canvas": "parallel_then",
        }
        self._persist_db_ticket(
            db,
            ticket_id=fticket_id,
            scenario_slug=fslug,
            scenario_run_id=frun_uuid,
            celery_task_id=f_task_id,
            execution_mode=f_execution_mode,
            priority=f_priority,
            is_browser=f_is_browser,
            user_id=user.id,
            extra=forch_extra,
        )
        out.append(
            OrchestratorTicketResponse(
                ticket_id=fticket_id,
                scenario_slug=fslug,
                celery_task_id=f_task_id,
                scenario_run_id=frun_uuid,
                execution_mode=f_execution_mode,
                priority=f_priority,
                status="running",
            )
        )

        async_kw_json = json.dumps(fkw, default=str)
        cb_tid = str(uuid.uuid4())
        try:
            apply_orchestrator_celery_chord(
                canvas_links,
                orchestrator_chord_finalize_task,
                {"args": [async_kw_json], "task_id": cb_tid},
            )
        except Exception as e:
            logger.exception("apply_orchestrator_celery_chord failed")
            from app.services.scenario_audit import mark_celery_enqueue_failed

            for celery_task, async_kw in canvas_links:
                rid = _scenario_run_id_from_chain_link(celery_task, async_kw)
                if rid is None:
                    continue
                db2 = SessionLocal()
                try:
                    r2 = db2.query(ScenarioRun).filter(ScenarioRun.id == rid).first()
                    if r2 is not None and r2.finished_at is None:
                        mark_celery_enqueue_failed(db2, r2, str(e)[:2000])
                finally:
                    db2.close()
            dbf = SessionLocal()
            try:
                r3 = dbf.query(ScenarioRun).filter(ScenarioRun.id == frun_uuid).first()
                if r3 is not None and r3.finished_at is None:
                    mark_celery_enqueue_failed(dbf, r3, str(e)[:2000])
            finally:
                dbf.close()
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Не удалось поставить parallel chord: {e}"[:2000],
            ) from e

        try:
            orchestrator_batch_canvas_applies_total.labels(canvas="chord").inc()
        except Exception:
            logger.debug("orchestrator_batch_canvas_applies_total chord skipped", exc_info=True)

        return out

    def submit_batch(
        self,
        db: Session,
        user: User,
        items: list[dict[str, Any]],
        strategy: Literal["parallel", "sequential", "parallel_then"] = "parallel",
        *,
        idempotency_key: str | None = None,
    ) -> list[OrchestratorTicketResponse]:
        idem = _sanitize_idempotency_key(idempotency_key)
        fp_batch: str | None = None
        db_client_key: str | None = None
        if idem is not None:
            fp_batch = _batch_request_fingerprint(strategy, items)
            db_client_key = _batch_idempotency_db_client_key(idem)
            r = _redis_client()
            if r is not None:
                sk = _idempotency_batch_storage_key(user.id, idem)
                try:
                    raw_prev = r.get(sk)
                except Exception as e:
                    logger.warning("idempotency batch get: %s", e)
                    raw_prev = None
                if raw_prev:
                    try:
                        prev = json.loads(raw_prev)
                    except json.JSONDecodeError:
                        prev = {}
                    if prev.get("fingerprint") == fp_batch:
                        resp = prev.get("response")
                        if isinstance(resp, dict) and resp.get("kind") == "batch":
                            return _ticket_responses_from_batch_stored(resp)
                        return []
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        detail="Idempotency-Key уже использован с другим телом запроса.",
                    )
            else:
                hit = _idem_db_lookup_batch(db, user, db_client_key, fp_batch)
                if hit is not None:
                    return hit

        out: list[OrchestratorTicketResponse] = []
        per_item_idem = idem is None
        settings = get_settings()

        if strategy == "parallel_then":
            if len(items) < 2:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="parallel_then: нужно минимум 2 сценария (группа и финальный).",
                )
            if idem is not None:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="parallel_then: не поддерживается с Idempotency-Key пакета.",
                )
            if per_item_idem and any(it.get("idempotency_key") for it in items):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="parallel_then: не поддерживается с idempotency_key у элементов.",
                )
            if not settings.orchestrator_parallel_batch_chord:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="parallel_then отключён (SMARTLMS_ORCHESTRATOR_PARALLEL_BATCH_CHORD=false).",
                )
            out = self._submit_batch_parallel_celery_chord(db, user, items)
        else:
            use_sequential_chain = (
                strategy == "sequential"
                and len(items) > 1
                and settings.orchestrator_sequential_batch_async
                and not (per_item_idem and any(it.get("idempotency_key") for it in items))
            )
            # Пакетный Idempotency-Key — прежний цикл submit() (тесты/дедуп с моками start_scenario).
            use_parallel_group = (
                strategy == "parallel"
                and len(items) > 1
                and settings.orchestrator_parallel_batch_group
                and idem is None
                and not (per_item_idem and any(it.get("idempotency_key") for it in items))
            )

            if use_sequential_chain:
                out = self._submit_batch_sequential_celery_chain(db, user, items)
            elif use_parallel_group:
                out = self._submit_batch_parallel_celery_group(db, user, items)
            else:
                for it in items:
                    if strategy == "sequential" and out:
                        prev = out[-1]
                        t_block0 = time.monotonic()
                        _wait_for_celery_terminal(prev.celery_task_id)
                        try:
                            orchestrator_batch_sequential_http_block_seconds.observe(
                                time.monotonic() - t_block0
                            )
                        except Exception:
                            logger.debug(
                                "orchestrator_batch_sequential_http_block_seconds skipped",
                                exc_info=True,
                            )
                    sid_raw = it.get("schedule_id")
                    schedule_uuid: UUID | None = None
                    if sid_raw:
                        try:
                            schedule_uuid = UUID(str(sid_raw))
                        except ValueError:
                            schedule_uuid = None
                    item_idem: str | None = it.get("idempotency_key") if per_item_idem else None
                    out.append(
                        self.submit(
                            db,
                            user,
                            scenario_slug=it["scenario_slug"],
                            params=it.get("params") or {},
                            execution_mode=it.get("execution_mode", "auto"),
                            priority=it.get("priority", 5),
                            idempotency_key=item_idem,
                            schedule_id=schedule_uuid,
                            ui_trigger="scheduled" if schedule_uuid else "manual",
                        )
                    )

        if idem is not None and fp_batch is not None and db_client_key is not None:
            ttl_sec = _ticket_ttl_sec(db)
            inners = [
                {
                    "ticket_id": x.ticket_id,
                    "scenario_slug": x.scenario_slug,
                    "celery_task_id": x.celery_task_id,
                    "scenario_run_id": str(x.scenario_run_id) if x.scenario_run_id else None,
                    "execution_mode": x.execution_mode,
                    "priority": x.priority,
                    "status": x.status,
                }
                for x in out
            ]
            batch_payload = {"kind": "batch", "items": inners}
            r = _redis_client()
            if r is not None:
                sk = _idempotency_batch_storage_key(user.id, idem)
                try:
                    r.setex(
                        sk,
                        ttl_sec,
                        json.dumps(
                            {"fingerprint": fp_batch, "response": batch_payload},
                            default=str,
                        ),
                    )
                except Exception as e:
                    logger.warning("idempotency batch setex: %s", e)
            else:
                _idem_db_store_batch(db, user, db_client_key, fp_batch, batch_payload, ttl_sec)

        try:
            orchestrator_batch_submits_total.labels(
                strategy=strategy,
                item_count_bucket=_orchestrator_batch_item_bucket(len(items)),
            ).inc()
        except Exception:
            logger.debug("orchestrator_batch_submits_total skipped", exc_info=True)
        return out

    def _run_row_from_celery_and_db_record(self, rec: OrchestratorRun) -> OrchestratorRunRow:
        celery_id = rec.celery_task_id or ""
        pct, msg = 0, ""
        st = rec.status or "running"
        if celery_id:
            try:
                ar = AsyncResult(celery_id, app=celery_app)
                cst = ar.state
                if cst == "SUCCESS":
                    st = "completed"
                    pct = 100
                elif cst == "FAILURE":
                    st = "failed"
                elif cst == "REVOKED":
                    st = "cancelled"
                elif cst == "PROGRESS" and isinstance(ar.info, dict):
                    pct = int(ar.info.get("pct", 0))
                    msg = str(ar.info.get("message", ""))[:500]
                elif cst in ("PENDING", "STARTED"):
                    st = "running"
            except Exception:
                pass
        if st in ("completed", "failed", "cancelled"):
            self._sync_db_ticket_status(rec.ticket_id, st)
        ex = rec.extra if isinstance(rec.extra, dict) else {}
        tr = str(ex.get("trigger") or "manual")
        sid = ex.get("schedule_id")
        schedule_id_str = str(sid) if sid is not None else None
        em = rec.execution_mode if rec.execution_mode in ("auto", "headless", "headed") else "auto"
        started_at = rec.created_at.isoformat() if rec.created_at else ""
        return OrchestratorRunRow(
            ticket_id=rec.ticket_id,
            scenario_slug=rec.scenario_slug,
            execution_mode=em,  # type: ignore[arg-type]
            status=st,
            progress_pct=pct,
            progress_message=msg,
            celery_task_id=celery_id,
            scenario_run_id=rec.scenario_run_id,
            started_at=started_at,
            trigger=tr,
            schedule_id=schedule_id_str,
            priority=int(rec.priority or 5),
        )

    def get_active_runs(self, db: Session | None = None) -> list[OrchestratorRunRow]:
        r = _redis_client()
        rows: list[OrchestratorRunRow] = []
        seen: set[str] = set()

        if r is not None:
            for tid in r.smembers(_ticket_ids_key()) or []:
                raw = r.get(_ticket_key(tid))
                if not raw:
                    try:
                        r.srem(_ticket_ids_key(), tid)
                        r.zrem(_queue_key(), tid)
                    except Exception:
                        pass
                    continue
                try:
                    d = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                celery_id = d.get("celery_task_id") or ""
                pct, msg = 0, ""
                st = d.get("status") or "running"
                if celery_id:
                    try:
                        ar = AsyncResult(celery_id, app=celery_app)
                        cst = ar.state
                        if cst == "SUCCESS":
                            st = "completed"
                            pct = 100
                        elif cst == "FAILURE":
                            st = "failed"
                        elif cst == "REVOKED":
                            st = "cancelled"
                        elif cst == "PROGRESS" and isinstance(ar.info, dict):
                            pct = int(ar.info.get("pct", 0))
                            msg = str(ar.info.get("message", ""))[:500]
                        elif cst in ("PENDING", "STARTED"):
                            st = "running"
                    except Exception:
                        pass

                sr_raw = d.get("scenario_run_id")
                sr_uuid = None
                if sr_raw:
                    try:
                        sr_uuid = UUID(sr_raw)
                    except ValueError:
                        pass

                tid_final = str(d.get("ticket_id", tid))
                seen.add(tid_final)
                rows.append(
                    OrchestratorRunRow(
                        ticket_id=tid_final,
                        scenario_slug=d.get("scenario_slug", ""),
                        execution_mode=d.get("execution_mode", "auto"),
                        status=st,
                        progress_pct=pct,
                        progress_message=msg,
                        celery_task_id=celery_id,
                        scenario_run_id=sr_uuid,
                        started_at=d.get("created_at", ""),
                        trigger=str(d.get("ui_trigger") or "manual"),
                        schedule_id=d.get("schedule_id"),
                        priority=int(d.get("priority", 5)),
                    )
                )
                if st in ("completed", "failed", "cancelled"):
                    self._sync_db_ticket_status(tid_final, st)

        if db is not None:
            q = (
                db.query(OrchestratorRun)
                .filter(OrchestratorRun.finished_at.is_(None))
                .order_by(OrchestratorRun.created_at.desc())
            )
            for rec in q.all():
                if rec.ticket_id in seen:
                    continue
                rows.append(self._run_row_from_celery_and_db_record(rec))

        rows.sort(key=lambda x: x.started_at or "", reverse=True)
        return rows

    def cancel(self, ticket_id: str, db: Session | None = None) -> bool:
        r = _redis_client()
        if r is not None:
            raw = r.get(_ticket_key(ticket_id))
            if raw:
                try:
                    d = json.loads(raw)
                except json.JSONDecodeError:
                    d = None
                if d is not None:
                    cid = d.get("celery_task_id")
                    if cid:
                        try:
                            celery_app.control.revoke(cid, terminate=True, signal="SIGTERM")
                        except Exception as e:
                            logger.warning("revoke failed: %s", e)
                    d["status"] = "cancelled"
                    ttl_sec = DEFAULT_TICKET_TTL_SEC
                    try:
                        dbx = SessionLocal()
                        try:
                            ttl_sec = _ticket_ttl_sec(dbx)
                        finally:
                            dbx.close()
                    except Exception:
                        pass
                    r.setex(_ticket_key(ticket_id), ttl_sec, json.dumps(d))
                    r.zrem(_queue_key(), ticket_id)
                    self._sync_db_ticket_status(ticket_id, "cancelled")
                    return True
        return self._cancel_via_db(ticket_id, db)

    def _cancel_via_db(self, ticket_id: str, db: Session | None) -> bool:
        own = db is None
        sess = db or SessionLocal()
        try:
            row = sess.query(OrchestratorRun).filter(OrchestratorRun.ticket_id == ticket_id).first()
            if row is None or row.finished_at is not None:
                return False
            cid = row.celery_task_id
            if cid:
                try:
                    celery_app.control.revoke(cid, terminate=True, signal="SIGTERM")
                except Exception as e:
                    logger.warning("revoke failed: %s", e)
            row.status = "cancelled"
            row.finished_at = datetime.now(timezone.utc)
            sess.commit()
            return True
        except Exception as e:
            sess.rollback()
            logger.warning("orchestrator cancel db: %s", e)
            return False
        finally:
            if own:
                sess.close()

    def get_launch_params(self, db: Session, ticket_id: str) -> dict[str, Any] | None:
        row = db.query(OrchestratorRun).filter(OrchestratorRun.ticket_id == ticket_id).first()
        if row is None:
            return None
        ex = row.extra if isinstance(row.extra, dict) else {}
        raw_params = ex.get("params")
        params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}
        em = row.execution_mode if row.execution_mode in ("auto", "headless", "headed") else "auto"
        return {
            "scenario_slug": row.scenario_slug,
            "execution_mode": em,
            "priority": int(row.priority or 5),
            "params": params,
        }

    def redis_available(self) -> bool:
        return _redis_client() is not None

    def _persist_db_ticket(
        self,
        db: Session,
        *,
        ticket_id: str,
        scenario_slug: str,
        scenario_run_id: UUID | None,
        celery_task_id: str,
        execution_mode: str,
        priority: int,
        is_browser: bool,
        user_id: UUID,
        extra: dict[str, Any] | None = None,
    ) -> None:
        try:
            row = OrchestratorRun(
                ticket_id=ticket_id,
                scenario_slug=scenario_slug,
                scenario_run_id=scenario_run_id,
                celery_task_id=celery_task_id,
                execution_mode=execution_mode,
                priority=priority,
                is_browser=is_browser,
                status="running",
                created_by_user_id=user_id,
                extra=extra,
            )
            db.add(row)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.warning("orchestrator_runs: не удалось сохранить тикет %s: %s", ticket_id, e)

    def _sync_db_ticket_status(self, ticket_id: str, status: str) -> None:
        db = SessionLocal()
        try:
            row = db.query(OrchestratorRun).filter(OrchestratorRun.ticket_id == ticket_id).first()
            if row is None or row.finished_at is not None:
                return
            if row.status == status:
                return
            row.status = status
            row.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.debug("orchestrator_runs: sync status %s: %s", ticket_id, e)
        finally:
            db.close()

    def get_queue_depth(self) -> OrchestratorQueueDepthResponse:
        settings = get_settings()
        r = _redis_client()
        if r is None:
            return OrchestratorQueueDepthResponse(
                queued=0,
                active=0,
                max_concurrent=settings.max_concurrent_browsers,
                available_slots=settings.max_concurrent_browsers,
            )
        queued = int(r.zcard(_queue_key()) or 0)
        active = _count_browser_in_flight(r)
        mx = settings.max_concurrent_browsers
        return OrchestratorQueueDepthResponse(
            queued=queued,
            active=active,
            max_concurrent=mx,
            available_slots=max(0, mx - active),
        )


    def get_celery_task_id(self, ticket_id: str, db: Session | None = None) -> str | None:
        r = _redis_client()
        if r is not None:
            raw = r.get(_ticket_key(ticket_id))
            if raw:
                try:
                    d = json.loads(raw)
                    cid = d.get("celery_task_id")
                    if cid:
                        return str(cid)
                except json.JSONDecodeError:
                    pass
        own = db is None
        sess = db or SessionLocal()
        try:
            row = sess.query(OrchestratorRun).filter(OrchestratorRun.ticket_id == ticket_id).first()
            if row and row.celery_task_id:
                return str(row.celery_task_id)
            return None
        finally:
            if own:
                sess.close()


orchestrator = ScenarioOrchestrator()
