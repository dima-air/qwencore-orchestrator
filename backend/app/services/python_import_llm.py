"""
@file: python_import_llm.py
@description: LLM-анализ и отладка импорта Python-сценариев (структурированный JSON).
@created: 2026-04-13
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.services.app_settings_service import get_bool_setting_db, get_int_setting_db, get_str_setting_db
from app.services.llm_unified import LLMChatError, unified_llm_chat
from app.services.python_import_llm_ready import parse_ready_from_llm_report
from app.services.scenario_sandbox import security_analyzer

PROMPT_VERSION = "python_import_v3"

# Фаза 1: только метаданные и схемы — короткий JSON, укладывается в лимит вывода.
_SYSTEM_ANALYZE_META = """Ты — ведущий инженер SmartLMS (Python, Celery, динамические сценарии).

Задача: по исходному Python-модулю подготовить МЕТАДАННЫЕ для импорта в каталог SmartLMS.
Переписывание кода будет отдельным шагом — здесь НЕ включай полный исходник и НЕ включай поле rewritten_python.

Жёсткие правила:
- Ответ ТОЛЬКО один JSON-объект (без markdown, без ```), UTF-8, валидный JSON.
- Поля верхнего уровня (только они):
  - "scenario_meta": объект с ключами: "slug", "title", "description", "scenario_type"
    (scenario_type только: "api" | "browser" | "hybrid").
  - "parameters_schema": JSON Schema (properties/required/types) для полей запуска сценария.
    Включи сюда все параметры подключения и секреты, которые не должны быть в коде: например
    app_id, secret_key, base_url, verify_tls, таймауты — с понятными description на русском.
    Типы: string/boolean/number. required — только то, без чего сценарий не имеет смысла.
  - "kwargs_example": пример значений для формы запуска: используй явные плейсхолдеры
    ("YOUR_APP_ID", "YOUR_SECRET", "https://example.com") — не выдумывай реальные секреты.
  - "ui_meta": объект с полями guide: summary, prerequisites, steps, warnings (строки на русском);
    в warnings укажи, что секреты задаются только в теле запуска, не в коде.
  - "findings": краткие замечания по переносу (без дублирования длинных списков).

slug: только [a-z0-9-], 2..100 символов, не начинать/не заканчивать дефисом.

Пиши пояснения на русском; идентификаторы в коде — латиница."""

# Фаза 2: только код — модель часто выдаёт длинный текст; требуем компактный каркас.
_SYSTEM_ANALYZE_REWRITE = """Ты — инженер SmartLMS. По исходному модулю сгенерируй переписанный Python для сценария.

Жёсткие правила:
- Ответ ТОЛЬКО один JSON-объект (без markdown, без ```), UTF-8, валидный JSON.
- Единственное поле верхнего уровня: "rewritten_python" (строка).

Содержимое rewritten_python:
- Валидный Python 3.11+; entrypoint: async def run_<идентификатор_из_slug>(body: dict, progress_fn=None) -> dict
  (идентификатор: slug с дефисами заменены на подчёркивания, только [a-z0-9_], префикс run_).
  Либо class ... с async def execute(...) для browser/hybrid — если это уместнее по исходнику.
- В начале run_* извлеки конфигурацию из body: app_id, secret_key, base_url, verify_tls и т.д.
  через body.get(...) с разумными default (например verify_tls: bool = True). Не оставляй константы
  APPID/SECRETKEY в модуле — только чтение из body (или из вложенного body["connection"] если логично).
- По желанию: мини-модель pydantic.BaseModel для валидации полей из body — если укладывается в лимит.
- Для подписи REST API Mirapolis/СДО допустимо hashlib.md5(...) по контракту API — это норма, не заменяй на SHA256 «из соображений безопасности».
- Тяжёлый синхронный код из исходника можно вызывать через await asyncio.to_thread(...), если иначе блокируется event loop.
- httpx.Client(verify=...) — передавай verify из body (bool), по умолчанию True.
- Не используй eval/exec/open/input/breakpoint/getattr на опасных именах.

