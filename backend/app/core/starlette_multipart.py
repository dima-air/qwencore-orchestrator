"""
@file: starlette_multipart.py
@description: Поднимает лимиты multipart в Starlette (по умолчанию max_files=1000), иначе POST /upload-directory падает на больших SCORM-папках.
"""

from __future__ import annotations

from app.core.config import get_settings


def _multipart_limits_from_db() -> tuple[int, int]:
    """Лимиты из app_settings, если таблица доступна; иначе из Settings."""
    s = get_settings()
    max_f = s.multipart_max_files
    max_fields = s.multipart_max_fields
    try:
        from app.db.session import SessionLocal
        from app.services.app_settings_service import get_int_setting

        db = SessionLocal()
        try:
            max_f = get_int_setting(db, "multipart_max_files", max_f)
            max_fields = get_int_setting(db, "multipart_max_fields", max_fields)
        finally:
            db.close()
    except Exception:
        pass
    return max_f, max_fields


def apply_starlette_multipart_limits() -> None:
    """Вызывать при старте API и после смены multipart_* в админке."""
    from starlette._utils import AwaitableOrContextManagerWrapper
    from starlette.requests import Request

    default_files, default_fields = _multipart_limits_from_db()

    def form(
        self: Request,
        *,
        max_files: int | float = default_files,
        max_fields: int | float = default_fields,
        max_part_size: int = 1024 * 1024,
    ):
        return AwaitableOrContextManagerWrapper(
            self._get_form(max_files=max_files, max_fields=max_fields, max_part_size=max_part_size)
        )

    Request.form = form  # type: ignore[method-assign]
