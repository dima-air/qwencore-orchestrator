"""
@file: scenario_recorder.py
@description: Сессии рекордера: шаги Playwright, заглушка BrowserScenario, сохранение в ScenarioDefinition.
@dependencies: sqlalchemy, scenario_io.register_scenario_in_catalog
@created: 2026-04-08
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.recording_session import RecordingSession
from app.models.scenario_definition import ScenarioDefinition
from app.services.recorder_privacy import mask_sensitive_playwright_code
from app.services.scenario_io import register_scenario_in_catalog
from app.monitoring.metrics import recorder_session_steps

# Ограничение размера снимка a11y на шаг (UTF-8), чтобы не раздувать JSON-сессии.
RECORDER_A11Y_SNAPSHOT_MAX_BYTES = 96 * 1024


def _truncate_utf8_bytes(s: str, max_bytes: int) -> str:
    b = s.encode("utf-8")
    if len(b) <= max_bytes:
        return s
    b = b[:max_bytes]
    while b and (b[-1] & 0xC0) == 0x80:
        b = b[:-1]
    return b.decode("utf-8", errors="ignore") + "\n…[truncated]"


def _prepare_a11y_snapshot(value: Any) -> str | None:
    """Нормализует опциональный снимок accessibility tree в строку (JSON или текст), с усечением."""
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        s = json.dumps(value, ensure_ascii=False)
    elif isinstance(value, str):
        s = value
    else:
        s = str(value)
    s = _truncate_utf8_bytes(s.strip(), RECORDER_A11Y_SNAPSHOT_MAX_BYTES)
    return s or None


# Роли, для которых Playwright-стиль get_by_role обычно устойчивее сырого CSS.
_A11Y_ACTION_ROLES = frozenset({
    "button",
    "link",
    "textbox",
    "searchbox",
    "checkbox",
    "radio",
    "combobox",
    "menuitem",
    "menuitemcheckbox",
    "menuitemradio",
    "tab",
    "switch",
    "slider",
})


def _a11y_stable_selector_hint(snapshot: str | None) -> str | None:
    """
    Из JSON-снимка (role/children) извлекает первую интерактивную роль и строку для комментария в stub-коде.
    Не заменяет записанный playwright_code — только подсказка для рефакторинга.
    """
    if not snapshot or not snapshot.strip():
        return None
    try:
        data: Any = json.loads(snapshot)
    except (json.JSONDecodeError, TypeError):
        return None

    def walk(node: Any) -> tuple[str, str | None] | None:
        if isinstance(node, dict):
            role = str(node.get("role") or "").strip().lower()
            raw_name = node.get("name")
            nm: str | None = None
            if raw_name is not None and str(raw_name).strip():
                nm = str(raw_name).strip()[:500]
            if role in _A11Y_ACTION_ROLES:
                return role, nm
            for ch in node.get("children") or []:
                hit = walk(ch)
                if hit:
                    return hit
        elif isinstance(node, list):
            for ch in node:
                hit = walk(ch)
                if hit:
                    return hit
        return None

    hit = walk(data)
    if not hit:
        return None
    role, name = hit
    rr = repr(role)
    if name:
        return f"page.get_by_role({rr}, name={repr(name)})"
    return f"page.get_by_role({rr})"


def _slugify_segment(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")[:48] or "rec"


def _recorder_steps_same_for_dedup(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Два шага считаем дубликатами, если совпадают kind, описание, код (после mask) и a11y."""
    return (
        str(a.get("kind") or "") == str(b.get("kind") or "")
        and str(a.get("action_description") or "").strip() == str(b.get("action_description") or "").strip()
        and str(a.get("playwright_code") or "").strip() == str(b.get("playwright_code") or "").strip()
        and str(a.get("a11y_snapshot") or "") == str(b.get("a11y_snapshot") or "")
    )


