"""
@file: scenario_io.py
@description: Экспорт / импорт сценариев SmartLMS в формате .smartscenario (ZIP).

Структура архива:
    slug_v1.0.0.smartscenario
    ├── manifest.json       ← метаданные + хеши
    ├── scenario.py         ← Python-код сценария
    ├── schema.json         ← JSON Schema параметров
    ├── ui_meta.json        ← UI-метаданные
    ├── test/
    │   └── fixtures.json   ← тестовые данные (опционально)
    └── docs/
        └── guide.md        ← Markdown-инструкция

@created: 2026-04-08
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import logging
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.schemas.smartscenario_manifest import (
    SmartscenarioManifest,
    SmartscenarioManifestV3,
    UssArtifacts,
    UssCompatibility,
    UssConnectionRequirement,
    UssIdentity,
    UssSecurity,
    format_manifest_validation_errors,
    parse_manifest_dict,
    uss_execution_from_stored_dict,
    uss_manifest_v3_to_public_dict,
    uss_v3_to_db_json_fragments,
)
from app.services.uss_compatibility import check_uss_compatibility

logger = logging.getLogger(__name__)

MAX_IMPORT_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
_MAX_BUNDLE_FILES = 48
_MAX_BUNDLE_BYTES = 4 * 1024 * 1024  # 4 MB суммарно по зависимостям app.scenarios
_CATEGORY_EXPORT = re.compile(r"^[a-z0-9_-]{1,64}$")


def _parse_parameters_schema_json(raw: str) -> tuple[dict[str, Any], list[str]]:
    """
    Разбор schema.json для импорта: валидный JSON и корень-объект (как parameters_schema в БД).
    Пустой файл/строка → {}. При ошибке второй элемент — список сообщений, словарь тогда пустой.
    """
    s = (raw or "").strip()
    if not s:
        return {}, []
    try:
        parsed = json.loads(s)
    except json.JSONDecodeError as exc:
        return {}, [f"schema.json: невалидный JSON ({exc})"]
    if not isinstance(parsed, dict):
        return {}, ["schema.json: ожидается JSON-объект (корень параметров сценария)"]
    return parsed, []


def _backend_root() -> Path:
    """Каталог smartlms/backend (родитель пакета app)."""
    return Path(__file__).resolve().parents[2]


def _module_name_to_scenarios_py(backend_root: Path, module: str) -> Path | None:
    """app.scenarios.* → путь к .py под app/scenarios/, только внутри дерева."""
    if not module.startswith("app.scenarios."):
        return None
    tail = module.removeprefix("app.scenarios.").replace(".", "/")
    if not tail or ".." in tail:
        return None
    scenarios_root = (backend_root / "app" / "scenarios").resolve()
    p = (scenarios_root / tail).with_suffix(".py").resolve()
    try:
        p.relative_to(scenarios_root)
    except ValueError:
        return None
    return p if p.is_file() else None


def _collect_app_scenarios_modules_transitive(entry_source: str) -> list[str]:
    """Имена модулей app.scenarios.* из AST (импорты)."""
    try:
        tree = ast.parse(entry_source)
    except SyntaxError:
        return []

    found: list[str] = []

    def add(name: str) -> None:
        if name.startswith("app.scenarios.") and name not in found:
            found.append(name)

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app.scenarios."):
            add(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("app.scenarios."):
                    add(alias.name)
    return found

# Обратная совместимость: прежнее имя типа манифеста.
ScenarioManifest = SmartscenarioManifest


def manifest_to_public_dict(manifest: SmartscenarioManifest | SmartscenarioManifestV3) -> dict[str, Any]:
    """Сериализация манифеста для JSON API (SemVer, slug, совместимость)."""
    if isinstance(manifest, SmartscenarioManifestV3):
        return uss_manifest_v3_to_public_dict(manifest)
    return manifest.model_dump()


@dataclass
class ImportResult:
    success: bool
    slug: str = ""
    title: str = ""
    scenario_type: str = ""
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    is_dry_run: bool = False
    """Поля manifest.json для UI (предпросмотр / подтверждение импорта)."""
    manifest: dict[str, Any] | None = None


def _generate_agent_md(
    slug: str,
    title: str,
    description: str,
    connections: list[dict[str, Any]],
    version: str,
) -> str:
    """Человекочитаемая карточка (ориентир A2A Agent Card / README)."""
    lines = [
        f"# {title}",
        "",
        f"- **Slug:** `{slug}`",
        f"- **Version:** `{version}`",
        "",
        description.strip() or "_Нет описания._",
        "",
        "## Подключения (требования)",
    ]
    if not connections:
        lines.append("_Не объявлены — см. форму запуска и подключения СДО в SmartLMS._")
    else:
        for c in connections:
            cid = c.get("id", "?")
            ctype = c.get("type", "?")
            req = c.get("required", True)
            desc = (c.get("description") or "").strip()
            lines.append(f"- `{cid}` ({ctype}), обязательно: {req}. {desc}".rstrip())
    lines.extend(["", "## Совместимость", "", "Секреты не хранятся в архиве — только шаблоны и код."])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
class ScenarioExporter:
    """Экспортирует один зарегистрированный сценарий в ZIP-байты."""

    _SEARCH_CATEGORIES = ("orchestrator", "content", "users", "reports", "measures", "infra")

    def _bundle_app_scenarios_dependencies(self, main_py: str) -> dict[str, str]:
        """Транзитивно подключает модули app.scenarios.* (ZIP-пути вида scenario/content/foo.py)."""
        from collections import deque

        backend_root = _backend_root()
        scenarios_root = (backend_root / "app" / "scenarios").resolve()
        out: dict[str, str] = {}
        total_bytes = 0
        q: deque[str] = deque()
        seen: set[str] = set()

        for m in _collect_app_scenarios_modules_transitive(main_py):
            q.append(m)

        while q and len(out) < _MAX_BUNDLE_FILES:
            mod = q.popleft()
            if mod in seen:
                continue
            seen.add(mod)
            path = _module_name_to_scenarios_py(backend_root, mod)
            if path is None:
                continue
            rel_fs = path.relative_to(scenarios_root)
            zip_key = f"scenario/{rel_fs.as_posix()}"
            if zip_key in out:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            blen = len(text.encode("utf-8"))
            if total_bytes + blen > _MAX_BUNDLE_BYTES:
                logger.warning(
                    "bundle_app_scenarios_dependencies: лимит %s байт, обрезано",
                    _MAX_BUNDLE_BYTES,
                )
                break
            total_bytes += blen
            out[zip_key] = text
            for nm in _collect_app_scenarios_modules_transitive(text):
                if nm not in seen:
                    q.append(nm)
        return out

    def _merged_v2_files(self, scenario_py: str, db_def: Any) -> dict[str, str]:
        merged: dict[str, str] = dict(self._bundle_app_scenarios_dependencies(scenario_py))
        if db_def and isinstance(db_def.definition_json, dict):
            old = (db_def.definition_json.get("smartscenario_v2") or {}).get("files")
            if isinstance(old, dict):
                for k, v in old.items():
                    if isinstance(k, str) and isinstance(v, str):
                        merged[k] = v
        return merged

    def export_to_bytes(
        self,
        slug: str,
        db: Session,
        include_tests: bool = True,
        *,
        manifest_format: Literal["1.1", "2.0", "3.0"] = "1.1",
    ) -> tuple[bytes, str]:
        from app.models.scenario_definition import ScenarioDefinition
        from app.scenarios.registry import get_scenario_with_db
        from app.scenarios.scenario_ui import SCENARIO_UI

        meta = get_scenario_with_db(db, slug)
        if meta is None:
            raise ValueError(f"Сценарий «{slug}» не найден в реестре и в БД")

        db_def = db.query(ScenarioDefinition).filter_by(slug=slug, is_active=True).first()
        if manifest_format == "3.0":
            return self._export_v3_bytes(slug, db, meta, db_def, include_tests=include_tests)
        ui_meta: dict[str, Any] = dict(SCENARIO_UI.get(slug, {}))
        if db_def and db_def.ui_meta:
            ui_meta = dict(db_def.ui_meta)

        scenario_py = self._read_scenario_py(slug, db)
        schema_json = json.dumps(meta.get("parameters_schema", {}), ensure_ascii=False, indent=2)
        ver = db_def.version if db_def else "1.0.0"

        definition_json_str = ""
        if db_def and db_def.definition_json:
            definition_json_str = json.dumps(db_def.definition_json, ensure_ascii=False, indent=2)

        stype: Literal["api", "browser"] = (
            "browser" if meta.get("scenario_type") == "browser" else "api"
        )
        cat = (meta.get("category") or "orchestrator").strip().lower()
        if not _CATEGORY_EXPORT.match(cat):
            cat = "orchestrator"
        v2_pack = (
            (db_def.definition_json or {}).get("smartscenario_v2")
            if db_def and isinstance(db_def.definition_json, dict)
            else None
        )
        merged_files = self._merged_v2_files(scenario_py, db_def)
        use_v2_db = manifest_format == "2.0" and isinstance(v2_pack, dict) and v2_pack.get("files")
        use_v2_layout = bool(merged_files) or use_v2_db
        fmt_ver: Literal["1.0", "1.1", "2.0"] = "1.0"
        if use_v2_layout:
            fmt_ver = "2.0"
        elif definition_json_str:
            fmt_ver = "1.1"
        entry_ep = "scenario.py"
        if isinstance(v2_pack, dict) and v2_pack.get("entrypoint"):
            entry_ep = str(v2_pack.get("entrypoint", "scenario.py")).strip().replace("\\", "/")
        manifest = SmartscenarioManifest(
            slug=slug,
            title=meta.get("title", slug),
            description=meta.get("description", ""),
            version=ver,
            scenario_type=stype,  # type: ignore[arg-type]
            category=cat,
            format_version=fmt_ver,
            entrypoint=entry_ep if use_v2_layout else "scenario.py",
            scenario_py_sha256=hashlib.sha256(scenario_py.encode()).hexdigest(),
            schema_json_sha256=hashlib.sha256(schema_json.encode()).hexdigest(),
            definition_json_sha256=(
                hashlib.sha256(definition_json_str.encode()).hexdigest() if definition_json_str else ""
            ),
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "manifest.json",
                json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2),
            )
            if use_v2_layout:
                ep = entry_ep
                zf.writestr(ep, scenario_py)
                if ep != "scenario.py":
                    zf.writestr("scenario.py", scenario_py)
                for rel, content in merged_files.items():
                    r = str(rel).strip().replace("\\", "/")
                    if not r or ".." in r or r in (ep, "scenario.py"):
                        continue
                    zf.writestr(r, content)
            else:
                zf.writestr("scenario.py", scenario_py)
            zf.writestr("schema.json", schema_json)
            zf.writestr("ui_meta.json", json.dumps(ui_meta, ensure_ascii=False, indent=2))
            if definition_json_str:
                zf.writestr("definition.json", definition_json_str)
            guide_text = ui_meta.get("guide", {}).get("summary", f"# {meta.get('title', slug)}")
            zf.writestr("docs/guide.md", guide_text)
            if include_tests:
                zf.writestr(
                    "test/fixtures.json",
                    json.dumps(
                        {"description": f"Тестовые данные для {slug}", "test_cases": []},
                        ensure_ascii=False,
                        indent=2,
                    ),
                )

        filename = f"{slug}_v{str(manifest.version).replace('.', '_')}.smartscenario"
        return buf.getvalue(), filename

    def _export_v3_bytes(
        self,
        slug: str,
        db: Session,
        meta: dict[str, Any],
        db_def: Any,
        *,
        include_tests: bool,
    ) -> tuple[bytes, str]:
        """Экспорт USS v3.0: manifest с identity/execution/connections, AGENT.md, connections.json."""
        from app.scenarios.scenario_ui import SCENARIO_UI

        scenario_py = self._read_scenario_py(slug, db)
        schema_json = json.dumps(meta.get("parameters_schema", {}), ensure_ascii=False, indent=2)
        ui_meta: dict[str, Any] = dict(SCENARIO_UI.get(slug, {}))
        if db_def and isinstance(db_def.ui_meta, dict):
            ui_meta = dict(db_def.ui_meta)
        ver = db_def.version if db_def else "1.0.0"
        st_raw = meta.get("scenario_type") or "api"
        st: Any = st_raw if st_raw in ("api", "browser", "hybrid") else "api"
        cat = (meta.get("category") or "orchestrator").strip().lower()
        if not _CATEGORY_EXPORT.match(cat):
            cat = "orchestrator"

        ex_dict: dict[str, Any] = {}
        if db_def and isinstance(db_def.execution_config, dict):
            ex_dict = dict(db_def.execution_config)
        if not ex_dict:
            ex_dict = {"scenario_type": st, "entrypoint": "scenario.py", "python_packages": []}
        else:
            ex_dict.setdefault("scenario_type", st)
        execution = uss_execution_from_stored_dict(ex_dict)

        connections: list[UssConnectionRequirement] = []
        raw_conn = db_def.connection_requirements if db_def else None
        if isinstance(raw_conn, list):
            for item in raw_conn:
                if isinstance(item, dict):
                    try:
                        connections.append(UssConnectionRequirement.model_validate(item))
                    except Exception:
                        pass

        identity = UssIdentity(
            slug=slug,
            title=str(meta.get("title", slug)),
            description=str(meta.get("description", "")),
            version=ver,
        )
        security = None
        if db_def and isinstance(db_def.security_policy, dict):
            try:
                security = UssSecurity.model_validate(db_def.security_policy)
            except Exception:
                security = None
        compatibility = UssCompatibility(smartlms_min="0.5.0", features_required=[])
        if db_def and isinstance(db_def.compatibility_spec, dict):
            try:
                compatibility = UssCompatibility.model_validate(db_def.compatibility_spec)
            except Exception:
                pass
        artifacts = None
        if db_def and isinstance(db_def.artifacts_spec, dict):
            try:
                artifacts = UssArtifacts.model_validate(db_def.artifacts_spec)
            except Exception:
                artifacts = None

        manifest = SmartscenarioManifestV3(
            identity=identity,
            execution=execution,
            connections=connections,
            security=security,
            compatibility=compatibility,
            artifacts=artifacts,
            category=cat,
            source=(db_def.source if db_def else "manual") or "manual",
            scenario_py_sha256=hashlib.sha256(scenario_py.encode()).hexdigest(),
            schema_json_sha256=hashlib.sha256(schema_json.encode()).hexdigest(),
        )

        v2_pack = None
        if db_def and isinstance(db_def.definition_json, dict):
            v2_pack = db_def.definition_json.get("smartscenario_v2")
        merged_files = self._merged_v2_files(scenario_py, db_def)
        use_v2 = bool(merged_files) or (isinstance(v2_pack, dict) and bool(v2_pack.get("files")))
        ep = str(execution.entrypoint or "scenario.py").strip().replace("\\", "/")

        connections_json = [c.model_dump() for c in connections]
        agent_md = _generate_agent_md(
            slug,
            identity.title,
            identity.description,
            connections_json,
            ver,
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "manifest.json",
                json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, indent=2),
            )
            if use_v2:
                zf.writestr(ep, scenario_py)
                if ep != "scenario.py":
                    zf.writestr("scenario.py", scenario_py)
                for rel, content in merged_files.items():
                    r = str(rel).strip().replace("\\", "/")
                    if not r or ".." in r or r in (ep, "scenario.py"):
                        continue
                    zf.writestr(r, content)
            else:
                zf.writestr("scenario.py", scenario_py)
            zf.writestr("schema.json", schema_json)
            zf.writestr("ui_meta.json", json.dumps(ui_meta, ensure_ascii=False, indent=2))
            zf.writestr("connections.json", json.dumps(connections_json, ensure_ascii=False, indent=2))
            zf.writestr("AGENT.md", agent_md)
            guide_text = ui_meta.get("guide", {}).get("summary", f"# {meta.get('title', slug)}")
            zf.writestr("docs/guide.md", guide_text)
            if db_def and db_def.definition_json:
                zf.writestr(
                    "definition.json",
                    json.dumps(db_def.definition_json, ensure_ascii=False, indent=2),
                )
            if include_tests:
                zf.writestr(
                    "test/fixtures.json",
                    json.dumps(
                        {"description": f"Тестовые данные для {slug}", "test_cases": []},
                        ensure_ascii=False,
                        indent=2,
                    ),
                )

        filename = f"{slug}_v{str(ver).replace('.', '_')}.smartscenario"
        return buf.getvalue(), filename

    def _read_scenario_py(self, slug: str, db: Session) -> str:
        from app.models.scenario_definition import ScenarioDefinition

        db_def = db.query(ScenarioDefinition).filter_by(slug=slug, is_active=True).first()
        if db_def and db_def.compiled_python:
            return db_def.compiled_python

        slug_underscore = slug.replace("-", "_")
        for cat in self._SEARCH_CATEGORIES:
            candidate = Path(f"app/scenarios/{cat}/{slug_underscore}.py")
            if candidate.exists():
                return candidate.read_text(encoding="utf-8")

        return f"# Сценарий: {slug}\n# Исходный код не найден — только registry metadata.\n"


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
class ScenarioImporter:
    """Импортирует .smartscenario ZIP в SmartLMS."""

    def import_from_bytes(
        self,
        zip_bytes: bytes,
        db: Session,
        *,
        overwrite: bool = False,
        dry_run: bool = False,
    ) -> ImportResult:
        if len(zip_bytes) > MAX_IMPORT_SIZE_BYTES:
            return ImportResult(success=False, errors=["Размер файла превышает 10 МБ"])

        warnings: list[str] = []
        try:
            zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        except zipfile.BadZipFile:
            return ImportResult(success=False, errors=["Файл не является ZIP-архивом"])

        with zf:
            if "manifest.json" not in zf.namelist():
                return ImportResult(success=False, errors=["manifest.json отсутствует в архиве"])

            try:
                manifest_data = json.loads(zf.read("manifest.json"))
                manifest = parse_manifest_dict(manifest_data)
            except ValidationError as exc:
                return ImportResult(
                    success=False,
                    errors=[f"manifest.json: {msg}" for msg in format_manifest_validation_errors(exc)],
                )
            except Exception as exc:
                return ImportResult(success=False, errors=[f"Невалидный manifest.json: {exc}"])

            is_v3 = isinstance(manifest, SmartscenarioManifestV3)
            is_v2 = not is_v3 and manifest.format_version == "2.0"
            scenario_py: str
            pkg_files: dict[str, str] = {}
            entry: str
            if is_v3:
                entry = (manifest.execution.entrypoint or "scenario.py").strip().replace("\\", "/")
                names = zf.namelist()
                if entry not in names:
                    return ImportResult(
                        success=False,
                        errors=[f"entrypoint «{entry}» отсутствует в архиве"],
                    )
                for n in names:
                    if not n or n.endswith("/") or n == "manifest.json":
                        continue
                    low = n.lower()
                    if not any(low.endswith(s) for s in (".py", ".json", ".md", ".txt")):
                        return ImportResult(
                            success=False,
                            errors=[f"Недопустимое расширение файла (USS whitelist): {n}"],
                        )
                scenario_py = zf.read(entry).decode("utf-8")
                for n in names:
                    if not n or n.endswith("/") or n == "manifest.json" or n == entry:
                        continue
                    if n.lower().endswith(".py"):
                        pkg_files[n] = zf.read(n).decode("utf-8")
            elif is_v2:
                entry = (manifest.entrypoint or "scenario.py").strip().replace("\\", "/")
                names = zf.namelist()
                if entry not in names:
                    return ImportResult(
                        success=False,
                        errors=[f"entrypoint «{entry}» отсутствует в архиве"],
                    )
                for n in names:
                    if not n or n.endswith("/") or n == "manifest.json":
                        continue
                    low = n.lower()
                    if not any(low.endswith(s) for s in (".py", ".json", ".md", ".txt")):
                        return ImportResult(
                            success=False,
                            errors=[f"Недопустимое расширение файла (v2 whitelist): {n}"],
                        )
                scenario_py = zf.read(entry).decode("utf-8")
                for n in names:
                    if not n or n.endswith("/") or n == "manifest.json" or n == entry:
                        continue
                    if n.lower().endswith(".py"):
                        pkg_files[n] = zf.read(n).decode("utf-8")
            else:
                if "scenario.py" not in zf.namelist():
                    return ImportResult(success=False, errors=["scenario.py отсутствует в архиве"])
                scenario_py = zf.read("scenario.py").decode("utf-8")
                entry = "scenario.py"
                for n in zf.namelist():
                    if not n or n.endswith("/") or n == "manifest.json" or n == "scenario.py":
                        continue
                    low = n.lower()
                    if not any(low.endswith(s) for s in (".py", ".json", ".md", ".txt")):
                        return ImportResult(
                            success=False,
                            errors=[f"Недопустимое расширение файла (legacy whitelist): {n}"],
                        )
                    if low.endswith(".py"):
                        pkg_files[n] = zf.read(n).decode("utf-8")
            schema_raw_bytes: bytes | None = None
            schema_json_str = "{}"
            if "schema.json" in zf.namelist():
                schema_raw_bytes = zf.read("schema.json")
                schema_json_str = schema_raw_bytes.decode("utf-8")

            schema_dict, schema_errors = _parse_parameters_schema_json(schema_json_str)
            if schema_errors:
                return ImportResult(success=False, errors=schema_errors)
            schema_json_str = json.dumps(schema_dict, ensure_ascii=False)

            if schema_raw_bytes is not None and manifest.schema_json_sha256:
                if hashlib.sha256(schema_raw_bytes).hexdigest() != manifest.schema_json_sha256:
                    warnings.append("Хеш schema.json не совпадает с manifest")

            from app.services.scenario_sandbox import security_analyzer

            scan_label = entry if (is_v2 or is_v3) else "scenario.py"
            to_scan: list[tuple[str, str]] = [(scan_label, scenario_py)]
            for rel, src in pkg_files.items():
                to_scan.append((rel, src))
            for label, src in to_scan:
                sec = security_analyzer.analyze(src)
                if not sec.is_safe:
                    return ImportResult(
                        success=False,
                        errors=[f"{label}: {v}" for v in sec.violations[:24]],
                    )

            actual_hash = hashlib.sha256(scenario_py.encode()).hexdigest()
            if manifest.scenario_py_sha256 and actual_hash != manifest.scenario_py_sha256:
                warnings.append("Хеш entrypoint не совпадает с manifest (файл мог быть отредактирован)")

            slug_import = manifest.identity.slug if is_v3 else manifest.slug
            if is_v3 and manifest.compatibility:
                ok, cw = check_uss_compatibility(manifest.compatibility.model_dump())
                warnings.extend(cw)
                if not ok:
                    return ImportResult(success=False, errors=cw)

            from app.scenarios.registry import get_scenario_with_db

            existing = get_scenario_with_db(db, slug_import)
            if existing and not overwrite:
                return ImportResult(
                    success=False,
                    errors=[f"Сценарий «{slug_import}» уже существует. Передайте overwrite=true."],
                )

            ui_meta: dict[str, Any] = {}
            if "ui_meta.json" in zf.namelist():
                try:
                    ui_meta = json.loads(zf.read("ui_meta.json"))
                except Exception:
                    warnings.append("ui_meta.json повреждён — пропущен")

            definition_json: dict[str, Any] | None = None
            if "definition.json" in zf.namelist():
                try:
                    dj_bytes = zf.read("definition.json")
                    parsed = json.loads(dj_bytes.decode("utf-8"))
                    if isinstance(parsed, dict):
                        definition_json = parsed
                        dj_hash = hashlib.sha256(dj_bytes).hexdigest()
                        if manifest.definition_json_sha256 and dj_hash != manifest.definition_json_sha256:
                            warnings.append("Хеш definition.json не совпадает с manifest")
                    else:
                        warnings.append("definition.json не является JSON-объектом — пропущен")
                except Exception as exc:
                    warnings.append(f"definition.json пропущен: {exc}")

            if is_v3 and pkg_files:
                dj = dict(definition_json or {})
                dj["smartscenario_v2"] = {
                    "entrypoint": entry,
                    "files": pkg_files,
                    "format_version": "2.0",
                }
                definition_json = dj
            elif is_v2:
                entry_v2 = (manifest.entrypoint or "scenario.py").strip().replace("\\", "/")
                dj = dict(definition_json or {})
                dj["smartscenario_v2"] = {
                    "entrypoint": entry_v2,
                    "files": pkg_files,
                    "format_version": "2.0",
                }
                definition_json = dj

            conn_extra: list[UssConnectionRequirement] = []
            if is_v3 and "connections.json" in zf.namelist():
                try:
                    raw_c = json.loads(zf.read("connections.json").decode("utf-8"))
                    if isinstance(raw_c, list):
                        for item in raw_c:
                            if isinstance(item, dict):
                                conn_extra.append(UssConnectionRequirement.model_validate(item))
                except Exception as exc:
                    warnings.append(f"connections.json: {exc}")

            manifest_for_install: SmartscenarioManifest | SmartscenarioManifestV3 = manifest
            if is_v3 and conn_extra:
                m3 = manifest
                assert isinstance(m3, SmartscenarioManifestV3)
                manifest_for_install = m3.model_copy(
                    update={"connections": list(m3.connections) + conn_extra}
                )

            uss_fragments: dict[str, Any] | None = (
                uss_v3_to_db_json_fragments(manifest_for_install) if is_v3 else None
            )

            preview = manifest_to_public_dict(manifest_for_install)

            out_slug = manifest_for_install.identity.slug if is_v3 else manifest_for_install.slug
            out_title = manifest_for_install.identity.title if is_v3 else manifest_for_install.title
            out_st = (
                manifest_for_install.execution.scenario_type
                if is_v3
                else manifest_for_install.scenario_type
            )

            if dry_run:
                return ImportResult(
                    success=True,
                    slug=out_slug,
                    title=out_title,
                    scenario_type=out_st,
                    warnings=warnings,
                    is_dry_run=True,
                    manifest=preview,
                )

            self._install_scenario(
                manifest_for_install,
                scenario_py,
                schema_json_str,
                ui_meta,
                db,
                definition_json=definition_json,
                uss_fragments=uss_fragments,
            )

        return ImportResult(
            success=True,
            slug=out_slug,
            title=out_title,
            scenario_type=out_st,
            warnings=warnings,
            manifest=preview,
        )

    def _install_scenario(
        self,
        manifest: SmartscenarioManifest | SmartscenarioManifestV3,
        scenario_py: str,
        schema_json_str: str,
        ui_meta: dict[str, Any],
        db: Session,
        definition_json: dict[str, Any] | None = None,
        *,
        uss_fragments: dict[str, Any] | None = None,
    ) -> None:
        from app.models.scenario_definition import ScenarioDefinition

        schema = json.loads(schema_json_str) if schema_json_str else {}
        is_v3 = isinstance(manifest, SmartscenarioManifestV3)
        if is_v3:
            slug = manifest.identity.slug
            title = manifest.identity.title
            description = manifest.identity.description
            version = manifest.identity.version
            scenario_type = manifest.execution.scenario_type
            category = manifest.category
            source = manifest.source
        else:
            slug = manifest.slug
            title = manifest.title
            description = manifest.description
            version = manifest.version
            scenario_type = manifest.scenario_type
            category = manifest.category
            source = manifest.source

        uss_exec = uss_fragments.get("execution_config") if uss_fragments else None
        uss_conn = uss_fragments.get("connection_requirements") if uss_fragments else None
        uss_sec = uss_fragments.get("security_policy") if uss_fragments else None
        uss_comp = uss_fragments.get("compatibility_spec") if uss_fragments else None
        uss_art = uss_fragments.get("artifacts_spec") if uss_fragments else None

        existing = db.query(ScenarioDefinition).filter_by(slug=slug).first()
        if existing:
            existing.title = title
            existing.version = version
            existing.scenario_type = scenario_type
            existing.compiled_python = scenario_py
            existing.parameters_schema = schema
            existing.ui_meta = ui_meta
            existing.source = source
            existing.description = description
            existing.category = category
            existing.updated_at = datetime.now(timezone.utc)
            if definition_json is not None:
                existing.definition_json = definition_json
            if uss_fragments is not None:
                existing.execution_config = uss_exec
                existing.connection_requirements = uss_conn
                existing.security_policy = uss_sec
                existing.compatibility_spec = uss_comp
                existing.artifacts_spec = uss_art
            else:
                existing.execution_config = None
                existing.connection_requirements = None
                existing.security_policy = None
                existing.compatibility_spec = None
                existing.artifacts_spec = None
        else:
            definition = ScenarioDefinition(
                slug=slug,
                title=title,
                description=description,
                version=version,
                scenario_type=scenario_type,
                category=category,
                source=source,
                definition_json=definition_json,
                compiled_python=scenario_py,
                parameters_schema=schema,
                ui_meta=ui_meta,
                is_active=True,
                execution_config=uss_exec,
                connection_requirements=uss_conn,
                security_policy=uss_sec,
                compatibility_spec=uss_comp,
                artifacts_spec=uss_art,
            )
            db.add(definition)

        db.commit()
        self._register_dynamic(
            slug=slug,
            title=title,
            description=description,
            category=category,
            scenario_type=scenario_type,
            schema=schema,
            source=source,
        )

    @staticmethod
    def _register_dynamic(
        *,
        slug: str,
        title: str,
        description: str,
        category: str,
        scenario_type: str,
        schema: dict[str, Any],
        source: str,
    ) -> None:
        from app.scenarios import registry as reg

        for s in reg.SCENARIOS:
            if s["slug"] == slug:
                s["title"] = title
                s["description"] = description
                return

        reg.SCENARIOS.append({
            "slug": slug,
            "title": title,
            "description": description,
            "category": category,
            "scenario_type": scenario_type,
            "parameters_schema": schema,
            "source": source,
        })


def register_scenario_in_catalog(
    *,
    slug: str,
    title: str,
    description: str,
    category: str,
    scenario_type: str,
    parameters_schema: dict[str, Any],
    source: str = "manual",
) -> None:
    """Добавляет или обновляет сценарий в in-memory SCENARIOS (импорт, рекордер, конструктор)."""
    from app.scenarios import registry as reg

    for s in reg.SCENARIOS:
        if s["slug"] == slug:
            s["title"] = title
            s["description"] = description
            s["category"] = category
            s["scenario_type"] = scenario_type
            s["parameters_schema"] = parameters_schema
            s["source"] = source
            return
    reg.SCENARIOS.append({
        "slug": slug,
        "title": title,
        "description": description,
        "category": category,
        "scenario_type": scenario_type,
        "parameters_schema": parameters_schema,
        "source": source,
    })
