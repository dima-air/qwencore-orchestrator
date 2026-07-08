"""
@file: assistant.py
@description: AI-помощники #2 Scenario Generator и #3 Execution Copilot (Ollama).
@created: 2026-03-23
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.user import User
from app.rate_limit import limiter
from app.schemas.assistant import (
    AssistantStatusResponse,
    BrowserAgentRequest,
    BrowserAgentResponse,
    BrowserAgentStatusResponse,
    DataPrepAssistantRequest,
    DataPrepAssistantResponse,
    ExecutionCopilotRequest,
    ExecutionCopilotResponse,
    ResultAnalyzerRequest,
    ResultAnalyzerResponse,
    ScenarioGeneratorRequest,
    ScenarioGeneratorResponse,
    TrainingReportAssistantRequest,
    TrainingReportAssistantResponse,
    TroubleshooterRequest,
    TroubleshooterResponse,
)
from app.services.app_settings_service import (
    get_bool_setting_db,
    get_int_setting_db,
    get_str_setting_db,
)
from app.services.assistant_context import compact_navigator_context
from app.services.browser_use_agent import browser_use_agent
from app.services.llm_unified import LLMChatError, assistant_llm_status_fields, unified_llm_chat

router = APIRouter(prefix="/assistant", tags=["assistant"])

_SYSTEM_SCENARIO_GENERATOR = """Ты — архитектор интеграций SmartLMS с платформой Mirapolis СДО (REST API v2 с MD5-подписью).
Пользователь описывает задачу. Твоя цель — предложить, как реализовать её в оркестраторе: какие модули Mirapolis, какие HTTP-методы и пути (паттерн {base}/lms/service/v2/{module}/…), какие параметры вынести в форму.

