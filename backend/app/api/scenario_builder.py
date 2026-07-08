"""
@file: scenario_builder.py
@description: API визуального конструктора сценариев: сохранение, загрузка, список, удаление.
@dependencies: scenario_sandbox, scenario_io.register_scenario_in_catalog
@created: 2026-04-08
"""

from __future__ import annotations

import importlib.util
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.api.scenarios import _dynamic_run_requires_sdo_connection, _start_scenario_generic
from app.api.scenarios_helpers import connection_web_creds
from app.models.scenario_definition import ScenarioDefinition
from app.models.user import User
from app.scenarios.registry import get_scenario_with_db
from app.schemas.scenarios import DynamicScenarioRunRequest
from app.schemas.tasks import TaskStarted
from app.services.scenario_compiler import compile_definition_to_python
from app.services.scenario_io import register_scenario_in_catalog
from app.services.scenario_sandbox import security_analyzer

router = APIRouter(prefix="/scenarios/builder", tags=["scenario-builder"])


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _raise_if_revision_conflict(
    existing: ScenarioDefinition,
    expected_updated_at: datetime | None,
) -> None:
    """Optimistic locking: при обновлении клиент передаёт expected_updated_at с прошлой загрузки."""
    if expected_updated_at is None:
        return
    cur = existing.updated_at
    if cur is None:
        return
    cur_u = _ensure_utc(cur)
    exp_u = _ensure_utc(expected_updated_at)
    if abs(cur_u.timestamp() - exp_u.timestamp()) > 0.001:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "Сценарий был изменён в другом месте. Загрузите актуальную версию.",
                "current_updated_at": cur_u.isoformat(),
            },
        )


# ---------------------------------------------------------------------------
# Схемы
# ---------------------------------------------------------------------------


class BuilderSaveRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$")
    title: str = Field(..., min_length=2, max_length=255)
    scenario_type: Literal["api", "browser", "hybrid"] = "browser"
    category: str = Field(default="orchestrator", max_length=50)
    definition_json: dict[str, Any] = Field(default_factory=dict)
    compiled_python: str = ""
    parameters_schema: dict[str, Any] = Field(default_factory=dict)
    description: str = ""
    skip_security_check: bool = False
    expected_updated_at: datetime | None = Field(
        default=None,
        description="ISO-8601 времени updated_at с последней загрузки — optimistic lock при обновлении.",
    )


class BuilderSaveResponse(BaseModel):
    scenario_id: str
    slug: str
    title: str
    url: str
    message: str
    security_warnings: list[str] = []
    updated_at: str


class BuilderScenarioItem(BaseModel):
    scenario_id: str
    slug: str
    title: str
    scenario_type: str
    category: str
    version: str
    updated_at: str | None
    has_code: bool


class BuilderLoadResponse(BaseModel):
    slug: str
    title: str
    description: str
    scenario_type: str
    category: str
    version: str
    updated_at: str
    definition_json: dict[str, Any] | None
    compiled_python: str | None
    parameters_schema: dict[str, Any] | None


class BuilderCompileRequest(BaseModel):
    definition_json: dict[str, Any] = Field(default_factory=dict)
    title: str = Field(default="Сценарий", min_length=1, max_length=255)
    scenario_type: Literal["api", "browser", "hybrid"] = "browser"


class BuilderCompileResponse(BaseModel):
    python: str


class BuilderDebugRunRequest(BaseModel):
    """Сохранить черновик и запустить сценарий через Celery (отладка конструктора)."""

    definition_json: dict[str, Any] = Field(default_factory=dict)
    title: str = Field(default="Отладка", min_length=1, max_length=255)
    scenario_type: Literal["api", "browser", "hybrid"] = "browser"
    kwargs: dict[str, Any] = Field(default_factory=dict)
    sdo_connection_id: uuid.UUID | None = None
    dry_run: bool = False
    debug_screenshots: bool = False
    execution_mode: Literal["headless", "headed", "auto"] = "auto"
    appid_override: str | None = Field(default=None, max_length=128)
    secretkey_override: str | None = Field(default=None, max_length=512)
    web_login_override: str | None = Field(default=None, max_length=256)
    web_password_override: str | None = Field(default=None, max_length=512)
    navigation_timeout_ms: int | None = Field(
        default=None,
        ge=5_000,
        le=3_600_000,
        description="Таймаут навигации/действий Playwright при отладке (мс).",
    )


def _debug_draft_slug_for_user(user: User) -> str:
    short = str(user.id).replace("-", "")[:8]
    return f"builder-debug-{short}"


# ---------------------------------------------------------------------------
# Вспомогательная: регистрация в реестре
# ---------------------------------------------------------------------------