КРИТИЧЕСКИ (лимит вывода API): строка rewritten_python НЕ ДОЛЖНА превышать ~9000 символов.
Если исходник большой — НЕ копируй его построчно: дай компактный каркас, вспомогательные функции-заглушки,
комментарии # TODO с описанием, какую логику перенести из каких частей исходника.
Код должен компилироваться; лучше короткий каркас, чем обрыв посреди строки."""

_SYSTEM_DEBUG = """Ты — ревьюер сценариев SmartLMS (динамический Python, запуск через Celery, поля запуска = kwargs/body).

Контекст платформы (обязательно учитывай):
1) Секреты и параметры подключения (app_id, secret key, base URL, verify TLS, токены) должны приходить
   в **body** при запуске. Хороший код читает их через body.get / pydantic и не содержит литералов
   реальных прод-секретов. Если в коде есть только плейсхолдеры или извлечение из body — это норма.
2) Подпись API Mirapolis/СДО (и аналоги) по документации строится через **hashlib.md5** от заданной строки
   (URL, query и т.д.) — это контракт внешнего API, а не «хранение паролей». НЕ считай это уязвимостью,
   НЕ требуй заменить MD5 на SHA256/HMAC только из-за подписи запроса. Не включай такие пункты в список критических проблем.
3) verify=False у httpx допустимо как опция из body (например verify_tls=false для тестового стенда);
   предпочтительно default verify=True из body.get("verify_tls", True). Не занижай READY до «no» одной только
   возможностью отключить TLS, если это параметризовано.
4) async run_* с синхронными вызовами внутри — отметь как рекомендацию (asyncio.to_thread / aiohttp), но не делай
   это единственной причиной READY: no, если сценарий иначе корректен для черновика.
5) Заглушки TODO и неполная логика после импорта — ожидаемы; укажи в рекомендациях, не блокируй READY только из-за них,
   если есть рабочий entrypoint и конфиг через body описан.

Структура ответа (текст на русском, не JSON):
- Кратко: **Критично** (только eval/exec, отсутствие entrypoint, явные литералы секретов в коде).
- **Рекомендации** — остальное (сеть, логи, потоки, валидация).
- Одна строка в конце, строго: READY: yes или READY: no

READY: yes — если можно сохранить сценарий и заполнить поля запуска: секреты в body, entrypoint есть,
   нет опасных конструкций из п.5 политики песочницы (eval/exec/…).
