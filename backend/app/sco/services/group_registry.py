"""
@file: group_registry.py
@description: Справочник рабочих групп модуля СЦО.
@dependencies: sqlalchemy, app.sco.models
@created: 2026-03-25
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.sco.models import ScoGroupRegistry


def register_groups(names: list[str], source: str) -> list[str]:
    names = [str(n).strip() for n in names if n and str(n).strip()]
    if not names:
        return []

    now = datetime.now(timezone.utc).isoformat()
    new_names: list[str] = []

    with SessionLocal() as session:
        existing = set(session.execute(select(ScoGroupRegistry.name)).scalars().all())
        for name in names:
            if name not in existing:
                session.add(
                    ScoGroupRegistry(
                        name=name,
                        source=source,
                        enabled=1,
                        is_new=1,
                        first_seen_at=now,
                    )
                )
                new_names.append(name)
                existing.add(name)
        session.commit()

    return new_names


def get_enabled_groups(source: str | None = None) -> set[str]:
    with SessionLocal() as session:
        stmt = select(ScoGroupRegistry.name).where(ScoGroupRegistry.enabled == 1)
        if source:
            stmt = stmt.where(ScoGroupRegistry.source == source)
        rows = session.execute(stmt).scalars().all()
    return set(rows)


def count_group_registry_rows() -> int:
    """Число записей в справочнике РГ (для режима фильтрации)."""
    with SessionLocal() as session:
        n = session.execute(select(func.count()).select_from(ScoGroupRegistry)).scalar_one()
    return int(n or 0)


def get_new_groups_count() -> int:
    with SessionLocal() as session:
        stmt = (
            select(func.count())
            .select_from(ScoGroupRegistry)
            .where(ScoGroupRegistry.is_new == 1)
        )
        count = session.execute(stmt).scalar_one() or 0
    return int(count)


def get_all_groups() -> list[dict]:
    with SessionLocal() as session:
        rows = (
            session.execute(select(ScoGroupRegistry).order_by(ScoGroupRegistry.name))
            .scalars()
            .all()
        )
        return [
            {
                "name": r.name,
                "source": r.source,
                "enabled": bool(r.enabled),
                "is_new": bool(r.is_new),
                "first_seen_at": r.first_seen_at,
            }
            for r in rows
        ]


def update_group(name: str, enabled: bool) -> None:
    with SessionLocal() as session:
        row = (
            session.execute(select(ScoGroupRegistry).where(ScoGroupRegistry.name == name))
            .scalar_one_or_none()
        )
        if row:
            row.enabled = 1 if enabled else 0
            session.commit()


def acknowledge_all() -> int:
    with SessionLocal() as session:
        rows = (
            session.execute(select(ScoGroupRegistry).where(ScoGroupRegistry.is_new == 1))
            .scalars()
            .all()
        )
        count = 0
        for r in rows:
            r.is_new = 0
            count += 1
        session.commit()
    return count


def delete_group(name: str) -> bool:
    with SessionLocal() as session:
        row = (
            session.execute(select(ScoGroupRegistry).where(ScoGroupRegistry.name == name))
            .scalar_one_or_none()
        )
        if row:
            session.delete(row)
            session.commit()
            return True
    return False


def toggle_all(enabled: bool) -> int:
    val = 1 if enabled else 0
    with SessionLocal() as session:
        rows = session.execute(select(ScoGroupRegistry)).scalars().all()
        count = 0
        for r in rows:
            if r.enabled != val:
                r.enabled = val
                count += 1
        session.commit()
    return count
