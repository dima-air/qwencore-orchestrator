"""
@file: executor_dedupe.py
@description: Слияние дубликатов исполнителей по ФИО (оставляем запись с логином ЕСПП как в hello1.py).
@dependencies: sqlalchemy
@created: 2026-03-29
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.executor import Executor
from app.models.labor_order import LaborOrder

_BOGUS_LOGINS = frozenset(
    {"м", "ж", "m", "f", "м.", "ж.", "муж", "жен"}
)


def _norm_display_name(name: str) -> str:
    t = (name or "").strip().lower()
    t = re.sub(r"\s+", " ", t)
    return t


def _executor_quality_score(ex: Executor) -> int:
    lg = (ex.espp_login or "").strip()
    s = 0
    if "@" in lg:
        s += 200
    if len(lg) > 3 and lg.lower() not in _BOGUS_LOGINS:
        s += min(len(lg), 120)
    code = (ex.espp_assignee_code or "").strip()
    s += min(len(code), 80)
    if ex.source_personnel_id:
        s += 10
    return s


@dataclass(frozen=True)
class DedupeOutcome:
    groups_processed: int
    executors_removed: int
    labor_orders_reassigned: int


def deduplicate_executors_by_display_name(db: Session) -> DedupeOutcome:
    """
    Для одинакового ФИО (после нормализации) оставляет одну запись с наиболее «полными»
    учётными данными ЕСПП; остальные удаляет, наряды перепривязывает на оставшегося.
    """
    rows = list(db.scalars(select(Executor)).all())
    groups: dict[str, list[Executor]] = defaultdict(list)
    for ex in rows:
        key = _norm_display_name(ex.display_name)
        if not key:
            continue
        groups[key].append(ex)

    removed = 0
    reassigned = 0
    groups_touch = 0
    for _key, lst in groups.items():
        if len(lst) < 2:
            continue
        groups_touch += 1
        lst.sort(key=_executor_quality_score, reverse=True)
        keeper = lst[0]
        for dup in lst[1:]:
            orders = list(
                db.scalars(select(LaborOrder).where(LaborOrder.executor_id == dup.id)).all()
            )
            for o in orders:
                o.executor_id = keeper.id
                reassigned += 1
            db.delete(dup)
            removed += 1

    return DedupeOutcome(
        groups_processed=groups_touch,
        executors_removed=removed,
        labor_orders_reassigned=reassigned,
    )
