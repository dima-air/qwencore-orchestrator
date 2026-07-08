"""
@file: analyze_login_export.py
@description: Разбор pipe-separated выгрузки логов входа (часть логики Doc/get_logs.txt без UNC).
@created: 2026-03-23
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_PIPE = re.compile(r"\s*\|\s*")

_COL_CANDIDATES = {
    "login": ("slogintime", "logintime", "login_time"),
    "logout": ("slogouttime", "logouttime", "logout_time"),
    "node": ("snodename", "nodename", "node"),
    "sid": ("sid", "sessionid", "session_id"),
}


def _norm_key(s: str) -> str:
    return re.sub(r"\W+", "", s.strip().lower())


def _pick_column(headers: list[str], candidates: tuple[str, ...]) -> str | None:
    norm_map = {_norm_key(h): h for h in headers}
    for c in candidates:
        nk = _norm_key(c)
        if nk in norm_map:
            return norm_map[nk]
    return None


def run_analyze_login_export(path: Path, *, encoding: str = "utf-8") -> dict[str, Any]:
    raw = path.read_text(encoding=encoding, errors="replace")
    lines = [ln.rstrip("\n\r") for ln in raw.splitlines() if ln.strip()]
    if len(lines) > 2:
        lines = lines[:-2]

    if not lines:
        return {
            "row_count": 0,
            "columns": [],
            "nodes_distinct": [],
            "sessions_preview": [],
        }

    header_parts = [p.strip() for p in _PIPE.split(lines[0]) if p.strip() != ""]
    columns = header_parts
    rows: list[dict[str, str]] = []
    for line in lines[1:]:
        parts = [p.strip() for p in _PIPE.split(line)]
        if len(parts) < len(columns):
            continue
        if len(parts) > len(columns):
            parts = parts[: len(columns)]
        rows.append(dict(zip(columns, parts)))

    col_login = _pick_column(columns, _COL_CANDIDATES["login"])
    col_logout = _pick_column(columns, _COL_CANDIDATES["logout"])
    col_node = _pick_column(columns, _COL_CANDIDATES["node"])
    col_sid = _pick_column(columns, _COL_CANDIDATES["sid"])

    nodes: set[str] = set()
    preview: list[dict[str, str | None]] = []
    for r in rows:
        if col_node:
            v = r.get(col_node, "").strip()
            if v:
                nodes.add(v)
        preview.append(
            {
                "login_time": r.get(col_login, "").strip() if col_login else None,
                "logout_time": r.get(col_logout, "").strip() if col_logout else None,
                "node": r.get(col_node, "").strip() if col_node else None,
                "session_id": r.get(col_sid, "").strip() if col_sid else None,
            }
        )

    max_preview = 200
    return {
        "row_count": len(rows),
        "columns": columns,
        "nodes_distinct": sorted(nodes)[:100],
        "sessions_preview": preview[:max_preview],
    }
