"""
@file: db_commit.py
@description: Обёртка commit с понятными ошибками при нарушении ограничений БД.
@created: 2026-03-27
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


class DuplicateSdoConnectionNameError(Exception):
    """Нарушение уникальности имени в sdo_connections."""


def commit_session_or_raise(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raw = str(getattr(e, "orig", e))
        if "ix_sdo_connections_name" in raw:
            raise DuplicateSdoConnectionNameError from e
        raise
