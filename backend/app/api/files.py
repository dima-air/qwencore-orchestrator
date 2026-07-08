"""
@file: files.py
@description: Загрузка файлов и извлечение ID из Excel для сценариев.
@created: 2026-03-24
"""

import uuid
from pathlib import Path, PurePosixPath
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.api.scenarios_helpers import stored_directory_bundle_path
from app.core.config import get_settings
from app.db.session import get_db
from app.services.app_settings_service import get_int_setting, get_str_setting
from app.models.stored_file import StoredFile
from app.models.user import User
from app.schemas.files import (
    SMARTLMS_DIR_BUNDLE_CONTENT_TYPE,
    DirectoryBundleExcelFiles,
    DirectoryBundleRead,
    ExtractedIds,
    StoredFileRead,
    UploadBrowserExcelLayoutResult,
)
from app.services.upload_browser_excel_layout import detect_upload_browser_excel_layout
from app.services.xlsx_ids import extract_ids_first_column

router = APIRouter(prefix="/files", tags=["files"])


def _upload_root(db: Session) -> Path:
    settings = get_settings()
    raw = get_str_setting(db, "upload_dir", settings.upload_dir)
    root = Path(raw)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_suffix(name: str) -> str:
    keep = "".join(c for c in name if c.isalnum() or c in "._- ")
    return (keep[:200] or "upload").strip()


def _safe_bundle_relative_path(filename: str | None) -> Path:
    s = (filename or "").replace("\\", "/").strip()
    if not s or s.startswith("/"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Некорректное относительное имя файла в папке",
        )
    parts = PurePosixPath(s).parts
    for part in parts:
        if part in (".", "..") or "\x00" in part:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Недопустимый компонент пути в папке",
            )
    return Path(*parts) if parts else Path("unnamed")


@router.post("", response_model=StoredFileRead, status_code=status.HTTP_201_CREATED)
async def upload_file(
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    file: UploadFile = File(...),
) -> StoredFileRead:
    settings = get_settings()
    max_b = get_int_setting(db, "max_upload_bytes", settings.max_upload_bytes)
    body = await file.read()
    if len(body) > max_b:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Файл слишком большой")
    fid = uuid.uuid4()
    suffix = _safe_suffix(file.filename or "file")
    relpath = f"{fid}_{suffix}"
    path = _upload_root(db) / relpath
    path.write_bytes(body)
    row = StoredFile(
        id=fid,
        original_filename=file.filename or "upload",
        content_type=file.content_type,
        size_bytes=len(body),
        storage_relpath=relpath,
        created_by_id=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return StoredFileRead.model_validate(row)


@router.post("/upload-directory", response_model=DirectoryBundleRead, status_code=status.HTTP_201_CREATED)
async def upload_directory(
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    files: list[UploadFile] = File(...),
) -> DirectoryBundleRead:
    """Сохраняет содержимое выбранной в браузере папки (webkitdirectory) в каталог на диске API."""
    settings = get_settings()
    max_files = settings.multipart_max_files
    if not files:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Папка пуста или файлы не переданы")
    if len(files) > max_files:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Слишком много файлов в папке (максимум {max_files})",
        )
    max_upload_b = get_int_setting(db, "max_upload_bytes", settings.max_upload_bytes)
    dir_cap = min(max_upload_b * 40, 800 * 1024 * 1024)
    bundle_id = uuid.uuid4()
    rel_base = f"dir_bundles/{bundle_id}"
    dest_root = _upload_root(db) / rel_base
    dest_root.mkdir(parents=True, exist_ok=True)
    total_bytes = 0
    count = 0
    for uf in files:
        rel = _safe_bundle_relative_path(uf.filename)
        target = (dest_root / rel).resolve()
        try:
            target.relative_to(dest_root.resolve())
        except ValueError as e:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Путь файла выходит за пределы папки",
            ) from e
        body = await uf.read()
        chunk = len(body)
        if total_bytes + chunk > dir_cap:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Суммарный размер файлов в папке превышает лимит",
            )
        total_bytes += chunk
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        count += 1
    row = StoredFile(
        id=bundle_id,
        original_filename="[smartlms] папка пакетов",
        content_type=SMARTLMS_DIR_BUNDLE_CONTENT_TYPE,
        size_bytes=total_bytes,
        storage_relpath=rel_base,
        created_by_id=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return DirectoryBundleRead(id=row.id, file_count=count, total_bytes=total_bytes)


@router.get("/directory-bundles/{bundle_id}/excel-files", response_model=DirectoryBundleExcelFiles)
def list_excel_files_in_directory_bundle(
    bundle_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> DirectoryBundleExcelFiles:
    """Список .xlsx/.xlsm в наборе после POST /upload-directory (для выбора Excel в одной папке с SCORM)."""
    root = stored_directory_bundle_path(db, bundle_id)
    names: set[str] = set()
    for pattern in ("*.xlsx", "*.xlsm"):
        for p in root.rglob(pattern):
            if p.is_file():
                rel = p.relative_to(root)
                names.add(str(rel).replace("\\", "/"))
    return DirectoryBundleExcelFiles(paths=sorted(names))


@router.get("/{file_id}/detect-upload-browser-layout", response_model=UploadBrowserExcelLayoutResult)
def detect_upload_browser_layout_endpoint(
    file_id: UUID,
    sheet_name: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> UploadBrowserExcelLayoutResult:
    """Анализ .xlsx/.xlsm для авто-подбора раскладки столбцов (Техучеба / INSTALL vs Интерфейсный RPA)."""
    row = db.query(StoredFile).filter(StoredFile.id == file_id).first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл не найден")
    low = row.original_filename.lower()
    if not low.endswith((".xlsx", ".xlsm")):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Поддерживаются только .xlsx / .xlsm",
        )
    path = _upload_root(db) / row.storage_relpath
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл отсутствует на диске")
    try:
        raw = detect_upload_browser_excel_layout(path, sheet_name=sheet_name)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Не удалось прочитать книгу: {e}",
        ) from e
    return UploadBrowserExcelLayoutResult.model_validate(raw)


@router.post("/{file_id}/extract-ids", response_model=ExtractedIds)
def extract_ids(
    file_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ExtractedIds:
    row = db.query(StoredFile).filter(StoredFile.id == file_id).first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл не найден")
    low = row.original_filename.lower()
    if not low.endswith((".xlsx", ".xlsm")):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Поддерживаются только .xlsx / .xlsm",
        )
    path = _upload_root(db) / row.storage_relpath
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл отсутствует на диске")
    ids = extract_ids_first_column(path)
    return ExtractedIds(ids=ids, count=len(ids))