Правила:
- Не выдумывай несуществующие в каталоге сценарии: если похожее уже есть — укажи slug и что дополнить.
- Для нового сценария предложи черновик JSON Schema параметров (type object, properties, required) в блоке кода ```json … ``` — совместимо с динамической формой (целые числа, массивы int, строки, boolean).
- Укажи риски: нужен ли веб-логин (lms/Do) или достаточно signed API; секреты не запрашивать.
- Пиши по-русски, структурировано (заголовки ##), кратко."""

_SYSTEM_EXECUTION_COPILOT = """Ты — помощник по отладке запусков сценариев SmartLMS и вызовов Mirapolis API v2.
Пользователь сообщает slug сценария и что пошло не так. Помоги локализовать причину: подпись MD5, verify_tls, веб-учётка vs App ID, лимиты, формат тела, типичные коды HTTP.

Правила:
- Не проси пароли и секреты; не предлагай обход ИБ.
- Если данных мало — перечисли, что проверить на стороне администратора (подключение СДО, тест signed API, логи).
- Пиши по-русски, маркированные списки, без воды."""

_SYSTEM_RESULT_ANALYZER = """Ты — аналитик результатов сценариев SmartLMS (Mirapolis СДО).
Пользователь прислал slug сценария, вопрос и опционально JSON результата (таблица, errors, ok, total_rows).

Правила:
- Не запрашивай секреты и персональные данные; работай с агрегатами и структурой.
- Ответ: краткие выводы, риски, что проверить в СДО, при необходимости — предложение фильтров/повторного запуска.
- Пиши по-русски, заголовки ## и списки."""

_SYSTEM_DATA_PREP = """Ты — помощник по подготовке данных для SmartLMS и Mirapolis API v2.
Пользователь описывает файл/выгрузку; могут быть переданы имена колонок и пример строк (JSON).

Правила:
- Предложи схему колонок, переименования, типы (int/date/string), проверки дубликатов и пустых значений.
- Укажи, какие сценарии SmartLMS близки (slug из контекста каталога), без выдуманных эндпоинтов Mirapolis.
- Не проси PII и пароли. Пиши по-русски, структурировано."""

_SYSTEM_TROUBLESHOOTER = """Ты — инженер поддержки SmartLMS (оркестратор + Celery + PostgreSQL + Redis + Nginx + Mirapolis СДО).

Правила:
- Не проси пароли, токены и PII; не предлагай отключать ИБ или verify_tls «навсегда» — только как диагностический шаг на тесте с объяснением риска.
- Давай пошаговую диагностику: подключение СДО (test/health), JWT, worker/beat, Redis, логи, типичные коды HTTP Mirapolis v2.
- Пиши по-русски, короткие списки."""

_SYSTEM_TRAINING_REPORT = """Ты — аналитик отчётов по обучению в Mirapolis СДО (успеваемость, завершение, дедлайны).

Правила:
- Работай только с агрегатами и структурой; не запрашивай и не выводи персональные данные.
- Предлагай, какие отчёты/сценарии SmartLMS уместны (report-fetch, measure-progress-export и т.д.), как интерпретировать метрики.
- Пиши по-русски, практично."""


def _require_assistants_enabled(db: Session) -> None:
    if not get_bool_setting_db(db, "ai_assistants_enabled"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="AI-помощники отключены. Включите их в Администрирование → Настройки (ai_assistants_enabled) и настройте провайдер LLM.",
        )


def _llm_chat_or_503(messages: list[dict[str, str]], db: Session) -> str:
    try:
        return unified_llm_chat(messages, db=db)
    except LLMChatError as e:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from e


@router.get("/status", response_model=AssistantStatusResponse)
def assistant_status(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> AssistantStatusResponse:
    api_key = get_str_setting_db(db, "openai_compatible_api_key")
    active = assistant_llm_status_fields(db)
    return AssistantStatusResponse(
        assistants_enabled=get_bool_setting_db(db, "ai_assistants_enabled"),
        ai_llm_provider=active["ai_llm_provider"],
        ollama_base_url=get_str_setting_db(db, "ollama_base_url"),
        ollama_model=get_str_setting_db(db, "ollama_model"),
        ollama_timeout_seconds=max(30, min(900, get_int_setting_db(db, "ollama_timeout_seconds") or 120)),
        openai_compatible_base_url=get_str_setting_db(db, "openai_compatible_base_url"),
        openai_compatible_model=get_str_setting_db(db, "openai_compatible_model"),
        openai_compatible_api_key_configured=bool(api_key and str(api_key).strip()),
        browser_agent_available=browser_use_agent.is_available(),
        llm_provider_display=active["llm_provider_display"],
        llm_active_base_url=active["llm_active_base_url"],
        llm_active_model=active["llm_active_model"],
        llm_api_key_configured=active["llm_api_key_configured"],
    )


@router.post("/scenario-generator", response_model=ScenarioGeneratorResponse)
@limiter.limit("25/minute")
def scenario_generator(
    request: Request,
    body: ScenarioGeneratorRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ScenarioGeneratorResponse:
    """#2 — чертёж сценария по текстовой постановке (LLM)."""
    _require_assistants_enabled(db)
    ctx = compact_navigator_context()
    user_parts = [
        "Контекст каталога SmartLMS / Mirapolis (сжато):\n",
        ctx,
        "\n\nЗадача пользователя:\n",
        body.goal.strip(),
    ]
    if (body.extra_context or "").strip():
        user_parts.extend(["\n\nДополнительно:\n", body.extra_context.strip()])
    messages = [
        {"role": "system", "content": _SYSTEM_SCENARIO_GENERATOR},
        {"role": "user", "content": "".join(user_parts)},
    ]
    reply = _llm_chat_or_503(messages, db)
    return ScenarioGeneratorResponse(reply_markdown=reply)


@router.post("/execution-copilot", response_model=ExecutionCopilotResponse)
@limiter.limit("25/minute")
def execution_copilot(
    request: Request,
    body: ExecutionCopilotRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ExecutionCopilotResponse:
    """#3 — разбор сбоя / странного результата запуска (LLM)."""
    _require_assistants_enabled(db)
    summary_line = ""
    if body.result_summary:
        try:
            summary_line = "\nАгрегаты результата (JSON):\n" + json.dumps(
                body.result_summary,
                ensure_ascii=False,
                indent=2,
            )[:4000]
        except (TypeError, ValueError):
            summary_line = ""
    user_content = (
        f"Сценарий (slug): `{body.scenario_slug.strip()}`\n\n"
        f"Описание и ошибки:\n{body.outcome_text.strip()}"
        f"{summary_line}"
    )
    messages = [
        {"role": "system", "content": _SYSTEM_EXECUTION_COPILOT},
        {"role": "user", "content": user_content},
    ]
    reply = _llm_chat_or_503(messages, db)
    return ExecutionCopilotResponse(reply_markdown=reply)


@router.post("/result-analyzer", response_model=ResultAnalyzerResponse)
@limiter.limit("25/minute")
def result_analyzer(
    request: Request,
    body: ResultAnalyzerRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> ResultAnalyzerResponse:
    """#4 — разбор результата успешного или частичного запуска (LLM)."""
    _require_assistants_enabled(db)
    ctx = compact_navigator_context()
    parts = [
        "Каталог сценариев (сжато):\n",
        ctx,
        f"\n\nСценарий: `{body.scenario_slug.strip()}`\n\nВопрос:\n{body.question.strip()}",
    ]
    if body.result_json:
        try:
            parts.append("\n\nJSON результата:\n" + json.dumps(body.result_json, ensure_ascii=False, indent=2)[:8000])
        except (TypeError, ValueError):
            pass
    if (body.result_notes or "").strip():
        parts.append("\n\nЗаметки:\n" + body.result_notes.strip()[:8000])
    messages = [
        {"role": "system", "content": _SYSTEM_RESULT_ANALYZER},
        {"role": "user", "content": "".join(parts)},
    ]
    reply = _llm_chat_or_503(messages, db)
    return ResultAnalyzerResponse(reply_markdown=reply)


@router.post("/data-prep", response_model=DataPrepAssistantResponse)
@limiter.limit("25/minute")
def data_prep_assistant(
    request: Request,
    body: DataPrepAssistantRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> DataPrepAssistantResponse:
    """#5 — нормализация и сопоставление колонок под импорт/отчёты (LLM)."""
    _require_assistants_enabled(db)
    ctx = compact_navigator_context()
    cols = ", ".join(body.column_names[:120]) if body.column_names else "(не указаны)"
    user_blob = (
        f"Цель:\n{body.goal.strip()}\n\nКолонки: {cols}\n\nПример строк (JSON):\n"
        f"{(body.sample_rows_json or '').strip()[:11000]}"
    )
    messages = [
        {"role": "system", "content": _SYSTEM_DATA_PREP},
        {
            "role": "user",
            "content": "Контекст каталога SmartLMS:\n" + ctx + "\n\n---\n\n" + user_blob,
        },
    ]
    reply = _llm_chat_or_503(messages, db)
    return DataPrepAssistantResponse(reply_markdown=reply)


@router.post("/troubleshooter", response_model=TroubleshooterResponse)
@limiter.limit("25/minute")
def troubleshooter(
    request: Request,
    body: TroubleshooterRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TroubleshooterResponse:
    """#6 — диагностика инфраструктуры и связи с СДО (LLM)."""
    _require_assistants_enabled(db)
    parts = [f"Ситуация:\n{body.situation.strip()}"]
    if (body.checked_already or "").strip():
        parts.append("\nУже проверено:\n" + body.checked_already.strip()[:4000])
    messages = [
        {"role": "system", "content": _SYSTEM_TROUBLESHOOTER},
        {"role": "user", "content": "\n\n".join(parts)},
    ]
    reply = _llm_chat_or_503(messages, db)
    return TroubleshooterResponse(reply_markdown=reply)


@router.post("/training-report-assistant", response_model=TrainingReportAssistantResponse)
@limiter.limit("25/minute")
def training_report_assistant(
    request: Request,
    body: TrainingReportAssistantRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> TrainingReportAssistantResponse:
    """#7 — интерпретация отчётов обучения (LLM)."""
    _require_assistants_enabled(db)
    blob = body.question.strip()
    if body.context_json:
        try:
            blob += "\n\nКонтекст (JSON):\n" + json.dumps(body.context_json, ensure_ascii=False, indent=2)[:6000]
        except (TypeError, ValueError):
            pass
    messages = [
        {"role": "system", "content": _SYSTEM_TRAINING_REPORT},
        {"role": "user", "content": blob},
    ]
    reply = _llm_chat_or_503(messages, db)
    return TrainingReportAssistantResponse(reply_markdown=reply)


# ── #8 Browser Agent ──────────────────────────────────────────────────────────


@router.get("/browser-agent/status", response_model=BrowserAgentStatusResponse)
def browser_agent_status(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> BrowserAgentStatusResponse:
    """Доступность Browser Agent без запуска задачи (быстрая проверка)."""
    available = browser_use_agent.is_available()
    reason = None if available else browser_use_agent.get_unavailable_reason()
    return BrowserAgentStatusResponse(
        available=available,
        reason=reason,
        ollama_url=get_str_setting_db(db, "ollama_base_url"),
        model=get_str_setting_db(db, "ollama_model"),
    )


@router.post("/browser-agent", response_model=BrowserAgentResponse)
@limiter.limit("5/minute")
async def browser_agent_assistant(
    request: Request,
    body: BrowserAgentRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> BrowserAgentResponse:
    """
    #8 — Browser Agent: выполняет задачу в браузере на естественном языке.

    Использует browser-use + Ollama (self-hosted).
    Применение:
    - Автоматизация UI без написания кода
    - Проверка работоспособности интерфейса
    - Извлечение данных со страниц
    - Анализ и исправление упавших сценариев

    Требует: extra [browser-ai] + запущенный Ollama + Playwright.
    """
    if not browser_use_agent.is_available():
        reason = browser_use_agent.get_unavailable_reason()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Browser Agent недоступен. {reason or ''} "
                "Убедитесь что установлен extra [browser-ai] и запущен Ollama."
            ).strip(),
        )

    result = await browser_use_agent.execute_task(
        task_description=body.task,
        target_url=body.target_url,
        model=body.model or get_str_setting_db(db, "ollama_model"),
        max_steps=body.max_steps,
    )

    return BrowserAgentResponse(
        success=result["success"],
        result=result.get("result"),
        steps_taken=result.get("steps_taken", 0),
        final_url=result.get("final_url"),
        error=result.get("error"),
        execution_time_seconds=result.get("execution_time_seconds"),
    )


@router.post("/browser-agent/assist-scenario", response_model=BrowserAgentResponse)
@limiter.limit("10/minute")
async def browser_agent_assist_scenario(
    request: Request,
    scenario_code: str,
    error_message: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> BrowserAgentResponse:
    """
    #8b — AI-анализ упавшего сценария.
    Не запускает браузер — только LLM-анализ кода и ошибки.
    Работает без browser-use; требует только Ollama.
    """
    _require_assistants_enabled(db)
    result = await browser_use_agent.assist_failing_scenario(
        scenario_code=scenario_code,
        error_message=error_message,
    )
    return BrowserAgentResponse(
        success=result["success"],
        result=result.get("suggestion"),
        error=result.get("error"),
    )
