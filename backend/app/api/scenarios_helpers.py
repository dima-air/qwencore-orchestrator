"""
@file: scenarios_helpers.py
@description: Общие хелперы для роутеров сценариев (подключения СДО, пути к файлам).
@created: 2026-03-24
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.app_settings_service import get_str_setting
from app.models.sdo_connection import SdoConnection
from app.models.stored_file import StoredFile
from app.schemas.files import SMARTLMS_DIR_BUNDLE_CONTENT_TYPE
from app.schemas.scenarios import RpaRobinRunRequest
from app.services.encryption import decrypt_secret
from app.services.sdo_client import SDOClient
from app.services.sdo_connection_client import sdo_client_from_connection


def validate_rpa_robin_body(body: RpaRobinRunRequest) -> None:
    if body.robot70_enabled:
        if not (body.robot70_base_url or "").strip() or not (body.robot_conf_el or "").strip():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Робот 70 включён: задайте robot70_base_url и robot_conf_el.",
            )
    if body.espp_enabled:
        if not (body.espp_base_url or "").strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="ESPP включён: задайте espp_base_url.")
        if not (body.espp_user or "").strip() or not (body.espp_password or "").strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="ESPP включён: задайте espp_user и espp_password.")


def stored_export_path(db: Session, file_id: UUID, allowed_suffixes: tuple[str, ...]) -> Path:
    row = db.query(StoredFile).filter(StoredFile.id == file_id).first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл не найден")
    root = Path(get_settings().upload_dir)
    path = root / row.storage_relpath
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл отсутствует на диске")
    low = row.original_filename.lower()
    if not any(low.endswith(s) for s in allowed_suffixes):
        human = ", ".join(s for s in allowed_suffixes)
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Нужен файл с расширением {human}",
        )
    return path


def stored_text_export_path(db: Session, file_id: UUID) -> Path:
    return stored_export_path(db, file_id, (".csv", ".txt"))


def stored_excel_path(db: Session, file_id: UUID) -> Path:
    return stored_export_path(db, file_id, (".xlsx", ".xlsm"))


def stored_zip_path(db: Session, file_id: UUID) -> Path:
    return stored_export_path(db, file_id, (".zip",))


def resolve_course_assets_directory(raw: str) -> Path:
    """Каталог на ФС сервера API с SCORM/обложками (имена файлов как в Excel)."""
    s = (raw or "").strip()
    if not s:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Пустой путь к каталогу с SCORM и обложками",
        )
    if "\x00" in s:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Недопустимые символы в пути")
    p = Path(s).expanduser()
    try:
        resolved = p.resolve()
    except OSError as e:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Некорректный путь к каталогу: {e}",
        ) from e
    if not resolved.is_dir():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Каталог не найден или недоступен процессу API (проверьте путь на сервере SmartLMS)",
        )
    return resolved


def stored_directory_bundle_path(db: Session, bundle_id: UUID) -> Path:
    """Каталог с файлами после POST /api/files/upload-directory (запись в upload_dir/dir_bundles/{id})."""
    row = db.query(StoredFile).filter(StoredFile.id == bundle_id).first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Набор файлов (папка) не найден")
    if row.content_type != SMARTLMS_DIR_BUNDLE_CONTENT_TYPE:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Указанный UUID не относится к загруженной папке пакетов",
        )
    s = get_settings()
    root = Path(get_str_setting(db, "upload_dir", s.upload_dir))
    p = (root / row.storage_relpath).resolve()
    try:
        p.relative_to(root.resolve())
    except ValueError as e:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Некорректный путь к загруженной папке",
        ) from e
    if not p.is_dir():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail="Каталог загруженных пакетов отсутствует на диске",
        )
    return p


def connection_web_creds(
    db: Session,
    sdo_connection_id: UUID,
) -> tuple[SdoConnection, str, str]:
    conn = db.query(SdoConnection).filter(SdoConnection.id == sdo_connection_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    if not conn.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Подключение выключено")
    if conn.web_login_enc is None or conn.web_password_enc is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="В подключении СДО не заданы веб-логин и пароль (нужны для /lms/Do)",
        )
    try:
        login = decrypt_secret(conn.web_login_enc)
        password = decrypt_secret(conn.web_password_enc)
    except ValueError as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e
    return conn, login, password


def connection_signed_api(db: Session, sdo_connection_id: UUID) -> tuple[SdoConnection, SDOClient]:
    """Подключение с App ID + secret key (REST v2 с MD5-подписью)."""
    conn = db.query(SdoConnection).filter(SdoConnection.id == sdo_connection_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    if not conn.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Подключение выключено")
    try:
        client = sdo_client_from_connection(conn)
    except ValueError as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e
    return conn, client


def connection_web_and_signed_api(
    db: Session,
    sdo_connection_id: UUID,
) -> tuple[SdoConnection, str, str, SDOClient]:
    """Веб-логин + подписанный REST (как prodlenie)."""
    conn, login, password = connection_web_creds(db, sdo_connection_id)
    try:
        api_client = sdo_client_from_connection(conn)
    except ValueError as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e
    return conn, login, password, api_client
