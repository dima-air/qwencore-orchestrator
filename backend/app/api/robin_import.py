"""
@file: robin_import.py
@description: API импорта Robin-роботов (.itrobot / .rfs) — валидация и транспиляция в BrowserScenario.
@dependencies: fastapi, robin_parser, robin_validator, robin_transpiler, robin_import model
@created: 2026-04-08
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.models.robin_import import RobinImport
from app.models.scenario_definition import ScenarioDefinition
from app.models.user import User
from app.services.robin_parser import parse_itrobot, parse_rfs
from app.services.robin_sandbox import check_dynamic_scenario_code
from app.services.robin_transpiler import transpiler
from app.services.robin_validator import validator

router = APIRouter(prefix="/robin", tags=["robin-import"])

_MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 МБ — достаточно для любого .itrobot / .rfs


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------


def _slugify(name: str) -> str:
    """Имя файла → slug: нижний регистр, только a-z0-9-."""
    s = name.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")[:64] or "robin-robot"


def _detect_format(filename: str) -> str:
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "rfs":
        return "rfs"
    if ext in ("itrobot", "txt"):
        return "itrobot"
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=f"Неподдерживаемый формат файла: .{ext}. Ожидается .itrobot или .rfs",
    )


def _sandbox_report_from_dict(raw: dict[str, Any] | None) -> RobinSandboxReport | None:
    if not raw:
        return None
    return RobinSandboxReport.model_validate(raw)


def _validation_report_to_dict(report: Any) -> dict:
    """Сериализует ValidationReport в JSON-совместимый dict."""
    return {
        "compatibility_score": report.compatibility_score,
        "robot_type": report.robot_type,
        "total_actions": report.total_actions,
        "supported_count": report.supported_count,
        "partial_count": report.partial_count,
        "unsupported_count": report.unsupported_count,
        "security_findings": report.security_findings,
        "issues": [
            {
                "level": i.level,
                "action_type": i.action_type,
                "message": i.message,
                "count": i.count,
            }
            for i in report.issues
        ],
    }


def _default_robin_parameters_schema() -> dict[str, Any]:
    """
    Базовые параметры для Robin-сценариев без явных переменных.
    Поля используются универсальной формой запуска как «шаблон install-courses-folder».
    """
    return {
        "type": "object",
        "x-propertyOrder": [
            "content_folder",
            "excel_filename",
            "max_rows",
            "start_row",
        ],
        "properties": {
            "content_folder": {
                "type": "string",
                "default": "",
                "title": "Папка с файлами на сервере API",
                "description": "Путь к каталогу на сервере. Можно не заполнять, если выбрана папка на этом ПК (bundle).",
            },
            "scorm_directory_bundle_id": {
                "type": "string",
                "default": "",
                "title": "ID загруженной папки (служебно)",
                "description": "Заполняется автоматически при выборе папки на форме запуска.",
            },
            "excel_filename": {
                "type": "string",
                "default": "",
                "title": "Имя файла Excel в папке (если используется)",
            },
            "start_row": {
                "type": "integer",
                "default": 2,
                "minimum": 1,
                "maximum": 100000,
                "title": "Первая строка данных",
            },
            "max_rows": {
                "type": "integer",
                "default": 200,
                "minimum": 1,
                "maximum": 100000,
                "title": "Максимум строк за запуск",
            },
        },
    }


# ---------------------------------------------------------------------------
# Схемы ответов
# ---------------------------------------------------------------------------


class ValidationIssueOut(BaseModel):
    level: str
    action_type: str
    message: str
    count: int


class ValidationReportOut(BaseModel):
    compatibility_score: int
    robot_type: str
    total_actions: int
    supported_count: int
    partial_count: int
    unsupported_count: int
    security_findings: list[str]
    issues: list[ValidationIssueOut]


class RobinImportValidateResponse(BaseModel):
    filename: str
    format: str
    validation: ValidationReportOut


class RobinSandboxReport(BaseModel):
    """Результат авто-проверки кода (без сети): security, compile, точка входа."""

    ok: bool
    security_ok: bool
    violations: list[str] = []
    warnings: list[str] = []
    compile_ok: bool = False
    entry_point: str | None = None
    error: str | None = None


class RobinImportResponse(BaseModel):
    import_id: str
    slug: str
    title: str
    scenario_type: str
    compatibility_score: int
    generated_code: str
    parameters_schema: dict[str, Any]
    validation: ValidationReportOut
    status: str
    sandbox: RobinSandboxReport | None = None


class RobinImportListItem(BaseModel):
    import_id: str
    slug: str
    title: str
    source_filename: str
    source_format: str
    compatibility_score: int
    robot_type: str
    status: str
    created_at: str


class RobinPromoteResponse(BaseModel):
    slug: str
    scenario_url: str
    definition_id: str
    updated: bool


class RobinImportStatusResponse(BaseModel):
    """Краткий статус импорта (для опроса UI / интеграций)."""

    import_id: str
    status: str
    slug: str
    title: str
    compatibility_score: int
    source_filename: str
    source_format: str
    error_message: str | None = None
    created_at: str
    promoted: bool = False
    scenario_definition_id: str | None = None


# ---------------------------------------------------------------------------
# Эндпоинты
# ---------------------------------------------------------------------------


@router.post(
    "/import/validate",
    response_model=RobinImportValidateResponse,
    summary="Проверить совместимость Robin-робота без сохранения",
)
async def validate_robin_file(
    file: UploadFile = File(..., description="Файл робота (.itrobot или .rfs)"),
    _admin: User = Depends(require_admin),
) -> RobinImportValidateResponse:
    """Анализирует загруженный файл и возвращает compatibility_score без записи в БД."""
    data = await file.read(_MAX_FILE_BYTES)
    if len(data) >= _MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Файл превышает 5 МБ",
        )
    source = data.decode("utf-8", errors="replace")
    fmt = _detect_format(file.filename or "robot.itrobot")

    if fmt == "rfs":
        try:
            parsed_rfs = parse_rfs(source)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        report = validator.validate_rfs(parsed_rfs)
    else:
        parsed_it = parse_itrobot(source)
        report = validator.validate_itrobot(parsed_it)

    return RobinImportValidateResponse(
        filename=file.filename or "",
        format=fmt,
        validation=ValidationReportOut(**_validation_report_to_dict(report)),
    )


@router.post(
    "/import",
    response_model=RobinImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Импортировать Robin-робот и получить транспилированный BrowserScenario",
)
async def import_robin_file(
    file: UploadFile = File(..., description="Файл робота (.itrobot или .rfs)"),
    slug: str = Form(
        default="",
        description="Slug сценария (латинские буквы/цифры/дефис). Пусто — авто из имени файла.",
    ),
    title: str = Form(default="", description="Заголовок сценария. Пусто — авто из slug."),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> RobinImportResponse:
    """
    Парсит, валидирует и транспилирует Robin-файл в Python BrowserScenario.
    Сохраняет результат в таблицу robin_imports.
    Возвращает сгенерированный код и параметры валидации.
    """
    data = await file.read(_MAX_FILE_BYTES)
    if len(data) >= _MAX_FILE_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Файл превышает 5 МБ")

    source = data.decode("utf-8", errors="replace")
    filename = file.filename or "robot.itrobot"
    fmt = _detect_format(filename)

    base_name = filename.rsplit(".", 1)[0]
    effective_slug = _slugify(slug) if slug.strip() else _slugify(base_name)
    effective_title = title.strip() or effective_slug.replace("-", " ").replace("_", " ").title()

    try:
        if fmt == "rfs":
            parsed_rfs = parse_rfs(source)
            report = validator.validate_rfs(parsed_rfs)
            result = transpiler.transpile_rfs(parsed_rfs, slug=effective_slug, title=effective_title, validation=report)
        else:
            parsed_it = parse_itrobot(source)
            report = validator.validate_itrobot(parsed_it)
            result = transpiler.transpile_itrobot(parsed_it, slug=effective_slug, title=effective_title, validation=report)
    except Exception as e:
        record = RobinImport(
            id=uuid.uuid4(),
            created_by=current_user.id,
            source_filename=filename,
            source_format=fmt,
            slug=effective_slug,
            title=effective_title,
            status="failed",
            error_message=str(e)[:2000],
        )
        db.add(record)
        db.commit()
        raise HTTPException(status_code=422, detail=f"Ошибка транспиляции: {e}") from e

    report_dict = _validation_report_to_dict(report)
    sandbox_raw = check_dynamic_scenario_code(result.generated_code)
    report_dict["sandbox"] = sandbox_raw
    record = RobinImport(
        id=uuid.uuid4(),
        created_by=current_user.id,
        source_filename=filename,
        source_format=fmt,
        robot_type=result.scenario_type,
        compatibility_score=report.compatibility_score,
        total_actions=report.total_actions,
        slug=effective_slug,
        title=effective_title,
        generated_code=result.generated_code,
        parameters_schema=result.parameters_schema,
        validation_report=report_dict,
        status="imported",
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return RobinImportResponse(
        import_id=str(record.id),
        slug=effective_slug,
        title=effective_title,
        scenario_type=result.scenario_type,
        compatibility_score=report.compatibility_score,
        generated_code=result.generated_code,
        parameters_schema=result.parameters_schema,
        validation=ValidationReportOut(
            **{k: v for k, v in report_dict.items() if k != "sandbox"},
        ),
        status="imported",
        sandbox=_sandbox_report_from_dict(sandbox_raw),
    )


@router.get(
    "/import/{import_id}/status",
    response_model=RobinImportStatusResponse,
    summary="Краткий статус импорта Robin",
)
def get_robin_import_status(
    import_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RobinImportStatusResponse:
    """Статус записи в `robin_imports` и признак публикации в `scenario_definitions` (по slug)."""
    try:
        uid = uuid.UUID(import_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Неверный формат import_id")
    record = db.query(RobinImport).filter(RobinImport.id == uid).first()
    if not record:
        raise HTTPException(status_code=404, detail="Импорт не найден")
    sd = db.query(ScenarioDefinition).filter(ScenarioDefinition.slug == record.slug).first()
    promoted = sd is not None and (sd.source or "") == "robin_import"
    return RobinImportStatusResponse(
        import_id=str(record.id),
        status=record.status,
        slug=record.slug,
        title=record.title,
        compatibility_score=record.compatibility_score,
        source_filename=record.source_filename,
        source_format=record.source_format,
        error_message=record.error_message,
        created_at=record.created_at.isoformat() if record.created_at else "",
        promoted=promoted,
        scenario_definition_id=str(sd.id) if sd else None,
    )


@router.post(
    "/import/{import_id}/sandbox",
    response_model=RobinSandboxReport,
    summary="Повторить авто-проверку sandbox (security, compile, точка входа)",
)
def rerun_robin_import_sandbox(
    import_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RobinSandboxReport:
    """Перезапускает ``check_dynamic_scenario_code`` для ``generated_code`` и обновляет ``validation_report.sandbox``."""
    try:
        uid = uuid.UUID(import_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Неверный формат import_id")
    record = db.query(RobinImport).filter(RobinImport.id == uid).first()
    if not record:
        raise HTTPException(status_code=404, detail="Импорт не найден")
    code = (record.generated_code or "").strip()
    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нет сохранённого Python-кода для проверки",
        )
    sandbox_raw = check_dynamic_scenario_code(code)
    vr = dict(record.validation_report or {})
    vr["sandbox"] = sandbox_raw
    record.validation_report = vr
    db.commit()
    return RobinSandboxReport.model_validate(sandbox_raw)


@router.get(
    "/import",
    response_model=list[RobinImportListItem],
    summary="История импортов Robin-роботов",
)
def list_robin_imports(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[RobinImportListItem]:
    rows = (
        db.query(RobinImport)
        .order_by(RobinImport.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        RobinImportListItem(
            import_id=str(r.id),
            slug=r.slug,
            title=r.title,
            source_filename=r.source_filename,
            source_format=r.source_format,
            compatibility_score=r.compatibility_score,
            robot_type=r.robot_type,
            status=r.status,
            created_at=r.created_at.isoformat() if r.created_at else "",
        )
        for r in rows
    ]


@router.get(
    "/import/{import_id}",
    response_model=RobinImportResponse,
    summary="Получить результат конкретного импорта",
)
def get_robin_import(
    import_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RobinImportResponse:
    try:
        uid = uuid.UUID(import_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Неверный формат import_id")
    record = db.query(RobinImport).filter(RobinImport.id == uid).first()
    if not record:
        raise HTTPException(status_code=404, detail="Импорт не найден")
    report_dict = dict(record.validation_report or {})
    sb_raw = report_dict.pop("sandbox", None)
    return RobinImportResponse(
        import_id=str(record.id),
        slug=record.slug,
        title=record.title,
        scenario_type=record.robot_type,
        compatibility_score=record.compatibility_score,
        generated_code=record.generated_code or "",
        parameters_schema=record.parameters_schema or {},
        validation=ValidationReportOut(
            compatibility_score=report_dict.get("compatibility_score", 0),
            robot_type=report_dict.get("robot_type", ""),
            total_actions=report_dict.get("total_actions", 0),
            supported_count=report_dict.get("supported_count", 0),
            partial_count=report_dict.get("partial_count", 0),
            unsupported_count=report_dict.get("unsupported_count", 0),
            security_findings=report_dict.get("security_findings", []),
            issues=[ValidationIssueOut(**i) for i in report_dict.get("issues", [])],
        ),
        status=record.status,
        sandbox=_sandbox_report_from_dict(sb_raw if isinstance(sb_raw, dict) else None),
    )


@router.post(
    "/import/{import_id}/promote",
    response_model=RobinPromoteResponse,
    summary="Опубликовать импорт в каталог сценариев (ScenarioDefinition)",
)
def promote_robin_import(
    import_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> RobinPromoteResponse:
    """Создаёт или обновляет запись scenario_definitions, чтобы сценарий появился в /scenarios."""
    try:
        uid = uuid.UUID(import_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Неверный формат import_id")
    record = db.query(RobinImport).filter(RobinImport.id == uid).first()
    if not record:
        raise HTTPException(status_code=404, detail="Импорт не найден")
    if (record.total_actions or 0) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Нельзя опубликовать сценарий с 0 действий. "
                "Импортируйте файл заново или добавьте недостающие файлы робота."
            ),
        )
    if record.status != "imported" or not (record.generated_code or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Импорт не содержит кода или завершился с ошибкой",
        )

    sb = (record.validation_report or {}).get("sandbox")
    if isinstance(sb, dict) and sb.get("ok") is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Авто-проверка sandbox не пройдена (безопасность AST, компиляция или нет точки входа). "
                "См. POST /api/robin/import/{id}/sandbox и поле sandbox в GET /api/robin/import/{id}."
            ),
        )

    stype = (record.robot_type or "browser").strip() or "browser"
    desc = (
        f"Импорт Robin: {record.source_filename}. "
        f"Совместимость: {record.compatibility_score}%. "
        f"Действий в роботе: {record.total_actions}."
    )
    parameters_schema = record.parameters_schema or {}
    if not parameters_schema:
        parameters_schema = _default_robin_parameters_schema()
    ref_json: dict[str, Any] = {"robin_import_id": str(record.id)}

    existing = db.query(ScenarioDefinition).filter(ScenarioDefinition.slug == record.slug).first()
    updated = existing is not None
    if existing:
        existing.title = record.title
        existing.description = desc
        existing.scenario_type = stype
        existing.category = existing.category or "orchestrator"
        existing.source = "robin_import"
        existing.definition_json = ref_json
        existing.compiled_python = record.generated_code
        existing.parameters_schema = parameters_schema
        existing.is_active = True
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(existing)
        def_id = str(existing.id)
    else:
        row = ScenarioDefinition(
            slug=record.slug,
            title=record.title,
            description=desc,
            scenario_type=stype,
            category="orchestrator",
            source="robin_import",
            definition_json=ref_json,
            compiled_python=record.generated_code,
            parameters_schema=parameters_schema,
            is_active=True,
            created_by=current_user.id,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        def_id = str(row.id)

    scenario_url = f"/scenarios/{record.slug}"
    return RobinPromoteResponse(
        slug=record.slug,
        scenario_url=scenario_url,
        definition_id=def_id,
        updated=updated,
    )
