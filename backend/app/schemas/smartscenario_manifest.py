"""
@file: smartscenario_manifest.py
@description: Строгая схема manifest.json для архива .smartscenario (импорт/экспорт).
@dependencies: pydantic
@created: 2026-04-10
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

_SHA256_EMPTY_OR_HEX = re.compile(r"^$|^[a-f0-9]{64}$")
_SLUG = re.compile(r"^[a-z0-9]([a-z0-9_-]{0,126}[a-z0-9])?$")
_CATEGORY = re.compile(r"^[a-z0-9_-]{1,64}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SmartscenarioManifest(BaseModel):
    """Контракт manifest.json для .smartscenario (1.0 / 1.1 / 2.0)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    format_version: Literal["1.0", "1.1", "2.0"] = "1.0"
    slug: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Идентификатор сценария (kebab-case / латиница, цифры, - _).",
    )
    title: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=8000)
    version: str = Field(
        default="1.0.0",
        max_length=64,
        pattern=r"^[0-9A-Za-z._+\-]+$",
    )
    scenario_type: Literal["api", "browser"] = "api"
    category: str = Field(default="orchestrator", max_length=64)
    source: str = Field(default="manual", max_length=32, pattern=r"^[A-Za-z0-9_-]{1,32}$")
    created_at: str = Field(default_factory=_utc_now_iso, max_length=80)
    compatibility: str = Field(default="smartlms>=0.4.0", max_length=128)
    author: str = Field(default="", max_length=256)
    python_packages: list[str] = Field(default_factory=list)
    scenario_py_sha256: str = ""
    schema_json_sha256: str = ""
    definition_json_sha256: str = ""
    # --- v2.0 (мультифайловый пакет из Cursor) ---
    entrypoint: str = Field(
        default="scenario.py",
        max_length=512,
        description="Относительный путь к главному .py внутри ZIP (v2: scenario/main.py).",
    )
    package_layout: dict[str, Any] = Field(default_factory=dict)
    extra_files: list[str] = Field(default_factory=list)
    checksums: dict[str, str] = Field(default_factory=dict)

    @field_validator("entrypoint")
    @classmethod
    def _entrypoint_safe(cls, v: str) -> str:
        s = (v or "scenario.py").strip().replace("\\", "/")
        if ".." in s or s.startswith("/"):
            raise ValueError("entrypoint: недопустимый относительный путь")
        return s

    @field_validator("slug")
    @classmethod
    def _slug_shape(cls, v: str) -> str:
        s = (v or "").strip()
        if not _SLUG.match(s):
            raise ValueError("slug: допустимы латинские буквы, цифры, - и _ (1–128 символов)")
        return s

    @field_validator("category")
    @classmethod
    def _category_shape(cls, v: str) -> str:
        s = (v or "orchestrator").strip()
        if not _CATEGORY.match(s):
            raise ValueError("category: допустимы строчные буквы, цифры, - и _")
        return s

    @field_validator("python_packages", mode="after")
    @classmethod
    def _packages(cls, v: list[Any]) -> list[str]:
        out: list[str] = []
        for item in v[:50]:
            if isinstance(item, str) and (t := item.strip()) and len(t) <= 128:
                out.append(t)
        return out

    @field_validator(
        "scenario_py_sha256",
        "schema_json_sha256",
        "definition_json_sha256",
        mode="after",
    )
    @classmethod
    def _sha256_optional(cls, v: Any) -> str:
        if v is None:
            return ""
        s = str(v).strip().lower()
        if not s:
            return ""
        if not _SHA256_EMPTY_OR_HEX.match(s):
            raise ValueError("ожидается SHA-256 (64 шестнадцатеричных символа) или пустая строка")
        return s

    @field_validator("created_at", mode="before")
    @classmethod
    def _created_at_empty_json(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return _utc_now_iso()
        return v


def format_manifest_validation_errors(exc: ValidationError) -> list[str]:
    """Человекочитаемые строки из pydantic.ValidationError."""
    out: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", ()))
        msg = str(err.get("msg", ""))
        if loc:
            out.append(f"{loc}: {msg}")
        else:
            out.append(msg)
    return out[:24]


# ---------------------------------------------------------------------------
# USS v3.0 — вложенная структура (identity / execution / connections / …)
# ---------------------------------------------------------------------------


class UssIdentity(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    slug: str = Field(..., min_length=1, max_length=128)
    title: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=8000)
    version: str = Field(
        default="1.0.0",
        max_length=64,
        pattern=r"^[0-9A-Za-z._+\-]+$",
    )
    author: str = Field(default="", max_length=256)
    license: str = Field(default="", max_length=64)
    tags: list[str] = Field(default_factory=list)
    documentation_url: str = Field(default="", max_length=2000)

    @field_validator("slug")
    @classmethod
    def _slug_shape(cls, v: str) -> str:
        s = (v or "").strip()
        if not _SLUG.match(s):
            raise ValueError("identity.slug: допустимы латинские буквы, цифры, - и _")
        return s


class UssRetryConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_attempts: int = Field(default=0, ge=0, le=100)
    delay_seconds: int = Field(default=10, ge=0, le=3600)
    retryable_errors: list[str] = Field(default_factory=list)


class UssConcurrencyConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_parallel: int = Field(default=1, ge=1, le=64)
    queue: str = Field(default="", max_length=64)


class UssExecution(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    scenario_type: Literal["api", "browser", "hybrid"] = "api"
    entrypoint: str = Field(
        default="scenario.py",
        max_length=512,
        description="Относительный путь к главному .py внутри ZIP.",
    )
    runtime: str = Field(default="", max_length=128)
    python_packages: list[str] = Field(default_factory=list)
    timeout_seconds: int | None = Field(default=None, ge=1, le=86400 * 7)
    retry: UssRetryConfig | None = None
    concurrency: UssConcurrencyConfig | None = None
    execution_modes: list[str] = Field(default_factory=list)

    @field_validator("entrypoint")
    @classmethod
    def _entrypoint_safe(cls, v: str) -> str:
        s = (v or "scenario.py").strip().replace("\\", "/")
        if ".." in s or s.startswith("/"):
            raise ValueError("execution.entrypoint: недопустимый относительный путь")
        return s

    @field_validator("python_packages", mode="after")
    @classmethod
    def _packages(cls, v: list[Any]) -> list[str]:
        out: list[str] = []
        for item in v[:50]:
            if isinstance(item, str) and (t := item.strip()) and len(t) <= 128:
                out.append(t)
        return out


class UssConnectionRequirement(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
    type: Literal["sdo_connection", "espp_connection", "sco_aihit_connection", "api_key", "custom"]
    required: bool = True
    description: str = Field(default="", max_length=2000)
    capabilities_needed: list[str] = Field(default_factory=list)
    env_var: str = Field(default="", max_length=128)


class UssSecurity(BaseModel):
    model_config = ConfigDict(extra="ignore")

    required_role: str = Field(default="admin", max_length=32)
    sensitive_fields: list[str] = Field(default_factory=list)
    audit_level: str = Field(default="full", max_length=32)
    sandbox: bool = True


class UssCompatibility(BaseModel):
    model_config = ConfigDict(extra="ignore")

    smartlms_min: str = Field(default="0.5.0", max_length=32)
    features_required: list[str] = Field(default_factory=list)


class UssArtifactOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str = Field(..., min_length=1, max_length=64)
    format: str = Field(default="application/octet-stream", max_length=128)
    on_error: bool = False


class UssArtifacts(BaseModel):
    model_config = ConfigDict(extra="ignore")

    outputs: list[UssArtifactOutput] = Field(default_factory=list)


class SmartscenarioManifestV3(BaseModel):
    """Контракт manifest.json для .smartscenario USS v3.0."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    format_version: Literal["3.0"] = "3.0"
    identity: UssIdentity
    execution: UssExecution
    connections: list[UssConnectionRequirement] = Field(default_factory=list)
    security: UssSecurity | None = None
    compatibility: UssCompatibility | None = None
    artifacts: UssArtifacts | None = None
    category: str = Field(default="orchestrator", max_length=64)
    source: str = Field(default="manual", max_length=32, pattern=r"^[A-Za-z0-9_-]{1,32}$")
    created_at: str = Field(default_factory=_utc_now_iso, max_length=80)
    scenario_py_sha256: str = ""
    schema_json_sha256: str = ""
    definition_json_sha256: str = ""
    checksums: dict[str, str] = Field(default_factory=dict)

    @field_validator("category")
    @classmethod
    def _category_shape(cls, v: str) -> str:
        s = (v or "orchestrator").strip()
        if not _CATEGORY.match(s):
            raise ValueError("category: допустимы строчные буквы, цифры, - и _")
        return s

    @field_validator(
        "scenario_py_sha256",
        "schema_json_sha256",
        "definition_json_sha256",
        mode="after",
    )
    @classmethod
    def _sha256_optional(cls, v: Any) -> str:
        if v is None:
            return ""
        s = str(v).strip().lower()
        if not s:
            return ""
        if not _SHA256_EMPTY_OR_HEX.match(s):
            raise ValueError("ожидается SHA-256 (64 hex) или пустая строка")
        return s

    @field_validator("created_at", mode="before")
    @classmethod
    def _created_at_empty_json(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return _utc_now_iso()
        return v


def parse_manifest_dict(data: dict[str, Any]) -> Union[SmartscenarioManifest, SmartscenarioManifestV3]:
    """Маршрутизация по format_version: 3.0 → USS, иначе legacy 1.x/2.x."""
    raw = data.get("format_version")
    if raw is None and "identity" in data and "execution" in data:
        data = {**data, "format_version": "3.0"}
        raw = "3.0"
    fv = str(raw or "").strip()
    if fv == "3.0":
        return SmartscenarioManifestV3.model_validate(data)
    return SmartscenarioManifest.model_validate(data)


def uss_manifest_v3_to_public_dict(m: SmartscenarioManifestV3) -> dict[str, Any]:
    """Сериализация для API предпросмотра импорта."""
    return m.model_dump(mode="json")


def uss_execution_from_stored_dict(d: dict[str, Any]) -> UssExecution:
    """Восстановление UssExecution из JSON БД (execution_config)."""
    return UssExecution.model_validate(d)


def uss_v3_to_db_json_fragments(m: SmartscenarioManifestV3) -> dict[str, Any]:
    """Фрагменты для колонок ScenarioDefinition (execution_config, …)."""
    ex = m.execution
    execution_config: dict[str, Any] = {
        "scenario_type": ex.scenario_type,
        "entrypoint": ex.entrypoint,
        "runtime": ex.runtime,
        "python_packages": ex.python_packages,
        "timeout_seconds": ex.timeout_seconds,
        "execution_modes": ex.execution_modes,
    }
    if ex.retry is not None:
        execution_config["retry"] = ex.retry.model_dump()
    if ex.concurrency is not None:
        execution_config["concurrency"] = ex.concurrency.model_dump()
    return {
        "slug": m.identity.slug,
        "title": m.identity.title,
        "description": m.identity.description,
        "version": m.identity.version,
        "scenario_type": ex.scenario_type,
        "category": m.category,
        "source": m.source,
        "execution_config": execution_config,
        "connection_requirements": [c.model_dump() for c in m.connections],
        "security_policy": m.security.model_dump() if m.security else None,
        "compatibility_spec": m.compatibility.model_dump() if m.compatibility else None,
        "artifacts_spec": m.artifacts.model_dump() if m.artifacts else None,
    }