class ScenarioRecorderService:
    """Управление сессией записи и сохранением сценария в БД + каталог."""

    def start_session(
        self,
        db: Session,
        *,
        target_url: str,
        mode: str = "both",
        user_id: uuid.UUID | None = None,
    ) -> RecordingSession:
        session_id = str(uuid.uuid4())
        m = mode if mode in ("record", "analyze", "both", "autorun") else "both"
        row = RecordingSession(
            session_id=session_id,
            target_url=target_url.strip()[:500],
            status="recording",
            mode=m,
            recorded_steps=[],
            total_steps=0,
            created_by=user_id,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    def get_by_session_id(self, db: Session, session_id: str) -> RecordingSession | None:
        return db.query(RecordingSession).filter(RecordingSession.session_id == session_id).first()

    def list_sessions(self, db: Session, *, limit: int = 50, offset: int = 0) -> list[RecordingSession]:
        return (
            db.query(RecordingSession)
            .order_by(RecordingSession.started_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def set_browser_pid(self, db: Session, session_id: str, pid: int | None) -> RecordingSession | None:
        row = self.get_by_session_id(db, session_id)
        if not row:
            return None
        row.browser_pid = pid
        db.commit()
        db.refresh(row)
        return row

    def mark_session_error(self, db: Session, session_id: str, message: str) -> RecordingSession | None:
        row = self.get_by_session_id(db, session_id)
        if not row:
            return None
        row.status = "error"
        row.error_message = (message or "")[:5000]
        row.stopped_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
        return row

    def append_screenshot(
        self,
        db: Session,
        session_id: str,
        *,
        base64_png: str,
        step_index: int | None = None,
    ) -> RecordingSession:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        shots = list(row.screenshots or [])
        shots.append({
            "ts": datetime.now(timezone.utc).isoformat(),
            "base64": base64_png[:400_000],
            "step_index": step_index,
        })
        row.screenshots = shots[-80:]
        db.commit()
        db.refresh(row)
        return row

    def delete_session(self, db: Session, session_id: str) -> bool:
        row = self.get_by_session_id(db, session_id)
        if not row:
            return False
        db.delete(row)
        db.commit()
        return True

    def remove_step_at(self, db: Session, session_id: str, index: int) -> RecordingSession:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        if row.status != "recording":
            raise ValueError("Сессия не в состоянии recording")
        steps = list(row.recorded_steps or [])
        if index < 0 or index >= len(steps):
            raise ValueError("Неверный индекс шага")
        del steps[index]
        row.recorded_steps = steps
        row.total_steps = len(steps)
        db.commit()
        db.refresh(row)
        return row

    def append_step(
        self,
        db: Session,
        session_id: str,
        *,
        action_description: str,
        playwright_code: str,
        kind: str = "web_ui",
        a11y_snapshot: Any = None,
    ) -> RecordingSession:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        if row.status != "recording":
            raise ValueError("Сессия не в состоянии recording")
        steps = list(row.recorded_steps or [])
        snap = _prepare_a11y_snapshot(a11y_snapshot)
        new_step: dict[str, Any] = {
            "action_description": action_description.strip(),
            "playwright_code": mask_sensitive_playwright_code(playwright_code),
            "kind": kind,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        if snap is not None:
            new_step["a11y_snapshot"] = snap
        if steps and _recorder_steps_same_for_dedup(steps[-1], new_step):
            steps[-1] = new_step
        else:
            steps.append(new_step)
        row.recorded_steps = steps
        row.total_steps = len(steps)
        db.commit()
        db.refresh(row)
        recorder_session_steps.observe(float(row.total_steps))
        return row

    def stop_session(self, db: Session, session_id: str) -> RecordingSession:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        if row.status not in ("recording",):
            raise ValueError("Сессия уже остановлена")
        row.status = "stopped"
        row.stopped_at = datetime.now(timezone.utc)
        row.generated_code = self._generate_stub_code(row)
        row.suggested_schema = self._default_parameters_schema()
        row.recording_artifact = self._default_recording_artifact_v2(row)
        db.commit()
        db.refresh(row)
        recorder_session_steps.observe(float(row.total_steps or len(row.recorded_steps or [])))
        return row

    def set_page_analysis(self, db: Session, session_id: str, analysis: dict[str, Any]) -> RecordingSession:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        row.page_analysis = analysis
        db.commit()
        db.refresh(row)
        return row

    def save_as_scenario(
        self,
        db: Session,
        session_id: str,
        *,
        slug: str | None,
        title: str | None,
        user_id: uuid.UUID | None,
    ) -> ScenarioDefinition:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        if row.status == "saved":
            raise ValueError("Сценарий уже сохранён для этой сессии")
        if row.status != "stopped":
            raise ValueError("Остановите сессию перед сохранением")
        code = row.generated_code
        if not code:
            raise ValueError("Нет сгенерированного кода")

        if slug and slug.strip():
            seg = _slugify_segment(slug)
            eff_slug = seg if seg.startswith("recorder-") else f"recorder-{seg}"
        else:
            short = session_id.replace("-", "")[:12]
            eff_slug = f"recorder-{_slugify_segment(short)}"
        eff_slug = eff_slug[:80]

        eff_title = (title or "").strip() or f"Рекордер: {row.target_url[:60]}"

        schema = row.suggested_schema or self._default_parameters_schema()
        desc = (
            f"Записано из рекордера SmartLMS (сессия {session_id}). "
            f"Целевой URL: {row.target_url}"
        )

        existing_def = db.query(ScenarioDefinition).filter_by(slug=eff_slug).first()
        if existing_def:
            existing_def.title = eff_title
            existing_def.description = desc
            existing_def.scenario_type = "browser"
            existing_def.category = "orchestrator"
            existing_def.source = "recorder"
            existing_def.compiled_python = code
            existing_def.parameters_schema = schema
            existing_def.definition_json = {"recording_session_id": session_id, "steps": row.recorded_steps}
            existing_def.updated_at = datetime.now(timezone.utc)
            existing_def.is_active = True
            if user_id:
                existing_def.created_by = existing_def.created_by or user_id
            db.commit()
            db.refresh(existing_def)
            definition = existing_def
        else:
            definition = ScenarioDefinition(
                slug=eff_slug,
                title=eff_title,
                description=desc,
                version="1.0.0",
                scenario_type="browser",
                category="orchestrator",
                source="recorder",
                definition_json={"recording_session_id": session_id, "steps": row.recorded_steps},
                compiled_python=code,
                parameters_schema=schema,
                is_active=True,
                created_by=user_id,
            )
            db.add(definition)
            db.commit()
            db.refresh(definition)

        row.saved_scenario_id = definition.id
        row.saved_scenario_slug = definition.slug
        row.saved_scenario_title = definition.title
        row.status = "saved"
        db.commit()

        register_scenario_in_catalog(
            slug=eff_slug,
            title=eff_title,
            description=desc,
            category="orchestrator",
            scenario_type="browser",
            parameters_schema=schema,
            source="recorder",
        )
        return definition

    def build_builder_draft_payload(self, db: Session, session_id: str) -> dict[str, Any]:
        """Данные для открытия сессии в визуальном конструкторе (код рекордера + заготовка графа)."""
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        if row.status not in ("stopped", "saved", "error"):
            raise ValueError("Остановите сессию перед переносом в конструктор")
        code = (row.generated_code or "").strip()
        if not code:
            raise ValueError("Нет сгенерированного кода — остановите запись и дождитесь генерации")

        short = session_id.replace("-", "")[:12]
        suggested_slug = f"recorder-{_slugify_segment(short)}"[:100]
        title = f"Рекордер: {row.target_url[:80]}"
        schema = row.suggested_schema or self._default_parameters_schema()
        definition_json: dict[str, Any] = {
            "nodes": [
                {
                    "id": "start",
                    "type": "start",
                    "position": {"x": 250, "y": 60},
                    "data": {"label": "Начало"},
                    "deletable": False,
                },
                {
                    "id": "end",
                    "type": "end",
                    "position": {"x": 250, "y": 480},
                    "data": {"label": "Конец"},
                    "deletable": False,
                },
            ],
            "edges": [],
            "variables": [],
            "origin": {"source": "recorder", "session_id": session_id},
        }
        return {
            "session_id": session_id,
            "suggested_slug": suggested_slug,
            "title": title,
            "scenario_type": "browser",
            "definition_json": definition_json,
            "compiled_python": row.generated_code,
            "parameters_schema": schema,
        }

    @staticmethod
    def _default_recording_artifact_v2(row: RecordingSession) -> dict[str, Any]:
        """Структурированный артефакт записи (редактируемый до публикации)."""
        steps_enriched: list[dict[str, Any]] = []
        for i, s in enumerate(row.recorded_steps or []):
            if not isinstance(s, dict):
                continue
            item: dict[str, Any] = {
                "index": i,
                "action_description": (s.get("action_description") or "").strip(),
                "playwright_code": s.get("playwright_code") or "",
                "kind": s.get("kind") or "web_ui",
            }
            if s.get("a11y_snapshot"):
                item["a11y_snapshot"] = s["a11y_snapshot"]
            steps_enriched.append(item)
        return {
            "version": 2,
            "ui_notes": "",
            "candidate_parameters": {},
            "playback_reports": [],
            "steps_enriched": steps_enriched,
        }

    def get_recording_artifact(self, db: Session, session_id: str) -> dict[str, Any] | None:
        row = self.get_by_session_id(db, session_id)
        if not row:
            return None
        if row.recording_artifact:
            return dict(row.recording_artifact)
        return self._default_recording_artifact_v2(row)

    def set_recording_artifact(self, db: Session, session_id: str, payload: dict[str, Any]) -> RecordingSession:
        row = self.get_by_session_id(db, session_id)
        if not row:
            raise ValueError("Сессия не найдена")
        cur = dict(row.recording_artifact or self._default_recording_artifact_v2(row))
        for k in ("ui_notes", "candidate_parameters", "playback_reports", "steps_enriched"):
            if k in payload:
                cur[k] = payload[k]
        cur["version"] = 2
        row.recording_artifact = cur
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def _default_parameters_schema() -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "start_url": {
                    "type": "string",
                    "title": "Стартовый URL",
                    "description": "Если пусто — используется URL из записи.",
                },
            },
        }

    @staticmethod
    def _class_name_from_url(target_url: str) -> str:
        slug_part = re.sub(r"^https?://", "", target_url, flags=re.I)[:24]
        slug_part = "".join(c if c.isalnum() else "_" for c in slug_part).strip("_") or "recorder"
        parts = [p for p in slug_part.split("_") if p]
        base = "".join((p[:1].upper() + p[1:].lower()) if p else "" for p in parts)
        class_name = f"{base}RecorderScenario" if base else "RecorderScenario"
        if not class_name[:1].isalpha():
            class_name = "Recorder" + class_name
        class_name = re.sub(r"[^a-zA-Z0-9_]", "", class_name)
        return class_name or "RecorderScenario"

    def _generate_stub_code(self, row: RecordingSession) -> str:
        target_url = row.target_url.replace("\\", "\\\\").replace('"', '\\"')
        class_name = self._class_name_from_url(row.target_url)
        step_lines: list[str] = []
        for step in row.recorded_steps or []:
            desc = (step.get("action_description") or "").replace("\n", " ").strip()[:160]
            code = (step.get("playwright_code") or "").strip()
            if desc:
                step_lines.append(f"        # {desc}")
            snap = step.get("a11y_snapshot")
            if isinstance(snap, str):
                hint = _a11y_stable_selector_hint(snap)
                if hint:
                    step_lines.append(f"        # stable: {hint}")
            if code:
                for line in code.splitlines():
                    step_lines.append(f"        {line}")
            else:
                step_lines.append("        pass  # пустой шаг")
        if not step_lines:
            body = "\n".join([
                '        # Нет записанных шагов.',
                "        return {\"ok\": True, \"message\": \"no steps\"}",
            ])
        else:
            body = "\n".join(step_lines) + "\n        return {\"ok\": True}"
        return f'''"""
Автогенерация рекордера SmartLMS (BrowserScenario).
"""
from __future__ import annotations

from typing import Any

from app.services.browser_scenario import BrowserScenario


class {class_name}(BrowserScenario):
    """Записанные действия Playwright (заглушка для доработки)."""

    _default_url = "{target_url}"

    async def execute(self, page: Any, celery_task: Any, **kwargs: Any) -> dict[str, Any]:
        start = kwargs.get("start_url") or self._default_url
        await page.goto(start)
{body}
'''


recorder_service = ScenarioRecorderService()
