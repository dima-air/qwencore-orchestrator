"""
@file: scenario_schedule_payload.py
@description: Валидация payload_template расписания → Pydantic-модель тела запуска сценария.
@dependencies: pydantic, scenarios registry, scenario_dispatcher static slugs
@created: 2026-04-13
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.scenario_definition import ScenarioDefinition
from app.scenarios.registry import get_scenario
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
    ReportFetchRequest,
    RolesImportFromFileRequest,
    RpaRobinRunRequest,
    SetContentCurrentRequest,
    UploadCoursesBrowserRequest,
    UserGroupsChangeRequest,
)

# Совпадает с ключами _RUNNERS в scenario_dispatcher (кроме upload-courses-browser).
_STATIC_SLUG_MODEL: dict[str, type[BaseModel]] = {
    "set-content-current": SetContentCurrentRequest,
    "user-groups-change": UserGroupsChangeRequest,
    "assign-arhan-roles": AssignArhanRolesRequest,
    "extend-measure-end": ExtendMeasureEndRequest,
    "analyze-login-export": AnalyzeLoginExportRequest,
    "change-rd-web-password": ChangeRdWebPasswordRequest,
    "archive-persons-from-report": ArchivePersonsFromReportRequest,
    "rpa-robin-run": RpaRobinRunRequest,
    "measure-enroll": MeasureEnrollRequest,
    "report-fetch": ReportFetchRequest,
    "persons-import-from-file": PersonsImportFromFileRequest,
    "certificates-export": CertificatesExportRequest,
    "person-groups-export": PersonGroupsExportRequest,
    "measure-progress-export": MeasureProgressExportRequest,
    "roles-import-from-file": RolesImportFromFileRequest,
    "install-courses-simple": InstallCoursesSimpleRequest,
    "install-courses-full": InstallCoursesFullRequest,
    "delete-loaded-files": DeleteLoadedFilesRequest,
    "install-courses-folder": InstallCoursesFolderRequest,
}


def resolve_body_model_for_slug(db: Session, slug: str) -> type[BaseModel]:
    """Определяет модель тела запуска по slug (статический / браузер / только БД)."""
    s = (slug or "").strip()
    if s in _STATIC_SLUG_MODEL:
        return _STATIC_SLUG_MODEL[s]
    if s == "upload-courses-browser":
        return UploadCoursesBrowserRequest
    row = (
        db.query(ScenarioDefinition)
        .filter(ScenarioDefinition.slug == s, ScenarioDefinition.is_active.is_(True))
        .first()
    )
    if row:
        return DynamicScenarioRunRequest
    if get_scenario(s) is not None:
        raise ValueError(
            f"Сценарий «{s}» пока не поддерживается планировщиком (нет generic run_scenario_task)."
        )
    raise ValueError(f"Сценарий «{s}» не найден в каталоге и в БД")


def validate_payload_to_model(db: Session, slug: str, payload: dict[str, Any]) -> BaseModel:
    model = resolve_body_model_for_slug(db, slug)
    return model.model_validate(payload)


def extract_sdo_connection_id(body: BaseModel) -> uuid.UUID | None:
    sid = getattr(body, "sdo_connection_id", None)
    if sid is None:
        return None
    if isinstance(sid, uuid.UUID):
        return sid
    try:
        return uuid.UUID(str(sid))
    except Exception:
        return None


def scenario_type_for_slug(db: Session, slug: str, body: BaseModel) -> str:
    s = (slug or "").strip()
    from app.scenarios.registry import get_scenario_with_db

    meta = get_scenario_with_db(db, s)
    if meta and meta.get("scenario_type"):
        return str(meta["scenario_type"])
    row = db.query(ScenarioDefinition).filter(ScenarioDefinition.slug == s).first()
    if row:
        return row.scenario_type or "api"
    return "api"
