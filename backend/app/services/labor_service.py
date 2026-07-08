"""
@file: labor_service.py
@description: Планирование нарядов (bin-packing по каталогу ТНК) для учёта трудозатрат.
@dependencies: sqlalchemy
@created: 2026-03-28
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tnk_catalog_entry import TnkCatalogEntry


@dataclass
class PlannedLaborOrder:
    """Один планируемый наряд."""

    tnk_catalog_entry_id: uuid.UUID
    work_kind: str
    process_name: str
    subprocess_name: str
    tnk_name: str
    assignment: str
    resolution: str | None
    short_description: str | None
    full_description: str | None
    pack_quantity: int


def plan_orders_for_subprocess(
    db: Session,
    *,
    catalog_type: str,
    subprocess_name: str,
    work_counts: dict[str, int],
) -> list[PlannedLaborOrder]:
    """
    Для каждого вида работ (work_kind) и запрошенного количества строит список нарядов
    по логике Flask hello.py: сортировка строк каталога по pack_quantity desc, жадное списание.
    """
    out: list[PlannedLaborOrder] = []
    for work_kind, raw_count in work_counts.items():
        if raw_count <= 0:
            continue
        remaining = int(raw_count)
        stmt = (
            select(TnkCatalogEntry)
            .where(
                TnkCatalogEntry.catalog_type == catalog_type,
                TnkCatalogEntry.subprocess_name == subprocess_name,
                TnkCatalogEntry.work_kind == work_kind,
            )
            .order_by(TnkCatalogEntry.pack_quantity.desc(), TnkCatalogEntry.sort_order.asc())
        )
        rows = list(db.scalars(stmt).all())
        if not rows:
            continue
        while remaining > 0:
            progressed = False
            for row in rows:
                pq = max(1, int(row.pack_quantity or 1))
                while pq <= remaining:
                    out.append(
                        PlannedLaborOrder(
                            tnk_catalog_entry_id=row.id,
                            work_kind=row.work_kind,
                            process_name=row.process_name,
                            subprocess_name=row.subprocess_name,
                            tnk_name=row.tnk_name,
                            assignment=row.assignment,
                            resolution=row.resolution,
                            short_description=row.short_description,
                            full_description=row.full_description,
                            pack_quantity=pq,
                        )
                    )
                    remaining -= pq
                    progressed = True
            if not progressed:
                break
    return out


def plan_orders_for_process(
    db: Session,
    *,
    catalog_type: str,
    process_name: str,
    work_counts: dict[str, int],
) -> list[PlannedLaborOrder]:
    """
    Как plan_orders_for_subprocess, но все строки каталога с данным «Процесс»
    (несколько подпроцессов → один список видов работ, как в UI каталога ТНК).
    """
    out: list[PlannedLaborOrder] = []
    pn = process_name.strip()
    if not pn:
        return out
    ct = (catalog_type or "").strip() or "sdo"
    for work_kind, raw_count in work_counts.items():
        if raw_count <= 0:
            continue
        remaining = int(raw_count)
        stmt = (
            select(TnkCatalogEntry)
            .where(
                TnkCatalogEntry.catalog_type == ct,
                TnkCatalogEntry.process_name == pn,
                TnkCatalogEntry.work_kind == work_kind,
            )
            .order_by(TnkCatalogEntry.pack_quantity.desc(), TnkCatalogEntry.sort_order.asc())
        )
        rows = list(db.scalars(stmt).all())
        if not rows:
            continue
        while remaining > 0:
            progressed = False
            for row in rows:
                pq = max(1, int(row.pack_quantity or 1))
                while pq <= remaining:
                    out.append(
                        PlannedLaborOrder(
                            tnk_catalog_entry_id=row.id,
                            work_kind=row.work_kind,
                            process_name=row.process_name,
                            subprocess_name=row.subprocess_name,
                            tnk_name=row.tnk_name,
                            assignment=row.assignment,
                            resolution=row.resolution,
                            short_description=row.short_description,
                            full_description=row.full_description,
                            pack_quantity=pq,
                        )
                    )
                    remaining -= pq
                    progressed = True
            if not progressed:
                break
    return out


def plan_orders_for_process_group(
    db: Session,
    *,
    catalog_type: str,
    process_names: list[str],
    work_counts: dict[str, int],
) -> list[PlannedLaborOrder]:
    """План по объединению нескольких точных значений колонки «Процесс» (разные строки справочника)."""
    names = [n.strip() for n in process_names if n and str(n).strip()]
    seen: set[str] = set()
    uniq: list[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            uniq.append(n)
    if not uniq:
        return []
    ct = (catalog_type or "").strip() or "sdo"
    out: list[PlannedLaborOrder] = []
    for work_kind, raw_count in work_counts.items():
        if raw_count <= 0:
            continue
        remaining = int(raw_count)
        stmt = (
            select(TnkCatalogEntry)
            .where(
                TnkCatalogEntry.catalog_type == ct,
                TnkCatalogEntry.process_name.in_(uniq),
                TnkCatalogEntry.work_kind == work_kind,
            )
            .order_by(TnkCatalogEntry.pack_quantity.desc(), TnkCatalogEntry.sort_order.asc())
        )
        rows = list(db.scalars(stmt).all())
        if not rows:
            continue
        while remaining > 0:
            progressed = False
            for row in rows:
                pq = max(1, int(row.pack_quantity or 1))
                while pq <= remaining:
                    out.append(
                        PlannedLaborOrder(
                            tnk_catalog_entry_id=row.id,
                            work_kind=row.work_kind,
                            process_name=row.process_name,
                            subprocess_name=row.subprocess_name,
                            tnk_name=row.tnk_name,
                            assignment=row.assignment,
                            resolution=row.resolution,
                            short_description=row.short_description,
                            full_description=row.full_description,
                            pack_quantity=pq,
                        )
                    )
                    remaining -= pq
                    progressed = True
            if not progressed:
                break
    return out


def plan_orders_for_system(
    db: Session,
    *,
    system_name: str,
    system_type: str,
    task_counts: dict[str, int],
) -> list[PlannedLaborOrder]:
    """
    План нарядов по логике hello.py /create: строки каталога с (Система, Тип),
    для каждой выбранной задачи (work_kind = «Название» в Excel) — count копий наряда.
    """
    out: list[PlannedLaborOrder] = []
    sn = system_name.strip()
    st = system_type.strip()
    for work_kind, raw_count in task_counts.items():
        if raw_count <= 0:
            continue
        count = int(raw_count)
        wk = work_kind.strip()
        if not wk:
            continue
        stmt = (
            select(TnkCatalogEntry)
            .where(
                TnkCatalogEntry.system_name == sn,
                TnkCatalogEntry.system_type == st,
                TnkCatalogEntry.work_kind == wk,
            )
            .order_by(TnkCatalogEntry.sort_order.asc(), TnkCatalogEntry.pack_quantity.desc())
        )
        rows = list(db.scalars(stmt).all())
        if not rows:
            continue
        row = rows[0]
        for _ in range(count):
            out.append(
                PlannedLaborOrder(
                    tnk_catalog_entry_id=row.id,
                    work_kind=row.work_kind,
                    process_name=row.process_name,
                    subprocess_name=row.subprocess_name,
                    tnk_name=row.tnk_name,
                    assignment=row.assignment,
                    resolution=row.resolution,
                    short_description=row.short_description,
                    full_description=row.full_description,
                    pack_quantity=max(1, int(row.pack_quantity or 1)),
                )
            )
    return out


def planned_to_dict(p: PlannedLaborOrder) -> dict[str, Any]:
    return {
        "tnk_catalog_entry_id": str(p.tnk_catalog_entry_id),
        "work_kind": p.work_kind,
        "process_name": p.process_name,
        "subprocess_name": p.subprocess_name,
        "tnk_name": p.tnk_name,
        "assignment": p.assignment,
        "resolution": p.resolution,
        "short_description": p.short_description,
        "full_description": p.full_description,
        "pack_quantity": p.pack_quantity,
    }