def _upsert_db_definition(
    req: BuilderSaveRequest,
    db: Session,
    user: User,
) -> ScenarioDefinition:
    existing = db.query(ScenarioDefinition).filter_by(slug=req.slug).first()
    ui_meta = {
        "sdo_usage": "none",
        "catalog_risk": "info",
        "guide": {
            "summary": req.description or f"Сценарий «{req.title}» из конструктора SmartLMS.",
            "prerequisites": "",
            "steps": "",
            "warnings": "",
        },
    }
    now = datetime.now(timezone.utc)
    if existing:
        _raise_if_revision_conflict(existing, req.expected_updated_at)
        existing.title = req.title
        existing.description = req.description or existing.description
        existing.scenario_type = req.scenario_type
        existing.category = req.category
        existing.definition_json = req.definition_json
        existing.compiled_python = req.compiled_python or existing.compiled_python
        existing.parameters_schema = req.parameters_schema
        existing.source = "builder"
        existing.ui_meta = ui_meta
        existing.updated_at = now
        existing.is_active = True
        db.commit()
        db.refresh(existing)
        return existing

    defn = ScenarioDefinition(
        slug=req.slug,
        title=req.title,
        description=req.description or f"Создан в конструкторе SmartLMS.",
        version="1.0.0",
        scenario_type=req.scenario_type,
        category=req.category,
        definition_json=req.definition_json,
        compiled_python=req.compiled_python or None,
        parameters_schema=req.parameters_schema,
        ui_meta=ui_meta,
        source="builder",
        is_active=True,
        created_by=user.id,
    )
    db.add(defn)
    db.commit()
    db.refresh(defn)
    return defn


# ---------------------------------------------------------------------------
# Эндпоинты
# ---------------------------------------------------------------------------


@router.post("/save", response_model=BuilderSaveResponse, status_code=status.HTTP_200_OK)
def save_builder_scenario(
    req: BuilderSaveRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> BuilderSaveResponse:
    """Сохраняет сценарий из конструктора в ScenarioDefinition + регистрирует в каталоге."""
    security_warnings: list[str] = []

    effective_code = (req.compiled_python or "").strip()
    if not effective_code and req.definition_json:
        effective_code = compile_definition_to_python(
            req.definition_json,
            title=req.title,
            scenario_type=req.scenario_type,
        )
    req_effective = req.model_copy(update={"compiled_python": effective_code})

    if effective_code and not req.skip_security_check:
        report = security_analyzer.analyze(effective_code)
        if not report.is_safe:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error": "Код сценария не прошёл проверку безопасности",
                    "violations": report.violations,
                    "warnings": report.warnings,
                },
            )
        security_warnings = report.warnings

    defn = _upsert_db_definition(req_effective, db, admin)

    register_scenario_in_catalog(
        slug=req.slug,
        title=req.title,
        description=req.description or f"Создан в конструкторе SmartLMS.",
        category=req.category,
        scenario_type=req.scenario_type,
        parameters_schema=req.parameters_schema,
        source="builder",
    )

    ua = defn.updated_at
    return BuilderSaveResponse(
        scenario_id=str(defn.id),
        slug=defn.slug,
        title=defn.title,
        url=f"/scenarios/{defn.slug}",
        message=f"Сценарий «{defn.title}» сохранён в конструкторе",
        security_warnings=security_warnings,
        updated_at=_ensure_utc(ua).isoformat() if ua else now.isoformat(),
    )


