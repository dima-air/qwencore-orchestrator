"""
@file: activity.py
@description: Ping активности сессии для мониторинга.
@created: 2026-03-27
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_and_jwt_payload
from app.db.session import get_db
from app.models.user import User
from app.models.user_visit_session import UserVisitSession

router = APIRouter(prefix="/activity", tags=["activity"])


@router.post("/ping")
def activity_ping(
    db: Session = Depends(get_db),
    pair: tuple[User, dict] = Depends(get_current_user_and_jwt_payload),
) -> dict[str, bool]:
    user, payload = pair
    jti = payload.get("jti")
    if not jti:
        return {"ok": True}
    try:
        sid = uuid.UUID(str(jti))
    except (ValueError, TypeError):
        return {"ok": True}
    sess = (
        db.query(UserVisitSession)
        .filter(UserVisitSession.id == sid, UserVisitSession.user_id == user.id)
        .first()
    )
    if not sess or sess.logout_at is not None:
        return {"ok": True}
    sess.last_activity_at = datetime.now(UTC)
    db.commit()
    return {"ok": True}
