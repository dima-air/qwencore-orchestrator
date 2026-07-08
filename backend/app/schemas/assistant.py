"""
@file: assistant.py
@description: Запросы/ответы AI-помощников (#2 Scenario Generator, #3 Execution Copilot).
@created: 2026-03-23
"""

from typing import Any

from pydantic import BaseModel, Field


class ScenarioGeneratorRequest(BaseModel):
    """Описание задачи автоматизации — модель предложит чертёж сценария."""

    goal: str = Field(..., min_length=10, max_length=8000, description="Что нужно сделать в СДО / оркестраторе")
    extra_context: str = Field(
        default="",
        max_length=4000,
        description="Опционально: ограничения, ID модулей, примеры полей",
    )


class ScenarioGeneratorResponse(BaseModel):
    reply_markdown: str = Field(..., description="Ответ модели (Markdown): план, эндпоинты, черновик parameters_schema")


class ExecutionCopilotRequest(BaseModel):
    """Разбор неудачного или непонятного запуска сценария."""

    scenario_slug: str = Field(..., min_length=1, max_length=128)
    outcome_text: str = Field(
        ...,
        min_length=5,
        max_length=8000,
        description="Что произошло: сообщения UI, фрагменты ответа API, коды ошибок",
    )
    result_summary: dict[str, Any] | None = Field(
        default=None,
        description="Опционально: агрегаты из ответа (updated, total, errors_count, …)",
    )


class ExecutionCopilotResponse(BaseModel):
    reply_markdown: str


class ResultAnalyzerRequest(BaseModel):
    """Интерпретация результата сценария (таблица, агрегаты, аномалии)."""

    scenario_slug: str = Field(..., min_length=1, max_length=128)
    question: str = Field(
        ...,
        min_length=5,
        max_length=4000,
        description="Что нужно понять по результату (ошибки, доли, выбросы, следующий шаг)",
    )
    result_json: dict[str, Any] | None = Field(
        default=None,
        description="Сырой или частичный JSON ответа run (ok, rows, errors, …)",
    )
    result_notes: str = Field(
        default="",
        max_length=8000,
        description="Текстом: что видели в UI, если JSON не полный",
    )


class ResultAnalyzerResponse(BaseModel):
    reply_markdown: str


class DataPrepAssistantRequest(BaseModel):
    """Подготовка данных / сопоставление колонок под импорт или отчёт."""

    goal: str = Field(
        ...,
        min_length=10,
        max_length=8000,
        description="Задача: нормализовать Excel, сопоставить поля Mirapolis, проверить типы",
    )
    column_names: list[str] = Field(default_factory=list, max_length=200)
    sample_rows_json: str = Field(
        default="",
        max_length=12000,
        description="Необязательно: 1–3 строки как JSON-массив объектов",
    )


class DataPrepAssistantResponse(BaseModel):
    reply_markdown: str


class TroubleshooterRequest(BaseModel):
    """Диагностика инфраструктуры SmartLMS и связи с СДО (без секретов)."""

    situation: str = Field(
        ...,
        min_length=10,
        max_length=8000,
        description="Симптомы: ошибка UI, Celery, TLS, тест подключения, таймауты",
    )
    checked_already: str = Field(
        default="",
        max_length=4000,
        description="Что уже проверили (версии, логи, ping — без паролей)",
    )


class TroubleshooterResponse(BaseModel):
    reply_markdown: str


class TrainingReportAssistantRequest(BaseModel):
    """Помощь по отчётам обучения / успеваемости (агрегаты, без ПДн)."""

    question: str = Field(..., min_length=10, max_length=8000)
    context_json: dict[str, Any] | None = Field(
        default=None,
        description="Опционально: агрегаты (числа, названия колонок), не персональные строки",
    )


class TrainingReportAssistantResponse(BaseModel):
    reply_markdown: str


class AssistantStatusResponse(BaseModel):
    """Состояние AI-модуля без вызова LLM (для UI)."""

    assistants_enabled: bool
    ai_llm_provider: str = "ollama"
    ollama_base_url: str
    ollama_model: str
    ollama_timeout_seconds: int
    openai_compatible_base_url: str = ""
    openai_compatible_model: str = ""
    openai_compatible_api_key_configured: bool = False
    browser_agent_available: bool = False
    # Активный провайдер (удобно для одного блока статуса в UI)
    llm_provider_display: str = ""
    llm_active_base_url: str = ""
    llm_active_model: str = ""
    llm_api_key_configured: bool = True


# ── Browser Agent (#8) ────────────────────────────────────────────────────────


class BrowserAgentRequest(BaseModel):
    """
    Задача для AI Browser Agent (browser-use + Ollama).
    Агент открывает браузер и выполняет задачу на естественном языке.
    """

    task: str = Field(
        ...,
        min_length=10,
        max_length=4000,
        description="Задача на естественном языке: что нужно сделать в браузере",
    )
    target_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Стартовый URL; если None — агент сам определяет",
    )
    model: str | None = Field(
        default=None,
        max_length=128,
        description="Модель Ollama для агента; None — использовать OLLAMA_MODEL из настроек",
    )
    max_steps: int = Field(
        default=25,
        ge=1,
        le=100,
        description="Максимум шагов агента (default 25)",
    )


class BrowserAgentResponse(BaseModel):
    """Результат выполнения задачи Browser Agent."""

    success: bool
    result: str | None = Field(default=None, description="Итог задачи (текст)")
    steps_taken: int = Field(default=0)
    final_url: str | None = None
    error: str | None = None
    execution_time_seconds: float | None = None


class BrowserAgentStatusResponse(BaseModel):
    """Доступность Browser Agent без запуска задачи."""

    available: bool
    reason: str | None = None
    ollama_url: str
    model: str
