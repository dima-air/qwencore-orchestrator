"""
@file: app_settings_registry.py
@description: Канонические глобальные ключи app_settings (без sco_*), дефолты из Settings.
@dependencies: app.core.config.Settings
@created: 2026-03-26
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class GlobalAppSettingDef:
    key: str
    value_type: str
    label: str
    group_name: str
    description: str
    default_str: Callable[[Settings], str]


def _default_app_subtitle(_s: Settings) -> str:
    return "Оркестратор СДО"


GLOBAL_APP_SETTINGS: tuple[GlobalAppSettingDef, ...] = (
    GlobalAppSettingDef(
        key="app_name",
        value_type="str",
        label="Название системы",
        group_name="Брендинг",
        description="Отображается в шапке, входе и заголовке вкладки браузера.",
        default_str=lambda s: s.app_name,
    ),
    GlobalAppSettingDef(
        key="app_subtitle",
        value_type="str",
        label="Подзаголовок (слоган)",
        group_name="Брендинг",
        description="Строка под названием в логотипе портала.",
        default_str=_default_app_subtitle,
    ),
    GlobalAppSettingDef(
        key="sdo_ca_bundle",
        value_type="str",
        label="Путь к CA-бандлу для TLS СДО",
        group_name="TLS / СДО",
        description="Пусто — системные корневые сертификаты. Для корпоративного УЦ укажите файл .pem.",
        default_str=lambda s: s.sdo_ca_bundle,
    ),
    # ── Сеть и загрузки (значения как в smartlms/.env; при отсутствии строки в БД — из окружения) ──
    GlobalAppSettingDef(
        key="cors_origins",
        value_type="str",
        label="CORS — разрешённые origin",
        group_name="Сеть и загрузки",
        description="Через запятую, например http://localhost:5173,http://127.0.0.1:5173. После сохранения перезапустите API, чтобы применить к middleware.",
        default_str=lambda s: s.cors_origins,
    ),
    GlobalAppSettingDef(
        key="upload_dir",
        value_type="str",
        label="Каталог загрузок файлов",
        group_name="Сеть и загрузки",
        description="Относительно каталога backend или абсолютный путь. Хранилище вложений и наборов SCORM.",
        default_str=lambda s: s.upload_dir,
    ),
    GlobalAppSettingDef(
        key="max_upload_bytes",
        value_type="int",
        label="Макс. размер одного файла (байт)",
        group_name="Сеть и загрузки",
        description="Верхняя граница размера одного POST /api/files (по умолчанию как MAX_UPLOAD_BYTES в .env).",
        default_str=lambda s: str(s.max_upload_bytes),
    ),
    GlobalAppSettingDef(
        key="multipart_max_files",
        value_type="int",
        label="Multipart — макс. число файлов в запросе",
        group_name="Сеть и загрузки",
        description="Лимит для загрузки папки (webkitdirectory). Совпадает с MULTIPART_MAX_FILES.",
        default_str=lambda s: str(s.multipart_max_files),
    ),
    GlobalAppSettingDef(
        key="multipart_max_fields",
        value_type="int",
        label="Multipart — макс. число полей формы",
        group_name="Сеть и загрузки",
        description="Редко нужно менять. Совпадает с MULTIPART_MAX_FIELDS.",
        default_str=lambda s: str(s.multipart_max_fields),
    ),
    GlobalAppSettingDef(
        key="ai_assistants_enabled",
        value_type="bool",
        label="AI-помощники включены",
        group_name="AI / LLM",
        description="Доступ к POST /api/assistant/* (текстовые помощники #2–#7). Задаётся только здесь (не через переменные окружения).",
        default_str=lambda _s: "false",
    ),
    GlobalAppSettingDef(
        key="ai_llm_provider",
        value_type="str",
        label="Провайдер LLM",
        group_name="AI / LLM",
        description="ollama — локальный Ollama; openai_compatible — произвольный Chat Completions API; deepseek / groq / mistral — готовые облачные эндпоинты (свои ключи и модель в настройках ниже).",
        default_str=lambda _s: "ollama",
    ),
    GlobalAppSettingDef(
        key="ollama_base_url",
        value_type="str",
        label="Ollama — базовый URL",
        group_name="AI / LLM",
        description="Используется при провайдере ollama. Например http://localhost:11434",
        default_str=lambda _s: "http://localhost:11434",
    ),
    GlobalAppSettingDef(
        key="ollama_model",
        value_type="str",
        label="Ollama — модель",
        group_name="AI / LLM",
        description="Идентификатор модели в Ollama (pull в Ollama).",
        default_str=lambda _s: "llama3",
    ),
    GlobalAppSettingDef(
        key="ollama_timeout_seconds",
        value_type="int",
        label="LLM — таймаут ответа (сек)",
        group_name="AI / LLM",
        description="Максимум ожидания ответа для любого провайдера (30–900).",
        default_str=lambda _s: "120",
    ),
    GlobalAppSettingDef(
        key="ai_llm_max_output_tokens",
        value_type="int",
        label="LLM — максимум токенов ответа (потолок)",
        group_name="AI / LLM",
        description="Верхняя граница для max_tokens (облачные API) и num_predict (Ollama). У многих провайдеров допустимый диапазон до 8192; при ошибке 400 про max_tokens уменьшите значение или оставьте 8192.",
        default_str=lambda _s: "8192",
    ),
    GlobalAppSettingDef(
        key="openai_compatible_base_url",
        value_type="str",
        label="OpenAI-совместимый API — базовый URL",
        group_name="AI / LLM",
        description="Корень API, к /v1/chat/completions добавится автоматически. Примеры: https://api.openai.com, http://localhost:1234/v1, Azure endpoint.",
        default_str=lambda _s: "",
    ),
    GlobalAppSettingDef(
        key="openai_compatible_api_key",
        value_type="str",
        label="OpenAI-совместимый API — ключ (Bearer)",
        group_name="AI / LLM",
        description="Секрет для Authorization: Bearer. Хранится в БД; не передаётся в ответах API.",
        default_str=lambda _s: "",
    ),
    GlobalAppSettingDef(
        key="openai_compatible_model",
        value_type="str",
        label="OpenAI-совместимый API — модель",
        group_name="AI / LLM",
        description="Имя модели на стороне провайдера (gpt-4o-mini, deepseek-chat, …).",
        default_str=lambda _s: "gpt-4o-mini",
    ),
    GlobalAppSettingDef(
        key="deepseek_base_url",
        value_type="str",
        label="DeepSeek — базовый URL",
        group_name="AI / LLM",
        description="Используется при провайдере deepseek. Обычно https://api.deepseek.com (к пути /v1/chat/completions добавится автоматически).",
        default_str=lambda _s: "https://api.deepseek.com",
    ),
    GlobalAppSettingDef(
        key="deepseek_api_key",
        value_type="str",
        label="DeepSeek — API-ключ",
        group_name="AI / LLM",
        description="Bearer для api.deepseek.com. Хранится в БД.",
        default_str=lambda _s: "",
    ),
    GlobalAppSettingDef(
        key="deepseek_model",
        value_type="str",
        label="DeepSeek — модель",
        group_name="AI / LLM",
        description="Например deepseek-chat или deepseek-reasoner.",
        default_str=lambda _s: "deepseek-chat",
    ),
    GlobalAppSettingDef(
        key="groq_base_url",
        value_type="str",
        label="Groq — базовый URL",
        group_name="AI / LLM",
        description="Используется при провайдере groq. Обычно https://api.groq.com/openai/v1",
        default_str=lambda _s: "https://api.groq.com/openai/v1",
    ),
    GlobalAppSettingDef(
        key="groq_api_key",
        value_type="str",
        label="Groq — API-ключ",
        group_name="AI / LLM",
        description="Ключ из консоли Groq. Хранится в БД.",
        default_str=lambda _s: "",
    ),
    GlobalAppSettingDef(
        key="groq_model",
        value_type="str",
        label="Groq — модель",
        group_name="AI / LLM",
        description="Идентификатор модели в Groq (например llama-3.3-70b-versatile).",
        default_str=lambda _s: "llama-3.3-70b-versatile",
    ),
    GlobalAppSettingDef(
        key="mistral_base_url",
        value_type="str",
        label="Mistral — базовый URL",
        group_name="AI / LLM",
        description="Используется при провайдере mistral. Обычно https://api.mistral.ai/v1",
        default_str=lambda _s: "https://api.mistral.ai/v1",
    ),
    GlobalAppSettingDef(
        key="mistral_api_key",
        value_type="str",
        label="Mistral — API-ключ",
        group_name="AI / LLM",
        description="Ключ La Plateforme. Хранится в БД.",
        default_str=lambda _s: "",
    ),
    GlobalAppSettingDef(
        key="mistral_model",
        value_type="str",
        label="Mistral — модель",
        group_name="AI / LLM",
        description="Например mistral-small-latest, mistral-large-latest.",
        default_str=lambda _s: "mistral-small-latest",
    ),
    GlobalAppSettingDef(
        key="scenario_runs_retention_days",
        value_type="int",
        label="Журнал запусков — хранить дней",
        group_name="Журнал и файлы",
        description="0 — не удалять по возрасту (см. также лимит записей).",
        default_str=lambda s: str(s.scenario_runs_retention_days),
    ),
    GlobalAppSettingDef(
        key="scenario_runs_max_records",
        value_type="int",
        label="Журнал запусков — макс. записей",
        group_name="Журнал и файлы",
        description="0 — без лимита по количеству.",
        default_str=lambda s: str(s.scenario_runs_max_records),
    ),
    GlobalAppSettingDef(
        key="stored_files_retention_days",
        value_type="int",
        label="Загрузки — хранить дней",
        group_name="Журнал и файлы",
        description="0 — не удалять файлы stored_files по расписанию.",
        default_str=lambda s: str(s.stored_files_retention_days),
    ),
    GlobalAppSettingDef(
        key="sdo_health_beat_interval_minutes",
        value_type="int",
        label="Интервал проверки СДО (минуты)",
        group_name="Celery",
        description="Период задачи check_all_sdo_connections (1–59).",
        default_str=lambda s: str(s.sdo_health_beat_interval_minutes),
    ),
    GlobalAppSettingDef(
        key="celery_beat_enabled",
        value_type="bool",
        label="Celery Beat включён",
        group_name="Celery",
        description="Расписание проверок СДО и очистки журналов.",
        default_str=lambda s: "true" if s.celery_beat_enabled else "false",
    ),
    GlobalAppSettingDef(
        key="celery_task_time_limit",
        value_type="int",
        label="Лимит времени Celery-задачи (сек)",
        group_name="Celery",
        description="Жёсткий лимит выполнения задачи (секунды, минимум 60).",
        default_str=lambda s: str(s.celery_task_time_limit),
    ),
    GlobalAppSettingDef(
        key="orchestrator.max_concurrent_browsers",
        value_type="int",
        label="Макс. параллельных browser-сценариев",
        group_name="Оркестратор",
        description="Ограничивает одновременный запуск Playwright-воркеров. Рекомендуется ≤ числа CPU.",
        default_str=lambda s: str(s.max_concurrent_browsers),
    ),
    GlobalAppSettingDef(
        key="orchestrator.default_mode",
        value_type="str",
        label="Режим запуска браузера по умолчанию",
        group_name="Оркестратор",
        description="headless — фоновый; headed — с GUI (Xvfb); auto — по SMARTLMS_HEADED_MODE.",
        default_str=lambda s: s.browser_execution_mode,
    ),
    GlobalAppSettingDef(
        key="orchestrator.retry_attempts",
        value_type="int",
        label="Кол-во повторов при сбое сценария",
        group_name="Оркестратор",
        description="0 — без повторов.",
        default_str=lambda s: str(s.orchestrator_retry_attempts),
    ),
    GlobalAppSettingDef(
        key="orchestrator.retry_delay_sec",
        value_type="int",
        label="Задержка перед повтором (сек)",
        group_name="Оркестратор",
        description="Пауза между повторными попытками запуска сценария.",
        default_str=lambda s: str(s.orchestrator_retry_delay_sec),
    ),
    GlobalAppSettingDef(
        key="orchestrator.queue_sla_sec",
        value_type="int",
        label="SLO ожидания в очереди (сек)",
        group_name="Оркестратор",
        description=(
            "Порог для метрики smartlms_orchestrator_queue_sla_exceeded_total "
            "(время queued→running; воркер читает ORCHESTRATOR_QUEUE_SLA_SECONDS)."
        ),
        default_str=lambda s: str(s.orchestrator_queue_sla_seconds),
    ),
    GlobalAppSettingDef(
        key="orchestrator.session_timeout_min",
        value_type="int",
        label="Таймаут браузерной сессии (мин)",
        group_name="Оркестратор",
        description="Максимальное время одной browser-сессии Playwright.",
        default_str=lambda s: str(s.browser_session_timeout_min),
    ),
    GlobalAppSettingDef(
        key="orchestrator.ticket_ttl_days",
        value_type="int",
        label="Хранить тикеты оркестратора (дней)",
        group_name="Оркестратор",
        description="Через сколько дней удалять завершённые тикеты.",
        default_str=lambda _: "7",
    ),
    GlobalAppSettingDef(
        key="recorder.enabled",
        value_type="bool",
        label="Рекордер включён",
        group_name="Рекордер",
        description="Разрешить запись интерфейсных сценариев.",
        default_str=lambda _: "true",
    ),
    GlobalAppSettingDef(
        key="recorder.max_session_duration_min",
        value_type="int",
        label="Макс. длительность сессии записи (мин)",
        group_name="Рекордер",
        description="Автоматически остановить запись через N минут.",
        default_str=lambda _: "30",
    ),
    GlobalAppSettingDef(
        key="recorder.parse_structure",
        value_type="bool",
        label="Авто-анализ структуры страниц",
        group_name="Рекордер",
        description="Анализировать DOM/формы при старте сессии.",
        default_str=lambda _: "true",
    ),
    GlobalAppSettingDef(
        key="browser_ai.enabled",
        value_type="bool",
        label="Browser AI Agent включён",
        group_name="Browser AI",
        description="Включить Browser Agent (browser-use + Ollama). Требует extra [browser-ai].",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="browser_ai.model",
        value_type="str",
        label="Модель для Browser Agent",
        group_name="Browser AI",
        description="Ollama-модель для управления браузером (рекомендуется qwen2.5:7b).",
        default_str=lambda _: "qwen2.5:7b",
    ),
    GlobalAppSettingDef(
        key="browser_ai.max_steps",
        value_type="int",
        label="Макс. шагов AI-агента",
        group_name="Browser AI",
        description="Ограничение количества шагов за один запуск.",
        default_str=lambda _: "50",
    ),
    GlobalAppSettingDef(
        key="robin.min_compatibility_score",
        value_type="int",
        label="Мин. оценка совместимости Robin (%)",
        group_name="Robin Import",
        description="Предупреждение при импорте если score ниже порога.",
        default_str=lambda _: "60",
    ),
    GlobalAppSettingDef(
        key="robin.auto_sandbox_test",
        value_type="bool",
        label="Авто-тест в sandbox после импорта",
        group_name="Robin Import",
        description="Запускать импортированного робота в безопасном режиме.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="builder.security_check_enabled",
        value_type="bool",
        label="Проверка безопасности кода конструктора",
        group_name="Конструктор",
        description="AST-анализ кода перед сохранением; отклоняет опасные конструкции.",
        default_str=lambda _: "true",
    ),
    GlobalAppSettingDef(
        key="python_import.llm_enabled",
        value_type="bool",
        label="Импорт Python — анализ через LLM",
        group_name="Конструктор",
        description="Включить эндпоинты /api/scenarios/import-python/analyze и .../debug-llm.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="python_import.analysis_model",
        value_type="str",
        label="Импорт Python — модель анализа (override)",
        group_name="Конструктор",
        description="Пусто — модель активного провайдера AI/LLM. Иначе имя модели Ollama или OpenAI-compatible.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="python_import.rewrite_model",
        value_type="str",
        label="Импорт Python — модель переписывания (fallback)",
        group_name="Конструктор",
        description="Если analysis_model пуст, используется это имя; иначе игнорируется.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="python_import.debug_model",
        value_type="str",
        label="Импорт Python — модель отладки (override)",
        group_name="Конструктор",
        description="Пусто — модель активного провайдера AI/LLM.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="python_import.max_source_chars",
        value_type="int",
        label="Импорт Python — макс. размер исходника для LLM",
        group_name="Конструктор",
        description="Обрезка кода перед отправкой в модель (защита от переполнения контекста).",
        default_str=lambda _: "120000",
    ),
    # ── Вебхуки ──────────────────────────────────────────────────────────────
    GlobalAppSettingDef(
        key="webhooks.telegram.enabled",
        value_type="bool",
        label="Telegram — включён",
        group_name="Вебхуки",
        description="Отправлять уведомления о событиях SmartLMS в Telegram-бот.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="webhooks.telegram.bot_token",
        value_type="str",
        label="Telegram — токен бота",
        group_name="Вебхуки",
        description="Токен Telegram Bot API (формат: 123456:ABC…).",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="webhooks.telegram.chat_id",
        value_type="str",
        label="Telegram — Chat ID",
        group_name="Вебхуки",
        description="ID чата или канала для отправки уведомлений.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="webhooks.mattermost.enabled",
        value_type="bool",
        label="Mattermost — включён",
        group_name="Вебхуки",
        description="Отправлять уведомления в Mattermost Incoming Webhook.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="webhooks.mattermost.webhook_url",
        value_type="str",
        label="Mattermost — URL вебхука",
        group_name="Вебхуки",
        description="Incoming Webhook URL Mattermost-канала.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="webhooks.teams.enabled",
        value_type="bool",
        label="Microsoft Teams — включён",
        group_name="Вебхуки",
        description="Отправлять Adaptive Cards в Teams через Incoming Webhook.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="webhooks.teams.webhook_url",
        value_type="str",
        label="Microsoft Teams — URL вебхука",
        group_name="Вебхуки",
        description="Incoming Webhook URL Teams-канала.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="webhooks.custom.enabled",
        value_type="bool",
        label="Custom JSON Webhook — включён",
        group_name="Вебхуки",
        description="POST JSON-payload на пользовательский URL.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="webhooks.custom.url",
        value_type="str",
        label="Custom Webhook — URL",
        group_name="Вебхуки",
        description="HTTPS-эндпоинт для приёма событий SmartLMS.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="webhooks.custom.secret",
        value_type="str",
        label="Custom Webhook — секрет (HMAC)",
        group_name="Вебхуки",
        description="Опционально: секрет для подписи запроса (X-SmartLMS-Signature).",
        default_str=lambda _: "",
    ),
    # ── LDAP / Active Directory (v1.1.0) ─────────────────────────────────────
    GlobalAppSettingDef(
        key="auth.ldap_enabled",
        value_type="bool",
        label="LDAP / AD — включён",
        group_name="LDAP / AD",
        description="Разрешить вход через корпоративный Active Directory. Требует extra [ldap].",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="auth.ldap_server",
        value_type="str",
        label="LDAP — сервер",
        group_name="LDAP / AD",
        description="Hostname или IP-адрес контроллера домена AD.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="auth.ldap_port",
        value_type="int",
        label="LDAP — порт",
        group_name="LDAP / AD",
        description="Порт LDAP (стандартный: 389, LDAPS: 636).",
        default_str=lambda _: "389",
    ),
    GlobalAppSettingDef(
        key="auth.ldap_use_ssl",
        value_type="bool",
        label="LDAP — использовать SSL (LDAPS)",
        group_name="LDAP / AD",
        description="Включить TLS/SSL соединение с AD.",
        default_str=lambda _: "false",
    ),
    GlobalAppSettingDef(
        key="auth.ldap_domain",
        value_type="str",
        label="LDAP — домен",
        group_name="LDAP / AD",
        description="NetBIOS или FQDN домена, например company.local.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="auth.ldap_base_dn",
        value_type="str",
        label="LDAP — Base DN",
        group_name="LDAP / AD",
        description="Базовый DN для поиска пользователей, например DC=company,DC=local.",
        default_str=lambda _: "",
    ),
    GlobalAppSettingDef(
        key="auth.ldap_admin_group",
        value_type="str",
        label="LDAP — группа администраторов",
        group_name="LDAP / AD",
        description="DN AD-группы, члены которой получают роль admin в SmartLMS.",
        default_str=lambda _: "",
    ),
)

REGISTRY_BY_KEY: dict[str, GlobalAppSettingDef] = {d.key: d for d in GLOBAL_APP_SETTINGS}

# Порядок групп на экране админки (ключ — group_name из реестра)
_GROUP_ORDER: dict[str, int] = {
    "Брендинг": 0,
    "TLS / СДО": 1,
    "Сеть и загрузки": 2,
    "AI / LLM": 3,
    "Журнал и файлы": 4,
    "Celery": 5,
    "Оркестратор": 6,
    "Рекордер": 7,
    "Browser AI": 8,
    "Robin Import": 9,
    "Конструктор": 10,
    "Вебхуки": 11,
    "LDAP / AD": 12,
}


def group_sort_rank(group_name: str | None) -> int:
    if not group_name:
        return 99
    return _GROUP_ORDER.get(group_name, 50)


def registry_keys() -> set[str]:
    return set(REGISTRY_BY_KEY.keys())


def is_sco_setting_key(key: str) -> bool:
    return key.startswith("sco_")


def merged_registry_setting_rows(
    db_rows_by_key: dict[str, object],
    settings: Settings,
) -> list[dict[str, str | None]]:
    """
    Словари с полями key, value, value_type, label, group_name, description для ответа API.
    db_rows_by_key: ключ → ORM AppSetting или объект с теми же атриутами.
    """
    s = settings
    out: list[dict[str, str | None]] = []
    for defn in GLOBAL_APP_SETTINGS:
        row = db_rows_by_key.get(defn.key)
        if row is not None:
            value = str(getattr(row, "value", "") or "")
        else:
            value = defn.default_str(s)
        out.append(
            {
                "key": defn.key,
                "value": value,
                "value_type": defn.value_type,
                "label": defn.label,
                "group_name": defn.group_name,
                "description": defn.description,
            }
        )
    return out


def append_extra_db_rows(
    merged: list[dict[str, str | None]],
    db_rows: Sequence[object],
    registry_keys_set: set[str],
) -> None:
    """Добавить строки из БД, не входящие в реестр и не sco_*."""
    extras = []
    for row in db_rows:
        k = str(getattr(row, "key", ""))
        if k in registry_keys_set or is_sco_setting_key(k):
            continue
        extras.append(row)
    extras.sort(
        key=lambda r: (
            group_sort_rank(getattr(r, "group_name", None)),
            getattr(r, "group_name", None) or "",
            getattr(r, "key", ""),
        )
    )
    for r in extras:
        merged.append(
            {
                "key": getattr(r, "key", ""),
                "value": str(getattr(r, "value", "") or ""),
                "value_type": str(getattr(r, "value_type", None) or "str"),
                "label": getattr(r, "label", None),
                "group_name": getattr(r, "group_name", None),
                "description": getattr(r, "description", None),
            }
        )
