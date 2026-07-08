"""Классификация транзиентных ошибок для повторов Celery (оркестратор сценариев)."""

from __future__ import annotations

import httpx


def is_transient_orchestrator_exception(exc: BaseException) -> bool:
    """Ошибки сети/транспорта, при которых имеет смысл повторить задачу Celery."""
    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code in (429, 502, 503, 504)
    return isinstance(
        exc,
        (
            httpx.ConnectError,
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.ConnectTimeout,
            httpx.RemoteProtocolError,
            httpx.NetworkError,
            httpx.PoolTimeout,
        ),
    )
