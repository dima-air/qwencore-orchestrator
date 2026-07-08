"""
@file: executor_xlsx_import.py
@description: Импорт исполнителей ЕСПП из листа Excel «Исполнители» (hello1.py: ID, ФИО, Пол, Логин/Пароль/Код в ЕСПП).
@dependencies: openpyxl, sqlalchemy
@created: 2026-03-25
"""

from __future__ import annotations

import io
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.executor import Executor

# Значения «Пол», ошибочно попадавшие в espp_login из‑за старого fuzzy match «пользователь» ⊃ «пол».
_BOGUS_LOGIN_MARKERS = frozenset({"м", "ж", "m", "f"})


def _norm_header(s: str) -> str:
    return str(s).strip().lower().replace("\n", " ").replace("ё", "е")


def _cell(row: tuple[object, ...], idx: int | None) -> str:
    if idx is None or idx >= len(row):
        return ""
    v = row[idx]
    return "" if v is None else str(v).strip()


def _col_exact(headers_raw: list[str], *labels: str) -> int | None:
    headers = [_norm_header(h) for h in headers_raw]
    for lab in labels:
        want = _norm_header(lab)
        for i, h in enumerate(headers):
            if h == want:
                return i
    return None


def _col_contains(
    headers_raw: list[str],
    fragment: str,
    *,
    min_header_len: int = 4,
) -> int | None:
    """Ищем fragment как подстроку в заголовке (fragment ⊆ header). Без обратного match header ⊆ fragment."""
    frag = _norm_header(fragment)
    if not frag:
        return None
    for i, raw in enumerate(headers_raw):
        h = _norm_header(raw)
        if len(h) < min_header_len:
            continue
        if frag in h:
            return i
    return None


def _first_of(headers_raw: list[str], specs: tuple[tuple[str, int], ...]) -> int | None:
    """Перебираем фрагменты по приоритету (hello1: «Логин в ЕСПП» раньше общего «логин»)."""
    for frag, mhl in specs:
        idx = _col_contains(headers_raw, frag, min_header_len=mhl)
        if idx is not None:
            return idx
    return None


def _resolve_columns(header: list[str]) -> dict[str, int | None]:
    """
    Колонки как в Doc/hello1.py (лист «Исполнители»):
    ID, ФИО / Имя отчество, Пол, Логин в ЕСПП, Пароль в ЕСПП, Код в ЕСПП.
    """
    H = header
    idx_personnel = _col_exact(H, "id")
    if idx_personnel is None:
        idx_personnel = _col_contains(H, "табельный", min_header_len=5)

    idx_name = _col_exact(H, "фио")
    if idx_name is None:
        idx_name = _first_of(
            H,
            (
                ("имя, отчество", 6),
                ("имя отчество", 6),
                ("сотрудник", 5),
                ("фио", 3),
                ("отображаемое имя", 8),
            ),
        )

    idx_gender = _col_exact(H, "пол", "м/ж", "м ж", "sex")

    idx_login = _first_of(
        H,
        (
            ("логин в еспп", 5),
            ("логин еспп", 5),
            ("esppuser", 4),
            ("espplogin", 5),
            ("логин", 8),
        ),
    )

    idx_password = _first_of(
        H,
        (
            ("пароль в еспп", 5),
            ("пароль еспп", 5),
            ("espppassword", 5),
            ("пароль", 6),
        ),
    )

    idx_code = _first_of(
        H,
        (
            ("код в еспп", 5),
            ("код еспп", 5),
            ("код исполнителя", 6),
            ("assignee", 4),
        ),
    )

    return {
        "personnel_id": idx_personnel,
        "display_name": idx_name,
        "gender": idx_gender,
        "login": idx_login,
        "password": idx_password,
        "code": idx_code,
    }


def import_executors_from_bytes(
    db: Session,
    raw: bytes,
    *,
    sheet_name: str = "Исполнители",
) -> tuple[int, int]:
    """Возвращает (число новых, число обновлённых)."""
    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise ValueError(
                f"Лист «{sheet_name}» не найден. Доступны: {', '.join(wb.sheetnames)}"
            )
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    return _import_executor_rows(db, rows)


def import_executors_from_path(
    db: Session,
    path: Path,
    *,
    sheet_name: str = "Исполнители",
) -> tuple[int, int]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
        else:
            ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    return _import_executor_rows(db, rows)


def _is_bogus_espp_login(login: str) -> bool:
    s = login.strip()
    if not s:
        return True
    if len(s) <= 2 and s.lower() in _BOGUS_LOGIN_MARKERS:
        return True
    return False


def _import_executor_rows(db: Session, rows: list[tuple[object, ...] | None]) -> tuple[int, int]:
    if not rows:
        return 0, 0
    header = [str(c).strip() if c is not None else "" for c in rows[0]]
    cmap = _resolve_columns(header)
    idx_login = cmap["login"]
    idx_code = cmap["code"]
    idx_name = cmap["display_name"]
    idx_pw = cmap["password"]
    idx_pid = cmap["personnel_id"]
    idx_gender = cmap["gender"]
    if idx_login is None or idx_code is None:
        raise ValueError(
            "В заголовке листа нужны колонки логина ЕСПП и кода исполнителя "
            "(ожидаются «Логин в ЕСПП» и «Код в ЕСПП», см. hello1.py / ТНК+Исполнители.xlsx)."
        )

    imported = 0
    updated = 0
    for r in rows[1:]:
        if not r:
            continue
        login = _cell(r, idx_login)
        code = _cell(r, idx_code)
        if not login or not code:
            continue
        if _is_bogus_espp_login(login):
            continue
        display = _cell(r, idx_name) if idx_name is not None else login
        if not display:
            display = login
        password = _cell(r, idx_pw) if idx_pw is not None else ""
        personnel_id = _cell(r, idx_pid) if idx_pid is not None else ""
        gender = _cell(r, idx_gender) if idx_gender is not None else ""

        existing: Executor | None = None
        pid_key = personnel_id.strip()
        if pid_key:
            existing = db.scalar(
                select(Executor).where(Executor.source_personnel_id == pid_key)
            )
        if existing is None:
            existing = db.scalar(select(Executor).where(Executor.espp_login == login))

        if existing:
            existing.display_name = display
            existing.espp_login = login
            existing.espp_assignee_code = code
            existing.espp_password = password
            if pid_key:
                existing.source_personnel_id = pid_key
            if gender:
                existing.gender = gender[:8]
            updated += 1
        else:
            db.add(
                Executor(
                    display_name=display,
                    espp_login=login,
                    espp_password=password,
                    espp_assignee_code=code,
                    source_personnel_id=pid_key or None,
                    gender=(gender[:8] if gender else None),
                )
            )
            imported += 1
    return imported, updated
