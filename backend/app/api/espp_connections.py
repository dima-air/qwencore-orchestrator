"""
@file: espp_connections.py
@description: CRUD подключений ЕСПП (REST + веб SM9).
@created: 2026-03-28
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_labor_access
from app.db.session import get_db
from app.models.espp_connection import EsppConnection
from app.models.user import User
from app.schemas.labor import EsppConnectionCreate, EsppConnectionRead, EsppConnectionUpdate
from app.services.encryption import decrypt_secret, encrypt_secret
from app.services.espp_changes_service import fetch_change_list
from app.services.espp_diag_logging import espp_user_hint
from app.services.espp_hello_import import (
    resolve_default_hello_py_path,
    sync_connection_by_id_from_hello_file,
)

router = APIRouter(prefix="/espp-connections", tags=["espp-connections"])
logger = logging.getLogger(__name__)


def _espp_connection_read(
    row: EsppConnection,
    *,
    with_rest_user_hint: bool = False,
    hello_sync_notice: str | None = None,
) -> EsppConnectionRead:
    base = EsppConnectionRead.model_validate(row)
    if not with_rest_user_hint and hello_sync_notice is None:
        return base
    updates: dict[str, str | None] = {}
    if with_rest_user_hint:
        try:
            u = decrypt_secret(row.rest_user_enc).strip()
            updates["rest_user_hint"] = espp_user_hint(u)
        except ValueError:
            updates["rest_user_hint"] = "(ошибка расшифровки секрета, проверьте SDO_ENCRYPTION_KEY)"
    if hello_sync_notice is not None:
        updates["hello_sync_notice"] = hello_sync_notice
    return base.model_copy(update=updates)


@router.get("", response_model=list[EsppConnectionRead])
def list_espp_connections(
    db: Session = Depends(get_db),
    user: User = Depends(require_labor_access),
    include_inactive: bool = Query(
        False, description="Показать отключённые (is_active=false); только admin"
    ),
) -> list[EsppConnection]:
    show_inactive = include_inactive and user.role == "admin"
    q = select(EsppConnection).order_by(EsppConnection.is_active.desc(), EsppConnection.name.asc())
    if not show_inactive:
        q = q.where(EsppConnection.is_active.is_(True))
    return list(db.scalars(q).all())


@router.post("", response_model=EsppConnectionRead, status_code=status.HTTP_201_CREATED)
def create_espp_connection(
    body: EsppConnectionCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> EsppConnectionRead:
    row = EsppConnection(
        name=body.name.strip(),
        rest_base_url=body.rest_base_url.strip(),
        web_base_url=body.web_base_url.strip(),
        rest_user_enc=encrypt_secret(body.rest_user),
        rest_password_enc=encrypt_secret(body.rest_password),
        default_view_query=body.default_view_query.strip(),
        verify_tls=body.verify_tls,
        is_active=body.is_active,
        notes=body.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _espp_connection_read(row, with_rest_user_hint=False)


@router.get("/{conn_id}", response_model=EsppConnectionRead)
def get_espp_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> EsppConnectionRead:
    row = db.get(EsppConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    return _espp_connection_read(row, with_rest_user_hint=True)


@router.patch("/{conn_id}", response_model=EsppConnectionRead)
def update_espp_connection(
    conn_id: uuid.UUID,
    body: EsppConnectionUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> EsppConnectionRead:
    row = db.get(EsppConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        row.name = data["name"].strip()
    if "rest_base_url" in data and data["rest_base_url"] is not None:
        row.rest_base_url = data["rest_base_url"].strip()
    if "web_base_url" in data and data["web_base_url"] is not None:
        row.web_base_url = data["web_base_url"].strip()
    if "rest_user" in data and data["rest_user"] is not None:
        u = str(data["rest_user"]).strip()
        if u:
            row.rest_user_enc = encrypt_secret(u)
            logger.info(
                "PATCH espp-connections: rest_user обновлён connection_id=%s espp_user_len=%s",
                conn_id,
                len(u),
            )
    if "rest_password" in data and data["rest_password"] is not None:
        p = str(data["rest_password"]).strip()
        if p:
            row.rest_password_enc = encrypt_secret(p)
            logger.info(
                "PATCH espp-connections: rest_password обновлён connection_id=%s password_len=%s",
                conn_id,
                len(p),
            )
    if "default_view_query" in data and data["default_view_query"] is not None:
        row.default_view_query = data["default_view_query"].strip()
    if "is_active" in data and data["is_active"] is not None:
        row.is_active = data["is_active"]
    if "verify_tls" in data and data["verify_tls"] is not None:
        row.verify_tls = data["verify_tls"]
    if "notes" in data:
        row.notes = data["notes"]
    db.commit()
    db.refresh(row)
    return _espp_connection_read(row, with_rest_user_hint=True)


@router.post("/{conn_id}/sync-doc-hello", response_model=EsppConnectionRead)
def sync_espp_connection_from_doc_hello(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
    hello_py: str | None = Query(
        None,
        description="Путь к hello.py на машине, где работает API (по умолчанию Doc/Сервер — копия/hello.py)",
    ),
    verify_tls: bool | None = Query(
        None,
        description="Проверка TLS; если не задано — true для https://, false для http://",
    ),
) -> EsppConnectionRead:
    """Подставить URL, VIEW_QUERY и EsppUser/EsppPassword из hello.py (как seed_espp_connections.py)."""
    path = Path(hello_py).expanduser().resolve() if hello_py else resolve_default_hello_py_path()
    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"Файл hello.py не найден на сервере API: {path}",
        )
    try:
        row = sync_connection_by_id_from_hello_file(
            db,
            connection_id=conn_id,
            hello_path=path,
            verify_tls_override=verify_tls,
        )
    except ValueError as e:
        if str(e) == "Подключение не найдено":
            raise HTTPException(status_code=404, detail=str(e)) from e
        raise HTTPException(status_code=400, detail=str(e)) from e
    db.commit()
    db.refresh(row)
    notice = (
        "Учётные данные REST (EsppUser/EsppPassword), URL и VIEW_QUERY заменены значениями из файла "
        f"{path.name} на сервере API. Ранее сохранённый вручную пароль перезаписан."
    )
    logger.warning(
        "sync-doc-hello: connection_id=%s credentials_overwritten_from=%s",
        conn_id,
        path,
    )
    return _espp_connection_read(row, with_rest_user_hint=True, hello_sync_notice=notice)


@router.delete("/{conn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_espp_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    """Мягкое отключение: is_active=false, запись и секреты сохраняются (как СДО)."""
    row = db.get(EsppConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    if not row.is_active:
        return None
    row.is_active = False
    db.commit()
    return None


@router.post("/{conn_id}/test")
def test_espp_connection(
    conn_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict[str, object]:
    row = db.get(EsppConnection, conn_id)
    if not row:
        raise HTTPException(status_code=404, detail="Подключение не найдено")
    if not row.is_active:
        return {"ok": False, "error": "Подключение отключено"}
    try:
        user = decrypt_secret(row.rest_user_enc).strip()
        password = decrypt_secret(row.rest_password_enc).strip()
        logger.info(
            "espp-connections/test: расшифровка ok connection_id=%s espp_user=%s password_len=%s",
            conn_id,
            espp_user_hint(user),
            len(password),
        )
        items = fetch_change_list(
            rest_base_url=row.rest_base_url,
            user=user,
            password=password,
            view_query=row.default_view_query,
            verify_tls=row.verify_tls,
            timeout=60.0,
            cache_connection_id=row.id,
            skip_cache=True,
        )
        return {"ok": True, "count": len(items)}
    except Exception as e:
        err = str(e)
        if "Unauthorized" in err:
            from urllib.parse import urlparse

            pu = urlparse(row.rest_base_url.strip())
            err = (
                f"ЕСПП ({pu.netloc}) отклонил учётку {espp_user_hint(user)} "
                f"(password_len={len(password)}). "
                "Пароль REST-учётки скорее всего устарел — уточните у администраторов ЕСПП."
            )
        return {"ok": False, "error": err[:500]}
