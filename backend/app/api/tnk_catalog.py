"""
@file: tnk_catalog.py
@description: CRUD каталога ТНК, фильтры, массовые операции, импорт/экспорт Excel, списки для визарда списания.
@dependencies: openpyxl, sqlalchemy, fastapi
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import Select, delete, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_labor_access
from app.db.session import get_db
from app.models.tnk_catalog_entry import TnkCatalogEntry
from app.models.user import User
from app.schemas.labor import (
    TnkBulkCreateBody,
    TnkBulkDeleteBody,
    TnkBulkIdsResult,
    TnkBulkPatchBody,
    TnkCatalogEntryCreate,
    TnkCatalogEntryRead,
    TnkCatalogEntryUpdate,
    TnkDistinctFieldsResponse,
    TnkSystemPair,
)
from app.services.tnk_excel_export import export_tnk_catalog_entries_to_xlsx_bytes
from app.services.tnk_excel_import import import_tnk_catalog_from_bytes

router = APIRouter(prefix="/tnk-catalog", tags=["tnk-catalog"])

_STR_NOT_EMPTY = (
    "catalog_type",
    "process_name",
    "subprocess_name",
    "work_kind",
    "tnk_name",
    "assignment",
)


def _apply_tnk_filters(
    stmt: Select[Any],
    *,
    catalog_type: str | None = None,
    subprocess_name: str | None = None,
    process_contains: str | None = None,
    system_name: str | None = None,
    system_type: str | None = None,
    assignment_contains: str | None = None,
    work_kind_contains: str | None = None,
    tnk_name_contains: str | None = None,
    q: str | None = None,
) -> Select[Any]:
    if catalog_type and catalog_type.strip():
        stmt = stmt.where(TnkCatalogEntry.catalog_type == catalog_type.strip())
    if subprocess_name and subprocess_name.strip():
        stmt = stmt.where(TnkCatalogEntry.subprocess_name == subprocess_name.strip())
    if process_contains and process_contains.strip():
        t = f"%{process_contains.strip()}%"
        stmt = stmt.where(TnkCatalogEntry.process_name.ilike(t))
    if system_name and system_name.strip():
        stmt = stmt.where(TnkCatalogEntry.system_name == system_name.strip())
    if system_type and system_type.strip():
        stmt = stmt.where(TnkCatalogEntry.system_type == system_type.strip())
    if assignment_contains and assignment_contains.strip():
        t = f"%{assignment_contains.strip()}%"
        stmt = stmt.where(TnkCatalogEntry.assignment.ilike(t))
    if work_kind_contains and work_kind_contains.strip():
        t = f"%{work_kind_contains.strip()}%"
        stmt = stmt.where(TnkCatalogEntry.work_kind.ilike(t))
    if tnk_name_contains and tnk_name_contains.strip():
        t = f"%{tnk_name_contains.strip()}%"
        stmt = stmt.where(TnkCatalogEntry.tnk_name.ilike(t))
    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                TnkCatalogEntry.subprocess_name.ilike(term),
                TnkCatalogEntry.work_kind.ilike(term),
                TnkCatalogEntry.tnk_name.ilike(term),
                TnkCatalogEntry.process_name.ilike(term),
                TnkCatalogEntry.assignment.ilike(term),
                TnkCatalogEntry.system_name.ilike(term),
                TnkCatalogEntry.system_type.ilike(term),
            )
        )
    return stmt


def _apply_patch_to_row(row: TnkCatalogEntry, data: dict[str, Any]) -> None:
    for key, val in data.items():
        if key in _STR_NOT_EMPTY and val is not None:
            if isinstance(val, str) and not val.strip():
                raise HTTPException(
                    status_code=400,
                    detail=f"Поле «{key}» не может быть пустой строкой",
                )
        setattr(row, key, val)


@router.get("/distinct-fields", response_model=TnkDistinctFieldsResponse)
def distinct_fields(
    catalog_type: str = Query(default="sdo"),
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> TnkDistinctFieldsResponse:
    """Уникальные значения для фильтров UI (процесс, подпроцесс, система, группа и т.д.)."""
    ct = catalog_type.strip() or "sdo"
    base = TnkCatalogEntry.catalog_type == ct
    processes = [
        str(x)
        for x in db.scalars(
            select(TnkCatalogEntry.process_name)
            .where(base)
            .distinct()
            .order_by(TnkCatalogEntry.process_name)
        ).all()
        if x
    ]
    subs = [
        str(x)
        for x in db.scalars(
            select(TnkCatalogEntry.subprocess_name)
            .where(base)
            .distinct()
            .order_by(TnkCatalogEntry.subprocess_name)
        ).all()
        if x
    ]
    assigns = [
        str(x)
        for x in db.scalars(
            select(TnkCatalogEntry.assignment)
            .where(base)
            .distinct()
            .order_by(TnkCatalogEntry.assignment)
        ).all()
        if x
    ]
    stmt_pairs = (
        select(TnkCatalogEntry.system_name, TnkCatalogEntry.system_type)
        .where(
            base,
            TnkCatalogEntry.system_name.isnot(None),
            TnkCatalogEntry.system_type.isnot(None),
            TnkCatalogEntry.system_name != "",
            TnkCatalogEntry.system_type != "",
        )
        .distinct()
        .order_by(TnkCatalogEntry.system_name, TnkCatalogEntry.system_type)
    )
    pairs: list[TnkSystemPair] = []
    for sn, st in db.execute(stmt_pairs).all():
        if sn and st:
            pairs.append(TnkSystemPair(system_name=str(sn).strip(), system_type=str(st).strip()))
    kinds = [
        str(x)
        for x in db.scalars(
            select(TnkCatalogEntry.work_kind).where(base).distinct().order_by(TnkCatalogEntry.work_kind)
        ).all()
        if x
    ]
    return TnkDistinctFieldsResponse(
        process_names=processes,
        subprocess_names=subs,
        assignments=assigns,
        system_pairs=pairs,
        work_kinds=kinds,
    )


@router.get("/export")
def export_tnk_excel(
    catalog_type: str | None = Query(default=None, description="Фильтр по типу каталога"),
    subprocess_name: str | None = None,
    process_contains: str | None = None,
    system_name: str | None = None,
    system_type: str | None = None,
    assignment_contains: str | None = None,
    work_kind_contains: str | None = None,
    tnk_name_contains: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Response:
    """Выгрузка в Excel (те же колонки, что ожидает импорт / выгрузка для правки справочника)."""
    stmt = select(TnkCatalogEntry).order_by(
        TnkCatalogEntry.catalog_type,
        TnkCatalogEntry.subprocess_name,
        TnkCatalogEntry.work_kind,
        TnkCatalogEntry.sort_order,
    )
    stmt = _apply_tnk_filters(
        stmt,
        catalog_type=catalog_type,
        subprocess_name=subprocess_name,
        process_contains=process_contains,
        system_name=system_name,
        system_type=system_type,
        assignment_contains=assignment_contains,
        work_kind_contains=work_kind_contains,
        tnk_name_contains=tnk_name_contains,
        q=q,
    )
    rows = list(db.scalars(stmt).all())
    payload = export_tnk_catalog_entries_to_xlsx_bytes(rows)
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="tnk-catalog.xlsx"'},
    )


@router.post("/bulk-delete", response_model=TnkBulkIdsResult)
def bulk_delete_tnk(
    body: TnkBulkDeleteBody,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TnkBulkIdsResult:
    res = db.execute(delete(TnkCatalogEntry).where(TnkCatalogEntry.id.in_(body.ids)))
    db.commit()
    return TnkBulkIdsResult(deleted=res.rowcount or 0)


@router.post("/bulk-patch", response_model=TnkBulkIdsResult)
def bulk_patch_tnk(
    body: TnkBulkPatchBody,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TnkBulkIdsResult:
    data = body.patch.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="В patch нет полей для изменения")
    n = 0
    for eid in body.ids:
        row = db.get(TnkCatalogEntry, eid)
        if not row:
            continue
        _apply_patch_to_row(row, data)
        n += 1
    db.commit()
    return TnkBulkIdsResult(updated=n)


@router.post("/bulk-create", response_model=TnkBulkIdsResult, status_code=status.HTTP_201_CREATED)
def bulk_create_tnk(
    body: TnkBulkCreateBody,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TnkBulkIdsResult:
    for item in body.entries:
        db.add(TnkCatalogEntry(**item.model_dump()))
    db.commit()
    return TnkBulkIdsResult(created=len(body.entries))


@router.get("/subprocesses", response_model=list[str])
def list_distinct_subprocesses(
    catalog_type: str = Query(default="sdo", description="Тип каталога (sdo и т.д.)"),
    process_name: str | None = Query(
        default=None,
        description="Если задано — только подпроцессы строк с этим точным значением колонки «Процесс»",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> list[str]:
    """Уникальные подпроцессы из каталога ТНК (как колонка «Подпроцесс» в hello.py)."""
    ct = (catalog_type or "").strip() or "sdo"
    stmt = select(TnkCatalogEntry.subprocess_name).where(TnkCatalogEntry.catalog_type == ct).distinct()
    pn = (process_name or "").strip()
    if pn:
        stmt = stmt.where(TnkCatalogEntry.process_name == pn)
    stmt = stmt.order_by(TnkCatalogEntry.subprocess_name)
    return [str(x) for x in db.scalars(stmt).all() if x]


@router.get("/systems", response_model=list[TnkSystemPair])
def list_distinct_system_pairs(
    catalog_type: str | None = Query(
        default=None,
        description="Опционально: только записи с данным catalog_type (например sdo)",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> list[TnkSystemPair]:
    """Уникальные пары (Система, Тип) для режима нарядов по системе (hello.py /create)."""
    stmt = (
        select(TnkCatalogEntry.system_name, TnkCatalogEntry.system_type)
        .where(
            TnkCatalogEntry.system_name.isnot(None),
            TnkCatalogEntry.system_type.isnot(None),
            TnkCatalogEntry.system_name != "",
            TnkCatalogEntry.system_type != "",
        )
    )
    if catalog_type and catalog_type.strip():
        stmt = stmt.where(TnkCatalogEntry.catalog_type == catalog_type.strip())
    stmt = stmt.distinct().order_by(TnkCatalogEntry.system_name, TnkCatalogEntry.system_type)
    rows = list(db.execute(stmt).all())
    out: list[TnkSystemPair] = []
    for sn, st in rows:
        if sn is None or st is None:
            continue
        s1, s2 = str(sn).strip(), str(st).strip()
        if s1 and s2:
            out.append(TnkSystemPair(system_name=s1, system_type=s2))
    return out


@router.get("/tasks-by-system", response_model=list[TnkCatalogEntryRead])
def list_entries_by_system(
    system_name: str = Query(..., min_length=1, description="Колонка «Система» в Excel ТНК"),
    system_type: str = Query(..., min_length=1, description="Колонка «Тип»"),
    catalog_type: str | None = Query(
        default=None, description="Опционально: фильтр по типу каталога"
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> list[TnkCatalogEntry]:
    """Строки каталога для пары (Система, Тип); «Название задачи» = work_kind."""
    stmt = (
        select(TnkCatalogEntry)
        .where(
            TnkCatalogEntry.system_name == system_name.strip(),
            TnkCatalogEntry.system_type == system_type.strip(),
        )
        .order_by(TnkCatalogEntry.work_kind, TnkCatalogEntry.sort_order)
    )
    if catalog_type and catalog_type.strip():
        stmt = stmt.where(TnkCatalogEntry.catalog_type == catalog_type.strip())
    return list(db.scalars(stmt).all())


@router.get("/work-kinds", response_model=list[str])
def list_distinct_work_kinds(
    subprocess_name: str | None = Query(
        default=None,
        description="Подпроцесс: виды работ только для этой строки подпроцесса",
    ),
    process_name: Annotated[
        list[str],
        Query(
            description=(
                "Один или несколько точных имён процесса; повторите параметр для объединения "
                "(несколько вариантов названия одного логического процесса в справочнике)"
            ),
        ),
    ] = [],
    catalog_type: str = Query(default="sdo"),
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> list[str]:
    """Уникальные виды работ по подпроцессу или по одному/нескольким процессам (колонка «Вид работ»)."""
    ct = (catalog_type or "").strip() or "sdo"
    seen_pn: set[str] = set()
    pn_list: list[str] = []
    for raw in process_name:
        p = str(raw).strip()
        if p and p not in seen_pn:
            seen_pn.add(p)
            pn_list.append(p)
    sp = (subprocess_name or "").strip()
    if pn_list and sp:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Укажите либо process_name (один или несколько), либо subprocess_name",
        )
    if pn_list:
        stmt = (
            select(TnkCatalogEntry.work_kind)
            .where(
                TnkCatalogEntry.catalog_type == ct,
                TnkCatalogEntry.process_name.in_(pn_list),
            )
            .distinct()
            .order_by(TnkCatalogEntry.work_kind)
        )
        return [str(x) for x in db.scalars(stmt).all() if x]
    if sp:
        stmt = (
            select(TnkCatalogEntry.work_kind)
            .where(
                TnkCatalogEntry.catalog_type == ct,
                TnkCatalogEntry.subprocess_name == sp,
            )
            .distinct()
            .order_by(TnkCatalogEntry.work_kind)
        )
        return [str(x) for x in db.scalars(stmt).all() if x]
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Нужен subprocess_name или хотя бы одно значение process_name",
    )


@router.get("", response_model=list[TnkCatalogEntryRead])
def list_tnk(
    catalog_type: str | None = None,
    subprocess_name: str | None = None,
    process_contains: str | None = None,
    system_name: str | None = None,
    system_type: str | None = None,
    assignment_contains: str | None = None,
    work_kind_contains: str | None = None,
    tnk_name_contains: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_labor_access),
) -> list[TnkCatalogEntry]:
    stmt = select(TnkCatalogEntry).order_by(
        TnkCatalogEntry.subprocess_name, TnkCatalogEntry.work_kind, TnkCatalogEntry.sort_order
    )
    stmt = _apply_tnk_filters(
        stmt,
        catalog_type=catalog_type,
        subprocess_name=subprocess_name,
        process_contains=process_contains,
        system_name=system_name,
        system_type=system_type,
        assignment_contains=assignment_contains,
        work_kind_contains=work_kind_contains,
        tnk_name_contains=tnk_name_contains,
        q=q,
    )
    return list(db.scalars(stmt).all())


@router.patch("/{entry_id}", response_model=TnkCatalogEntryRead)
def patch_tnk(
    entry_id: uuid.UUID,
    body: TnkCatalogEntryUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TnkCatalogEntry:
    row = db.get(TnkCatalogEntry, entry_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="Нет полей для обновления")
    _apply_patch_to_row(row, data)
    db.commit()
    db.refresh(row)
    return row


@router.post("", response_model=TnkCatalogEntryRead, status_code=status.HTTP_201_CREATED)
def create_tnk(
    body: TnkCatalogEntryCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TnkCatalogEntry:
    row = TnkCatalogEntry(**body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tnk(
    entry_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    row = db.get(TnkCatalogEntry, entry_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")
    db.delete(row)
    db.commit()


@router.post("/import-excel", response_model=dict[str, int])
async def import_tnk_excel(
    file: UploadFile = File(...),
    catalog_type: str = "sdo",
    sheet_tnk: str = "ТНК",
    replace: bool = Query(
        False,
        description="Удалить все строки с данным catalog_type перед импортом (полная замена справочника)",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict[str, int]:
    """Импорт из Excel «ТНК+Исполнители» / «База данных ТНК СДО» (гибкие имена колонок)."""
    raw = await file.read()
    ct = catalog_type.strip() or "sdo"
    if replace:
        db.execute(delete(TnkCatalogEntry).where(TnkCatalogEntry.catalog_type == ct))
        db.flush()
    try:
        imported = import_tnk_catalog_from_bytes(db, raw, catalog_type=ct, sheet_tnk=sheet_tnk)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db.commit()
    return {"imported": imported}
