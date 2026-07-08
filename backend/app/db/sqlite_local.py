"""
@file: sqlite_local.py
@description: Каталог для файла БД при DATABASE_URL=sqlite+… (отладка без PostgreSQL).
@dependencies: pathlib
@created: 2026-03-24
"""

from __future__ import annotations

from pathlib import Path


def ensure_sqlite_parent_dir(database_url: str) -> None:
    """Создаёт родительский каталог для пути в sqlite URL (не :memory:)."""
    if not database_url.startswith("sqlite"):
        return
    if ":memory:" in database_url:
        return
    path_part: str | None = None
    for prefix in ("sqlite+pysqlite:///", "sqlite:///", "sqlite+pysqlite:////"):
        if database_url.startswith(prefix):
            path_part = database_url[len(prefix) :].split("?", 1)[0]
            break
    if not path_part:
        return
    path = Path(path_part)
    if not path.is_absolute():
        path = Path.cwd() / path
    path.parent.mkdir(parents=True, exist_ok=True)
