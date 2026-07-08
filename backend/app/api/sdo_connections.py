"""
@file: sdo_connections.py
@description: CRUD подключений к СДО и проверка доступности.
@created: 2026-03-23
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.config import get_settings
from app.db.session import get_db
from app.models.sdo_connection import SdoConnection
from app.models.user import User
from app.schemas.sdo_connection import (
    SdoConnectionCreate,
    SdoConnectionHealthResult,
    SdoConnectionRead,
    SdoConnectionSecretsPrefill,
    SdoConnectionUpdate,
    SdoPurgeInactiveResult,
)
from app.services.db_commit import DuplicateSdoConnectionNameError, commit_session_or_raise
from app.services.encryption import decrypt_secret, encrypt_secret
from app.services.sdo_api_probe import probe_signed_api_persons
from app.services.sdo_client import SDOClient
from app.services.sdo_health import check_connection_http, persist_health_result

router = APIRouter(prefix="/sdo-connections", tags=["sdo-connections"])


def _normalize_base_url(url: str) -> str:
    """Единый вид для сравнения (как при сохранении: без завершающего /)."""
    return str(url).strip().rstrip("/")


def to_read(obj: SdoConnection, *, reused_existing: bool = False) -> SdoConnectionRead:
    return SdoConnectionRead(
        id=obj.id,
        name=obj.name,
        base_url=obj.base_url,
        appid=obj.appid,
        environment=obj.environment,
        api_version=obj.api_version,
        is_default=obj.is_default,
        is_active=obj.is_active,
        verify_tls=obj.verify_tls,
        notes=obj.notes,
        created_by_id=obj.created_by_id,
        created_at=obj.created_at,
        updated_at=obj.updated_at,
        last_health_check=obj.last_health_check,
        last_health_status=obj.last_health_status,
        has_web_credentials=bool(obj.web_login_enc and obj.web_password_enc),
        reused_existing=reused_existing,
    )


def _find_existing_sdo_by_base_url(db: Session, normalized_url: str) -> SdoConnection | None:
    """
    Подключение с тем же URL (после нормализации), без дублей при каждом «новом» вводе.
    Приоритет: активные, по умолчанию, более ранние.
    """
    rows = (
        db.query(SdoConnection)
        .order_by(
            SdoConnection.is_active.desc(),
            SdoConnection.is_default.desc(),
            SdoConnection.created_at.asc(),
        )
        .all()
    )
    for row in rows:
        if _normalize_base_url(row.base_url) == normalized_url:
            return row
    return None


def clear_other_defaults(db: Session, except_id: UUID) -> None:
    db.query(SdoConnection).filter(SdoConnection.id != except_id).update({"is_default": False})


def _pick_new_default(db: Session, skip_id: UUID) -> None:
    """Если сбрасываем default у skip_id, назначить другое активное подключение."""
    other = (
        db.query(SdoConnection)
        .filter(
            SdoConnection.id != skip_id,
            SdoConnection.is_active.is_(True),
        )
        .order_by(SdoConnection.name.asc())
        .first()
    )
    if other:
        other.is_default = True


@router.get("", response_model=list[SdoConnectionRead])
def list_connections(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
    include_inactive: bool = Query(False, description="Показать отключённые (is_active=false)"),
) -> list[SdoConnectionRead]:
    q = db.query(SdoConnection)
    if not include_inactive:
        q = q.filter(SdoConnection.is_active.is_(True))
    rows = q.order_by(SdoConnection.is_active.desc(), SdoConnection.name.asc()).all()
    return [to_read(r) for r in rows]


@router.post("", response_model=SdoConnectionRead, status_code=status.HTTP_201_CREATED)
def create_connection(
    body: SdoConnectionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> SdoConnectionRead | JSONResponse:
    norm = _normalize_base_url(str(body.base_url))
    existing = _find_existing_sdo_by_base_url(db, norm)
    if existing is not None:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=to_read(existing, reused_existing=True).model_dump(mode="json"),
        )

    try:
        secret_enc = encrypt_secret(body.secretkey)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    web_login_enc = encrypt_secret(body.web_login) if body.web_login else None
    web_password_enc = encrypt_secret(body.web_password) if body.web_password else None

    conn = SdoConnection(
        name=body.name,
        base_url=norm,
        appid=body.appid,
        secretkey_enc=secret_enc,
        environment=body.environment,
        api_version=body.api_version,
        is_default=body.is_default,
        is_active=body.is_active,
        verify_tls=body.verify_tls,
        web_login_enc=web_login_enc,
        web_password_enc=web_password_enc,
        notes=body.notes,
        created_by_id=user.id,
    )
    db.add(conn)
    db.flush()
    if body.is_default:
        clear_other_defaults(db, conn.id)
    try:
        commit_session_or_raise(db)
    except DuplicateSdoConnectionNameError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Подключение с таким именем уже существует",
        ) from None
    db.refresh(conn)
    return to_read(conn)


@router.post("/purge-all-inactive", response_model=SdoPurgeInactiveResult)
def purge_all_inactive_sdo_connections(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoPurgeInactiveResult:
    """Безвозвратно удалить строки СДО с is_active=false (после мягкого «Отключить»)."""
    rows = db.query(SdoConnection).filter(SdoConnection.is_active.is_(False)).all()
    for row in rows:
        db.delete(row)
    db.commit()
    return SdoPurgeInactiveResult(deleted=len(rows))


@router.get("/{conn_id}", response_model=SdoConnectionRead)
def get_connection(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoConnectionRead:
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    return to_read(conn)


@router.get("/{conn_id}/secrets-for-scenario", response_model=SdoConnectionSecretsPrefill)
def get_secrets_for_scenario(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoConnectionSecretsPrefill:
    """Расшифрованные учётные данные для подстановки в форму сценария (Robin INSTALL и др.)."""
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    if not conn.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Подключение выключено")
    try:
        secretkey = decrypt_secret(conn.secretkey_enc)
    except ValueError as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e
    web_login = ""
    web_password = ""
    if conn.web_login_enc:
        try:
            web_login = decrypt_secret(conn.web_login_enc)
        except ValueError:
            web_login = ""
    if conn.web_password_enc:
        try:
            web_password = decrypt_secret(conn.web_password_enc)
        except ValueError:
            web_password = ""
    return SdoConnectionSecretsPrefill(
        base_url=conn.base_url,
        appid=conn.appid,
        secretkey=secretkey,
        web_login=web_login,
        web_password=web_password,
    )


@router.patch("/{conn_id}", response_model=SdoConnectionRead)
def update_connection(
    conn_id: UUID,
    body: SdoConnectionUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoConnectionRead:
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    data = body.model_dump(exclude_unset=True)

    if "secretkey" in data:
        sk = data.pop("secretkey")
        if sk:
            try:
                conn.secretkey_enc = encrypt_secret(sk)
            except ValueError as e:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e

    if "web_login" in data:
        wl = data.pop("web_login")
        conn.web_login_enc = encrypt_secret(wl) if wl else None
    if "web_password" in data:
        wp = data.pop("web_password")
        conn.web_password_enc = encrypt_secret(wp) if wp else None

    if "is_default" in data:
        is_def = data.pop("is_default")
        conn.is_default = bool(is_def)
        if is_def:
            clear_other_defaults(db, conn.id)

    for field in (
        "name",
        "base_url",
        "appid",
        "environment",
        "api_version",
        "is_active",
        "verify_tls",
        "notes",
    ):
        if field in data:
            val = data[field]
            if field == "base_url" and val is not None:
                val = _normalize_base_url(str(val))
            setattr(conn, field, val)

    try:
        commit_session_or_raise(db)
    except DuplicateSdoConnectionNameError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Подключение с таким именем уже существует",
        ) from None
    db.refresh(conn)
    return to_read(conn)


@router.delete("/{conn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    """Мягкое отключение: is_active=false, запись и секреты сохраняются."""
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    if not conn.is_active:
        return None
    was_default = conn.is_default
    conn.is_active = False
    conn.is_default = False
    if was_default:
        _pick_new_default(db, conn.id)
    db.commit()
    return None


@router.delete("/{conn_id}/purge", status_code=status.HTTP_204_NO_CONTENT)
def purge_sdo_connection_row(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    """Удалить запись из БД только если она уже отключена (is_active=false)."""
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    if conn.is_active:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Сначала отключите подключение, затем можно удалить строку из базы.",
        )
    db.delete(conn)
    db.commit()
    return None


@router.post("/{conn_id}/set-default", response_model=SdoConnectionRead)
def set_default_connection(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoConnectionRead:
    """Сделать подключение единственным по умолчанию (остальные is_default=False)."""
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    if not conn.is_active:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Нельзя назначить по умолчанию отключённое подключение",
        )
    conn.is_default = True
    clear_other_defaults(db, conn.id)
    db.commit()
    db.refresh(conn)
    return to_read(conn)


@router.post("/{conn_id}/test", response_model=SdoConnectionHealthResult)
def test_signed_api(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoConnectionHealthResult:
    """
    Проверка подписанного API v2: GET persons (минимальный список).
    Не пишет результат в last_health_* (в отличие от POST .../health).
    """
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    try:
        sk = decrypt_secret(conn.secretkey_enc)
    except Exception as e:
        return SdoConnectionHealthResult(ok=False, message=f"secret: {e!s}"[:500])
    settings = get_settings()
    client = SDOClient(
        conn.base_url,
        conn.appid,
        sk,
        verify_tls=conn.verify_tls,
        ca_bundle=settings.sdo_ca_bundle,
        timeout=30.0,
    )
    try:
        ok, code, msg = probe_signed_api_persons(client)
    finally:
        client.close()
    return SdoConnectionHealthResult(ok=ok, status_code=code, message=msg)


@router.post("/{conn_id}/health", response_model=SdoConnectionHealthResult)
def health_connection(
    conn_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> SdoConnectionHealthResult:
    conn = db.query(SdoConnection).filter(SdoConnection.id == conn_id).first()
    if not conn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Подключение не найдено")
    ok, status_code, message = check_connection_http(conn)
    persist_health_result(db, conn, ok)
    return SdoConnectionHealthResult(ok=ok, status_code=status_code, message=message)
