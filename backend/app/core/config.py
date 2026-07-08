"""
@file: config.py
@description: Настройки приложения из переменных окружения.
@dependencies: pydantic-settings
@created: 2026-03-23
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic_settings.sources.base import PydanticBaseSettingsSource
from pydantic_settings.sources.providers.dotenv import DotEnvSettingsSource
from pydantic_settings.sources.providers.env import EnvSettingsSource

_DEFAULT_JWT_PLACEHOLDER = "change-me-in-production-min-32-chars!!"

# uvicorn запускают из smartlms/backend — cwd ≠ корень репо; .env лежит в smartlms/.env (см. README).
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_SMARTLMS_DIR = _BACKEND_DIR.parent
_ENV_FILES = tuple(
    str(p)
    for p in (_SMARTLMS_DIR / ".env", _BACKEND_DIR / ".env")
    if p.is_file()
)

# Поля, которые задаются только в админке (app_settings в БД), не из .env / переменных окружения.
_UI_ONLY_FIELDS: frozenset[str] = frozenset(
    {
        "ai_llm_provider",
        "ollama_base_url",
        "ollama_model",
        "ollama_timeout_seconds",
        "openai_compatible_base_url",
        "openai_compatible_api_key",
        "openai_compatible_model",
        "deepseek_base_url",
        "deepseek_api_key",
        "deepseek_model",
        "groq_base_url",
        "groq_api_key",
        "groq_model",
        "mistral_base_url",
        "mistral_api_key",
        "mistral_model",
        "ai_assistants_enabled",
    }
)


class _EnvSkipUiFields(EnvSettingsSource):
    def get_field_value(self, field, field_name: str):  # noqa: ANN001
        if field_name in _UI_ONLY_FIELDS:
            return None, field_name, False
        return super().get_field_value(field, field_name)


class _DotenvSkipUiFields(DotEnvSettingsSource):
    def get_field_value(self, field, field_name: str):  # noqa: ANN001
        if field_name in _UI_ONLY_FIELDS:
            return None, field_name, False
        return super().get_field_value(field, field_name)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES if _ENV_FILES else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SmartLMS"
    debug: bool = False

    database_url: str = "postgresql+psycopg://smartlms:smartlms@localhost:5432/smartlms"

    jwt_secret: str = _DEFAULT_JWT_PLACEHOLDER
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    # Fernet key: base64 urlsafe 32-byte key; generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
    sdo_encryption_key: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Однократное создание администратора при старте (пустые = отключено)
    bootstrap_admin_login: str = ""
    bootstrap_admin_password: str = ""

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"
    # Локальная разработка без Redis: задачи Celery синхронно в процессе API.
    celery_task_always_eager: bool = False
    celery_beat_enabled: bool = True
    sdo_health_beat_interval_minutes: int = Field(default=15, ge=1, le=59)

    # Политика песочницы динамических сценариев (JSON). Пусто = app/services/sandbox_policy.default.json
    sandbox_policy_path: str = ""

    # Каталог загрузок (относительно cwd или абсолютный путь)
    upload_dir: str = "data/uploads"
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1024, le=200 * 1024 * 1024)
    # Starlette/FastAPI по умолчанию режут multipart на 1000 файлов — мало для webkitdirectory (SCORM).
    multipart_max_files: int = Field(default=10_000, ge=100, le=500_000)
    multipart_max_fields: int = Field(default=10_000, ge=100, le=500_000)

    # RAG (ChromaDB): optional-deps [rag]; без RAG_ENABLED API отвечает 403
    rag_enabled: bool = False
    chroma_persist_dir: str = "data/chroma"
    # Пусто = встроенные эмбеддинги Chroma (ONNX). Иначе — SentenceTransformers (extra [rag-embed]).
    rag_chroma_embedding_model: str = ""
    rag_pdf_max_pages: int = Field(default=200, ge=1, le=500)
    # Если pypdf не извлёк текст (сканы): OCR через pdf2image + Tesseract (extra [rag-ocr], poppler в ОС)
    rag_pdf_ocr_fallback: bool = False
    rag_pdf_ocr_dpi: int = Field(default=150, ge=72, le=300)
    rag_pdf_ocr_lang: str = "rus+eng"

    # TLS: путь к CA-бандлу корпоративного УЦ; пусто = использовать системные корневые.
    # Актуально для серверов без доменной политики (intranет-сертификаты).
    sdo_ca_bundle: str = ""

    # Авто-очистка журнала scenario_runs (0 = выключено)
    scenario_runs_retention_days: int = Field(default=0, ge=0)
    scenario_runs_max_records: int = Field(default=0, ge=0)

    # Авто-очистка загруженных файлов stored_files (0 = выключено)
    stored_files_retention_days: int = Field(default=0, ge=0)

    # Максимальное время выполнения Celery-задачи (секунды); 15 дней = 1 296 000
    celery_task_time_limit: int = Field(default=1_296_000, ge=60)

    # Оркестратор browser-сценариев (v0.4+)
    # headless — фоновый режим (по умолчанию в Celery/prod)
    # headed  — с GUI (отладка); требует Xvfb в Docker
    # auto    — headless, если SMARTLMS_HEADED_MODE != "true"
    browser_execution_mode: Literal["headless", "headed", "auto"] = "auto"
    max_concurrent_browsers: int = Field(default=3, ge=1, le=20)
    browser_session_timeout_min: int = Field(default=60, ge=5, le=1440)
    orchestrator_retry_attempts: int = Field(default=2, ge=0, le=10)
    orchestrator_retry_delay_sec: int = Field(default=30, ge=5, le=3600)
    # SLO: время от создания ScenarioRun (queued) до старта воркера; только trigger=orchestrator.
    orchestrator_queue_sla_seconds: int = Field(default=600, ge=30, le=86400)
    # Redis + Celery 5.3+: порядок задач по priority из apply_async (оркестратор 1–10).
    celery_redis_priority_queue: bool = True
    # Sequential batch: Celery chain вместо блокировки HTTP (только run_scenario_task; upload-courses-browser — fallback).
    orchestrator_sequential_batch_async: bool = True
    # Parallel batch ≥2 элементов: Celery group вместо N отдельных enqueue в потоках.
    orchestrator_parallel_batch_group: bool = True
    # parallel_then: group(header) + chord callback → финальный run_scenario_task с orchestrator_chord_header_results.
    orchestrator_parallel_batch_chord: bool = False

    # LLM для AI-помощников (#2–#7): значения по умолчанию в коде; рабочие — в БД (app_settings), не из .env.
    ai_llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3"
    ollama_timeout_seconds: int = Field(default=120, ge=30, le=900)
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""
    openai_compatible_model: str = "gpt-4o-mini"
    # Облачные Chat Completions (отдельные ключи; базовый URL как у OpenAI-совместимого клиента)
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    mistral_base_url: str = "https://api.mistral.ai/v1"
    mistral_api_key: str = ""
    mistral_model: str = "mistral-small-latest"

    # POST /api/assistant/* — 503 если выключено в БД (ai_assistants_enabled)
    ai_assistants_enabled: bool = False

    # При старте API: импорт листа «Исполнители» из Excel (логин/пароль в БД открытым текстом).
    # Пустой путь: если файл есть — <корень репо>/Doc/Сервер — копия/static/ТНК+Исполнители.xlsx
    executors_auto_import_enabled: bool = True
    executors_auto_import_xlsx: str = ""

    # Модуль «Дашборд СЦО»: данные и сервер отчётов АИХ ИТ (NTLM, SSRS)
    sco_data_dir: str = "data/sco/In"
    sco_csv_cache_dir: str = "data/sco/csv_cache"
    sco_quality_cache_dir: str = "data/sco/quality_cache"
    sco_aihit_base_url: str = "http://awhit.gvc.oao.rzd"
    sco_aihit_user: str = ""
    sco_aihit_password: str = ""
    sco_aihit_verify_tls: bool = True
    sco_sync_schedule_hour: int = Field(default=8, ge=0, le=23)
    sco_sync_overnight_enabled: bool = False
    sco_sync_delay_days: int = Field(default=1, ge=0, le=30)
    sco_sync_auto_24h_interval_minutes: int = Field(default=30, ge=1, le=1440)
    # Celery Beat: инкрементальная синхронизация в sco_sync_schedule_hour (UTC), ночной цикл — опционально
    sco_celery_beat_enabled: bool = False
    sco_celery_overnight_hour_utc: int = Field(default=19, ge=0, le=23)
    # Синтетические демо-данные (POST /api/sco/seed-demo). По умолчанию выключено — только CSV/синхронизация/импорт.
    sco_demo_seed_enabled: bool = False
    # Фоллбэк LLM для модуля СЦО, если в БД нет активного sco_llm_providers
    sco_llm_api_base: str = ""
    sco_llm_api_key: str = ""
    sco_llm_model: str = "deepseek-chat"

    @model_validator(mode="after")
    def _resolve_sqlite_path_relative_to_backend(self) -> Settings:
        """Относительный путь в SQLite URL резолвим от каталога smartlms/backend, не от cwd процесса."""
        url = self.database_url.strip()
        if not url.startswith("sqlite"):
            return self
        if ":memory:" in url:
            return self
        q_mark = url.find("?")
        base = url[:q_mark] if q_mark >= 0 else url
        query = url[q_mark:] if q_mark >= 0 else ""

        prefix: str | None = None
        path_part: str | None = None
        if base.startswith("sqlite+pysqlite:///"):
            prefix = "sqlite+pysqlite:///"
            path_part = base[len(prefix) :]
        elif base.startswith("sqlite:///"):
            prefix = "sqlite:///"
            path_part = base[len(prefix) :]
        else:
            return self

        p = Path(path_part)
        if p.is_absolute():
            return self
        resolved = (_BACKEND_DIR / p).resolve()
        object.__setattr__(self, "database_url", f"{prefix}{resolved.as_posix()}{query}")
        return self

    @model_validator(mode="after")
    def _validate_jwt_in_non_debug(self) -> Settings:
        if self.debug:
            return self
        if len(self.jwt_secret) < 32:
            msg = "JWT_SECRET: минимум 32 символа при DEBUG=false"
            raise ValueError(msg)
        if self.jwt_secret == _DEFAULT_JWT_PLACEHOLDER:
            msg = "JWT_SECRET: смените значение по умолчанию при DEBUG=false (или задайте DEBUG=true для разработки)"
            raise ValueError(msg)
        return self

    def resolve_executors_import_xlsx_path(self) -> Path | None:
        """Путь к XLSX для автоимпорта исполнителей; None — файла нет."""
        raw = self.executors_auto_import_xlsx.strip()
        if raw:
            p = Path(raw)
            if not p.is_absolute():
                p = (_SMARTLMS_DIR / p).resolve()
            return p if p.is_file() else None
        default = (
            _SMARTLMS_DIR.parent
            / "Doc"
            / "Сервер — копия"
            / "static"
            / "ТНК+Исполнители.xlsx"
        )
        return default if default.is_file() else None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: EnvSettingsSource,
        dotenv_settings: DotEnvSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Не подставлять LLM- и AI-помощники-поля из env/dotenv — только дефолты класса и БД."""
        es = _EnvSkipUiFields(
            settings_cls,
            case_sensitive=env_settings.case_sensitive,
            env_prefix=env_settings.env_prefix,
            env_prefix_target=getattr(env_settings, "env_prefix_target", None),
            env_nested_delimiter=env_settings.env_nested_delimiter,
            env_nested_max_split=getattr(env_settings, "env_nested_max_split", None),
            env_ignore_empty=env_settings.env_ignore_empty,
            env_parse_none_str=getattr(env_settings, "env_parse_none_str", None),
            env_parse_enums=getattr(env_settings, "env_parse_enums", None),
        )
        ds = _DotenvSkipUiFields(
            settings_cls,
            env_file=getattr(dotenv_settings, "env_file", None),
            env_file_encoding=getattr(dotenv_settings, "env_file_encoding", None),
            case_sensitive=dotenv_settings.case_sensitive,
            env_prefix=dotenv_settings.env_prefix,
            env_prefix_target=getattr(dotenv_settings, "env_prefix_target", None),
            env_nested_delimiter=dotenv_settings.env_nested_delimiter,
            env_nested_max_split=getattr(dotenv_settings, "env_nested_max_split", None),
            env_ignore_empty=dotenv_settings.env_ignore_empty,
            env_parse_none_str=getattr(dotenv_settings, "env_parse_none_str", None),
            env_parse_enums=getattr(dotenv_settings, "env_parse_enums", None),
        )
        return init_settings, es, ds, file_secret_settings


@lru_cache
def get_settings() -> Settings:
    return Settings()
