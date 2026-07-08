"""
@file: scenarios_io.py
@description: Экспорт / импорт сценариев в формате .smartscenario (ZIP).
@created: 2026-04-08
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.user import User
from app.services.audit_log import AuditAction, get_audit_logger
from app.services.scenario_io import ScenarioExporter, ScenarioImporter

router = APIRouter(prefix="/scenarios", tags=["scenarios-io"])


@router.get("/export/{slug}")
async def export_scenario(
    slug: str,
    include_tests: bool = True,
    manifest_format: Literal["1.1", "2.0", "3.0"] = "1.1",
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> Response:
    """Экспортирует сценарий в .smartscenario ZIP-файл."""
    try:
        zip_bytes, filename = ScenarioExporter().export_to_bytes(
            slug=slug,
            db=db,
            include_tests=include_tests,
            manifest_format=manifest_format,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Scenario-Slug": slug,
        },
    )


@router.post("/import")
async def import_scenario(
    file: UploadFile,
    overwrite: bool = False,
    dry_run: bool = False,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    """Импортирует .smartscenario ZIP-файл в SmartLMS."""
    if not file.filename or not file.filename.endswith(".smartscenario"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Файл должен иметь расширение .smartscenario",
        )

    content = await file.read()
    result = ScenarioImporter().import_from_bytes(
        zip_bytes=content, db=db, overwrite=overwrite, dry_run=dry_run,
    )

    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"errors": result.errors},
        )

    if not result.is_dry_run:
        get_audit_logger(db).log(
            AuditAction.SCENARIO_IMPORT,
            user_id=admin.id,
            resource_type="scenario",
            resource_id=result.slug,
            details={"slug": result.slug, "title": (result.title or "")[:200]},
        )

    return {
        "success": True,
        "slug": result.slug,
        "title": result.title,
        "scenario_type": result.scenario_type,
        "dry_run": result.is_dry_run,
        "warnings": result.warnings,
        "manifest": result.manifest,
        "url": f"/scenarios/{result.slug}" if not result.is_dry_run else None,
        "message": (
            f"Сценарий «{result.title}» успешно импортирован"
            if not result.is_dry_run
            else f"Валидация прошла (dry_run). Slug: {result.slug}"
        ),
    }