@router.get("/scenarios", response_model=list[BuilderScenarioItem])
def list_builder_scenarios(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[BuilderScenarioItem]:
    """Список сценариев, созданных в конструкторе (source='builder')."""
    rows = (
        db.query(ScenarioDefinition)
        .filter_by(source="builder", is_active=True)
        .order_by(ScenarioDefinition.updated_at.desc())
        .all()
    )
    return [
        BuilderScenarioItem(
            scenario_id=str(r.id),
            slug=r.slug,
            title=r.title,
            scenario_type=r.scenario_type,
            category=r.category,
            version=r.version,
            updated_at=r.updated_at.isoformat() if r.updated_at else None,
            has_code=bool(r.compiled_python),
        )
        for r in rows
    ]


@router.get("/load/{slug}", response_model=BuilderLoadResponse)
def load_builder_scenario(
    slug: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> BuilderLoadResponse:
    """Загружает сценарий из конструктора для редактирования."""
    row = db.query(ScenarioDefinition).filter_by(slug=slug, source="builder").first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Сценарий конструктора «{slug}» не найден")
    ua = row.updated_at or datetime.now(timezone.utc)
    return BuilderLoadResponse(
        slug=row.slug,
        title=row.title,
        description=row.description,
        scenario_type=row.scenario_type,
        category=row.category,
        version=row.version,
        updated_at=_ensure_utc(ua).isoformat(),
        definition_json=row.definition_json,
        compiled_python=row.compiled_python,
        parameters_schema=row.parameters_schema,
    )


@router.post(
    "/compile",
    response_model=BuilderCompileResponse,
    summary="Скомпилировать definition_json в Python (как в конструкторе)",
)
def compile_builder_definition(
    req: BuilderCompileRequest,
    _admin: User = Depends(require_admin),
) -> BuilderCompileResponse:
    """Серверная генерация кода из графа — для превью, CI и согласованности с фронтом."""
    return BuilderCompileResponse(
        python=compile_definition_to_python(
            req.definition_json,
            title=req.title,
            scenario_type=req.scenario_type,
        ),
    )


@router.post(
    "/debug-run",
    response_model=TaskStarted,
    summary="Сохранить черновик отладки и запустить сценарий (Celery + SSE)",
)
def debug_run_builder_scenario(
    req: BuilderDebugRunRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> TaskStarted:
    """
    Upsert ``ScenarioDefinition`` со slug ``builder-debug-<8 hex user id>``, категория ``debug``,
    затем тот же путь, что и ``POST /api/scenarios/{slug}/start`` для динамического сценария.
    """
    effective_code = compile_definition_to_python(
        req.definition_json,
        title=req.title,
        scenario_type=req.scenario_type,
    )
    report = security_analyzer.analyze(effective_code)
    if not report.is_safe:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "Код сценария не прошёл проверку безопасности",
                "violations": report.violations,
                "warnings": report.warnings,
            },
        )

    slug = _debug_draft_slug_for_user(admin)
    save_req = BuilderSaveRequest(
        slug=slug,
        title=req.title,
        scenario_type=req.scenario_type,
        category="debug",
        definition_json=req.definition_json,
        compiled_python=effective_code,
        parameters_schema={},
        description="Черновик отладки конструктора",
        skip_security_check=True,
        expected_updated_at=None,
    )
    _upsert_db_definition(save_req, db, admin)

    register_scenario_in_catalog(
        slug=slug,
        title=req.title,
        description=save_req.description,
        category="debug",
        scenario_type=req.scenario_type,
        parameters_schema={},
        source="builder",
    )

    meta = get_scenario_with_db(db, slug)
    if not meta:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Не удалось зарегистрировать черновик отладки")

    if meta.get("scenario_type") == "browser":
        if importlib.util.find_spec("playwright") is None:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Установите Playwright: pip install '.[browser]' и playwright install chromium",
            )

    run_body = DynamicScenarioRunRequest(
        sdo_connection_id=req.sdo_connection_id,
        kwargs=req.kwargs,
        dry_run=req.dry_run,
        debug_screenshots=req.debug_screenshots,
        execution_mode=req.execution_mode,
        appid_override=req.appid_override,
        secretkey_override=req.secretkey_override,
        web_login_override=req.web_login_override,
        web_password_override=req.web_password_override,
        navigation_timeout_ms=req.navigation_timeout_ms,
    )

    needs_sdo = _dynamic_run_requires_sdo_connection(meta)
    if needs_sdo:
        if run_body.sdo_connection_id is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Для этого сценария нужно подключение СДО (параметр sdo_connection_id).",
            )
        connection_web_creds(db, run_body.sdo_connection_id)
    elif run_body.sdo_connection_id is not None:
        connection_web_creds(db, run_body.sdo_connection_id)

    return _start_scenario_generic(
        slug,
        run_body,
        db,
        admin,
        sdo_connection_id=run_body.sdo_connection_id,
        scenario_type_override=meta.get("scenario_type"),
    )


@router.post("/validate-code", summary="Проверить безопасность Python-кода без сохранения")
def validate_builder_code(
    body: dict[str, str],
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Статический AST-анализ безопасности кода (не сохраняет)."""
    code = body.get("code", "")
    if not code.strip():
        raise HTTPException(status_code=400, detail="Поле code пустое")
    report = security_analyzer.analyze(code)
    return {
        "is_safe": report.is_safe,
        "violations": report.violations,
        "warnings": report.warnings,
    }


@router.delete("/{slug}", summary="Деактивировать сценарий конструктора")
def delete_builder_scenario(
    slug: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    row = db.query(ScenarioDefinition).filter_by(slug=slug).first()
    if not row:
        raise HTTPException(status_code=404, detail="Сценарий не найден")
    row.is_active = False
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"deleted": True, "slug": slug}
