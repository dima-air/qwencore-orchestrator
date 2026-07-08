"""
@file: connection_resolver.py
@description: Унифицированное описание использованных подключений для аудита (USS).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID


def build_connections_used_audit(
    *,
    sdo_connection_id: UUID | None = None,
    connection_requirements: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Формирует JSON для scenario_runs.connections_used без секретов.
    Расширяется при появлении ESPP/AIHIT в общем контуре запуска.
    """
    out: dict[str, Any] = {"bindings": []}
    if sdo_connection_id is not None:
        out["bindings"].append(
            {
                "type": "sdo_connection",
                "connection_id": str(sdo_connection_id),
            }
        )
    if connection_requirements:
        out["declared_requirements"] = connection_requirements
    return out
