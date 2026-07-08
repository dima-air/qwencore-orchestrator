"""
@file: upload_browser_excel_layout.py
@description: Автовыбор раскладки столбцов Excel для сценария upload-courses-browser (Техучеба vs Интерфейсный RPA).
@dependencies: openpyxl, upload_courses_browser._EXCEL_LAYOUTS
@created: 2026-03-27
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.scenarios.orchestrator.upload_courses_browser import _EXCEL_LAYOUTS

_PKG_NAME_RE = re.compile(r"\.(zip|rar|jar|pif)(\s|$)", re.IGNORECASE)
_PKG_HINT_RE = re.compile(r"scorm|пакет|package|archive|архив", re.IGNORECASE)


def _norm_cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    s = str(v).strip().lower()
    return re.sub(r"\s+", " ", s)


def _row_tuple_to_map(row: tuple[Any, ...], max_col: int = 17) -> dict[str, str]:
    out: dict[str, str] = {}
    for i, v in enumerate(row[:max_col], start=1):
        out[get_column_letter(i)] = _norm_cell(v)
    return out


def _col_header_score(text: str, keywords: tuple[str, ...]) -> int:
    if not text:
        return 0
    s = 0
    for k in keywords:
        if k in text:
            s += 2
    return min(s, 10)


def _looks_like_package_filename(s: str) -> bool:
    t = (s or "").strip()
    if len(t) < 4:
        return False
    if _PKG_NAME_RE.search(t):
        return True
    if ".zip" in t.lower() or ".rar" in t.lower():
        return True
    if len(t) > 6 and _PKG_HINT_RE.search(t):
        return True
    return False


def _looks_like_dateish(s: str) -> bool:
    t = (s or "").strip()
    if not t:
        return False
    if re.match(r"^\d{1,2}[./-]\d{1,2}[./-]\d{2,4}", t):
        return True
    if re.search(r"\d{4}-\d{2}-\d{2}", t):
        return True
    return False


def detect_upload_browser_excel_layout(
    path: Path,
    *,
    sheet_name: str | None = None,
    max_sample_row: int = 28,
) -> dict[str, Any]:
    """
    Возвращает suggested_layout: install_simple | install_simple_by_filename | interface_rpa,
    confidence, hints, scores (для отладки).
    """
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if (sheet_name or "").strip():
            sn = sheet_name.strip()
            if sn not in wb.sheetnames:
                names = ", ".join(wb.sheetnames)
                raise ValueError(f"Лист «{sn}» не найден. Доступны: {names}")
            ws = wb[sn]
        else:
            ws = wb.active
        rows: list[tuple[Any, ...]] = list(
            ws.iter_rows(min_row=1, max_row=max(2, max_sample_row), max_col=17, values_only=True),
        )
    finally:
        wb.close()

    if not rows:
        return {
            "suggested_layout": "install_simple",
            "confidence": "low",
            "hints": ["Файл или лист пуст — оставлена раскладка по умолчанию (Техучеба / INSTALL)."],
            "scores": {},
        }

    header = _row_tuple_to_map(rows[0])
    samples = [_row_tuple_to_map(r) for r in rows[1:]]

    # Заголовки: Техучеба / INSTALL (D,E,G,K,L,N) vs Интерфейсный RPA (C,F,J,N,O,Q)
    kw_pkg = ("файл", "scorm", "пакет", "zip", "архив", "archive", "package", "имя", "название")
    kw_sec = ("раздел", "код", "section", "код раздела")
    kw_grp = ("группа", "мероприят", "measure", "гр.")
    kw_ds = ("дата", "начал", "start", "начало")
    kw_de = ("оконч", "end", "заверш", "конец", "дата")
    kw_id = ("id", "курс", "контент", "content", "выход")

    si_h = (
        _col_header_score(header.get("D", ""), kw_pkg)
        + _col_header_score(header.get("E", ""), kw_sec)
        + _col_header_score(header.get("G", ""), kw_grp)
        + _col_header_score(header.get("K", ""), kw_ds)
        + _col_header_score(header.get("L", ""), kw_de)
        + _col_header_score(header.get("N", ""), kw_id)
    )
    ir_h = (
        _col_header_score(header.get("C", ""), kw_pkg)
        + _col_header_score(header.get("F", ""), kw_sec)
        + _col_header_score(header.get("J", ""), kw_grp)
        + _col_header_score(header.get("N", ""), kw_ds + ("дата",))
        + _col_header_score(header.get("O", ""), kw_de + ("дата",))
        + _col_header_score(header.get("Q", ""), kw_id)
    )

    d_pkgs = sum(1 for m in samples if _looks_like_package_filename(m.get("D", "")))
    c_pkgs = sum(1 for m in samples if _looks_like_package_filename(m.get("C", "")))

    d_dates = sum(
        1
        for m in samples
        if _looks_like_dateish(m.get("K", "")) and _looks_like_dateish(m.get("L", ""))
    )
    no_dates = sum(
        1
        for m in samples
        if _looks_like_dateish(m.get("N", "")) and _looks_like_dateish(m.get("O", ""))
    )

    si_d = d_pkgs * 4 + min(d_dates, 5) * 2
    ir_d = c_pkgs * 4 + min(no_dates, 5) * 2

    si_total = si_h * 2 + si_d
    ir_total = ir_h * 2 + ir_d

    hints: list[str] = []
    scores: dict[str, int] = {
        "install_simple_total": si_total,
        "interface_rpa_total": ir_total,
        "install_simple_header": si_h,
        "interface_rpa_header": ir_h,
        "package_like_col_d_rows": d_pkgs,
        "package_like_col_c_rows": c_pkgs,
    }

    if ir_total > si_total + 4:
        layout = "interface_rpa"
        margin = ir_total - si_total
        hints.append("По заголовкам и/или данным ближе к шаблону «Интерфейсный RPA» (пакет в C, даты N–O, ID в Q).")
    elif si_total > ir_total + 4:
        layout = "install_simple"
        margin = si_total - ir_total
        hints.append("По заголовкам и/или данным ближе к шаблону Техучеба / INSTALL (пакет в D, даты K–L, ID в N).")
    else:
        # Ничья: чуть сильнее доверяем данным пакета
        if c_pkgs > d_pkgs + 1:
            layout = "interface_rpa"
            margin = 2
            hints.append("Заголовки неоднозначны; в столбце C чаще встречаются имена пакетов — выбран «Интерфейсный RPA».")
        elif d_pkgs > c_pkgs + 1:
            layout = "install_simple"
            margin = 2
            hints.append("Заголовки неоднозначны; в столбце D чаще встречаются имена пакетов — выбрана раскладка Техучеба / INSTALL.")
        else:
            layout = "install_simple"
            margin = 0
            hints.append("Признаки слабые — по умолчанию Техучеба / INSTALL; при необходимости смените вручную.")

    if layout == "install_simple":
        a_filled = sum(1 for m in samples if (m.get("A", "") or "").strip() != "")
        d_pkg_rows = [m for m in samples if _looks_like_package_filename(m.get("D", ""))]
        a_empty_with_d = sum(1 for m in d_pkg_rows if not (m.get("A", "") or "").strip())
        scores["rows_col_a_nonempty"] = a_filled
        scores["rows_d_package_col_a_empty"] = a_empty_with_d
        if a_filled <= 1 and a_empty_with_d >= 3 and d_pkgs >= 3:
            layout = "install_simple_by_filename"
            hints.append(
                "Столбец A почти пуст, обработка по строкам с непустым D — раскладка «Техучеба без A».",
            )

    if margin >= 12:
        confidence = "high"
    elif margin >= 5:
        confidence = "medium"
    else:
        confidence = "low"

    if layout not in _EXCEL_LAYOUTS:
        layout = "install_simple"
        confidence = "low"
        hints.append("Не удалось сопоставить с известными шаблонами — выбрана раскладка Техучеба / INSTALL.")

    return {
        "suggested_layout": layout,
        "confidence": confidence,
        "hints": hints[:4],
        "scores": scores,
    }