READY: no — только при действительно блокирующих проблемах (нет run_*, захардкоженные секреты, eval и т.п.)."""


class _ScenarioMeta(BaseModel):
    slug: str = ""
    title: str = ""
    description: str = ""
    scenario_type: str = "api"

    @field_validator("scenario_type")
    @classmethod
    def _st(cls, v: str) -> str:
        s = (v or "api").strip().lower()
        if s not in ("api", "browser", "hybrid"):
            return "api"
        return s


class _LlmMetaEnvelope(BaseModel):
    scenario_meta: _ScenarioMeta = Field(default_factory=_ScenarioMeta)
    parameters_schema: dict[str, Any] = Field(default_factory=dict)
    kwargs_example: dict[str, Any] = Field(default_factory=dict)
    ui_meta: dict[str, Any] = Field(default_factory=dict)
    findings: list[str] = Field(default_factory=list)

    @field_validator("findings", mode="before")
    @classmethod
    def _findings_to_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            s = value.strip()
            return [s] if s else []
        s = str(value).strip()
        return [s] if s else []


class _LlmRewriteEnvelope(BaseModel):
    rewritten_python: str = ""


def _run_fn_name_from_slug(slug: str) -> str:
    """measure-test-processor -> run_measure_test_processor"""
    parts = [p for p in (slug or "").strip().lower().replace("-", "_").split("_") if p]
    base = "_".join(parts) or "imported"
    return f"run_{base}"


def _stub_rewritten_python(slug: str) -> str:
    fn = _run_fn_name_from_slug(slug)
    doc = (
        "Каркас: перепись через LLM недоступна (лимит ответа или ошибка). "
        "Допишите логику по исходному модулю вручную."
    )
    return (
        f"async def {fn}(body: dict, progress_fn=None) -> dict:\n"
        f'    """{doc}"""\n'
        f"    _ = progress_fn\n"
        f'    return {{"ok": False, "error": "stub", "message": "Замените каркас реализацией."}}\n'
    )


def _slug_from_filename(name: str) -> str:
    base = (name or "").rsplit("/", 1)[-1].replace(".py", "").strip().lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    if len(base) < 2:
        base = "imported-script"
    if not re.match(r"^[a-z0-9]", base):
        base = "scn-" + base
    if len(base) > 100:
        base = base[:100].rstrip("-")
    return base


def _sanitize_slug(slug: str, fallback: str) -> str:
    s = (slug or "").strip().lower()
    s = re.sub(r"[^a-z0-9\-]+", "-", s).strip("-")
    if len(s) < 2:
        s = fallback
    if len(s) > 100:
        s = s[:100].rstrip("-")
    if not re.match(r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$", s):
        s = fallback
    return s


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def _llm_enabled(db: Session | None) -> bool:
    return get_bool_setting_db(db, "python_import.llm_enabled") if db else False


def _max_chars(db: Session | None) -> int:
    if db is None:
        return 120_000
    return max(10_000, min(get_int_setting_db(db, "python_import.max_source_chars"), 500_000))


def _model_for_task(db: Session | None, key: str) -> str | None:
    """Пустая строка в настройках => использовать модель провайдера по умолчанию."""
    if db is None:
        return None
    raw = get_str_setting_db(db, key)
    r = (raw or "").strip()
    return r or None


def _model_analyze(db: Session | None) -> str | None:
    for key in ("python_import.analysis_model", "python_import.rewrite_model"):
        m = _model_for_task(db, key)
        if m:
            return m
    return None


def analyze_import(
    source_code: str,
    *,
    filename: str | None,
    db: Session,
) -> dict[str, Any]:
    """Возвращает dict полей для PythonImportAnalyzeResponse (+ internal keys)."""
    if not _llm_enabled(db):
        raise LLMChatError("Импорт Python через LLM отключён (python_import.llm_enabled=false).")

    max_c = max(10_000, min(_max_chars(db), 500_000))
    truncated = False
    truncation_note = ""
    code = source_code
    if len(code) > max_c:
        code = code[:max_c]
        truncated = True
        truncation_note = f"Исходный код обрезан до {max_c} символов."

    hint_slug = _slug_from_filename(filename or "")
    user_meta = (
        f"Имя файла (подсказка): {filename or '(не указано)'}\n"
        f"Предлагаемый slug из имени файла: {hint_slug}\n\n"
        f"--- ИСХОДНЫЙ КОД ---\n{code}\n--- КОНЕЦ ---\n"
    )
    messages_meta = [
        {"role": "system", "content": _SYSTEM_ANALYZE_META},
        {"role": "user", "content": user_meta},
    ]
    model_ov = _model_analyze(db)
    raw_meta = unified_llm_chat(
        messages_meta,
        db=db,
        model_override=model_ov,
        max_output_tokens=4096,
    )

    try:
        data_meta = _extract_json_object(raw_meta)
        env_meta = _LlmMetaEnvelope.model_validate(data_meta)
    except (json.JSONDecodeError, ValueError) as e:
        raise LLMChatError(
            f"LLM вернул невалидный JSON (метаданные): {e}. "
            f"Фрагмент ответа: {raw_meta[:400]!r}..."
        ) from e

    meta = env_meta.scenario_meta
    slug = _sanitize_slug(meta.slug, hint_slug)
    title = (meta.title or "").strip() or slug.replace("-", " ").title()
    desc = (meta.description or "").strip() or f"Импортированный сценарий «{title}»."
    st: Any = meta.scenario_type
    if st not in ("api", "browser", "hybrid"):
        st = "api"

    findings: list[str] = list(env_meta.findings) if env_meta.findings else []

    run_hint = _run_fn_name_from_slug(slug)
    user_rewrite = (
        f"Итоговый slug (используй в коде): {slug}\n"
        f"Предлагаемый entrypoint: async def {run_hint}(body: dict, progress_fn=None) -> dict\n"
        f"Тип сценария: {st}\n\n"
        f"--- ИСХОДНЫЙ КОД ---\n{code}\n--- КОНЕЦ ---\n"
    )
    messages_rewrite = [
        {"role": "system", "content": _SYSTEM_ANALYZE_REWRITE},
        {"role": "user", "content": user_rewrite},
    ]
    rewritten = ""
    try:
        raw_rw = unified_llm_chat(
            messages_rewrite,
            db=db,
            model_override=model_ov,
            max_output_tokens=16_384,
        )
        data_rw = _extract_json_object(raw_rw)
        env_rw = _LlmRewriteEnvelope.model_validate(data_rw)
        rewritten = (env_rw.rewritten_python or "").strip()
    except LLMChatError as e:
        findings.append(f"Перепись кода (LLM): {e!s}")
    except (json.JSONDecodeError, ValueError) as e:
        findings.append(f"Перепись кода: невалидный JSON — {e!s}")

    if not rewritten:
        rewritten = _stub_rewritten_python(slug)
        findings.append(
            "Сгенерирован минимальный каркас run_*: перепись через LLM недоступна или вернула пустой код."
        )

    return {
        "suggested_slug": slug,
        "suggested_title": title[:255],
        "suggested_description": desc[:4000],
        "suggested_scenario_type": st,
        "suggested_parameters_schema": env_meta.parameters_schema if isinstance(env_meta.parameters_schema, dict) else {},
        "suggested_kwargs_example": env_meta.kwargs_example if isinstance(env_meta.kwargs_example, dict) else {},
        "suggested_ui_meta": env_meta.ui_meta if isinstance(env_meta.ui_meta, dict) else {},
        "rewritten_python_preview": rewritten,
        "llm_findings": findings,
        "truncated": truncated,
        "truncation_note": truncation_note,
    }


def debug_import(
    compiled_python: str,
    kwargs_sample: dict[str, Any],
    *,
    db: Session,
) -> dict[str, Any]:
    if not _llm_enabled(db):
        raise LLMChatError("Импорт Python через LLM отключён (python_import.llm_enabled=false).")

    syntax_ok = True
    syntax_error: str | None = None
    try:
        compile(compiled_python, "<python_import_debug>", "exec")
    except SyntaxError as e:
        syntax_ok = False
        syntax_error = str(e)

    sec = security_analyzer.analyze(compiled_python)
    security_is_safe = sec.is_safe
    violations = list(sec.violations)
    warnings = list(sec.warnings)

    kw_json = json.dumps(kwargs_sample, ensure_ascii=False, indent=2)[:8000]
    user = (
        "При запуске сценария параметры подключения и секреты передаются в **body** "
        "(ниже — пример kwargs/body для формы запуска).\n\n"
        f"Пример body/kwargs (JSON):\n{kw_json}\n\n"
        f"--- КОД ---\n{compiled_python[:120_000]}\n--- КОНЕЦ ---\n"
    )
    messages = [
        {"role": "system", "content": _SYSTEM_DEBUG},
        {"role": "user", "content": user},
    ]
    model_ov = _model_for_task(db, "python_import.debug_model")
    report = unified_llm_chat(
        messages,
        db=db,
        model_override=model_ov,
        max_output_tokens=8192,
    )

    ready = syntax_ok and security_is_safe
    blockers: list[str] = []
    if not syntax_ok:
        blockers.append("Синтаксическая ошибка Python")
    if not security_is_safe:
        blockers.append("Код не прошёл AST-проверку безопасности")
    llm_ready = parse_ready_from_llm_report(report)
    if llm_ready is False:
        ready = False
        blockers.append("LLM: READY: no")

    return {
        "syntax_ok": syntax_ok,
        "syntax_error": syntax_error,
        "security_is_safe": security_is_safe,
        "security_violations": violations,
        "security_warnings": warnings,
        "llm_debug_report": report,
        "ready_for_import": ready,
        "ready_blockers": blockers,
    }
