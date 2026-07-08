"""
@file: api_navigator_catalog.py
@description: Сборка каталога API Navigator из реестра сценариев и статических подсказок.
@created: 2026-03-23
"""

from __future__ import annotations

import re
from typing import Any

from app.core.version import __version__
from app.scenarios.registry import SCENARIOS
from app.schemas.navigator import (
    NavigatorCatalog,
    NavigatorCoreEndpoint,
    NavigatorMirapolisBlock,
    NavigatorMirapolisModule,
    NavigatorScenarioEndpoint,
    NavigatorScenarioItem,
    NavigatorSearchResult,
)

_MIRAPOLIS_MODULES: list[tuple[str, str]] = [
    ("persons", "Пользователи СДО (person)"),
    ("personGroups", "Группы пользователей"),
    ("measures", "Мероприятия / курсы"),
    ("measureRegistration", "Запись на мероприятия"),
    ("measureResults", "Результаты"),
    ("measureProgress", "Прогресс"),
    ("reportTemplates", "Шаблоны отчётов"),
    ("importTasks", "Задачи импорта"),
    ("certificates", "Сертификаты"),
    ("roles", "Роли (назначение add/remove)"),
    ("measureUserGroups", "Группы мероприятий (PUT отображение)"),
]


def _scenario_endpoints(slug: str) -> list[NavigatorScenarioEndpoint]:
    base = f"/api/scenarios/{slug}"
    if slug == "delete-loaded-files":
        return [
            NavigatorScenarioEndpoint(
                method="POST",
                path=f"{base}/run",
                note="Синхронно, веб СДО",
            ),
            NavigatorScenarioEndpoint(
                method="POST",
                path=f"{base}/start",
                note="Celery, прогресс SSE",
            ),
        ]
    return [
        NavigatorScenarioEndpoint(method="POST", path=f"{base}/run", note=None),
    ]


def build_navigator_catalog() -> NavigatorCatalog:
    scenarios = [
        NavigatorScenarioItem(
            slug=s["slug"],
            title=s["title"],
            description=s["description"],
            endpoints=_scenario_endpoints(s["slug"]),
        )
        for s in SCENARIOS
    ]
    mir = NavigatorMirapolisBlock(
        version="2.47",
        base_path_pattern="{base_url}/service/v2/{module}/…",
        signing=(
            "MD5 верхним регистром от строки «URL?ключи в алфавитном порядке&значения», "
            "включая appid и secretkey; в запрос уходит sign, secretkey не передаётся."
        ),
        modules=[NavigatorMirapolisModule(name=n, hint=h) for n, h in _MIRAPOLIS_MODULES],
    )
    core = [
        NavigatorCoreEndpoint(
            method="GET", path="/api/health", summary="Liveness (без проверки БД)"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/ready", summary="Readiness (PostgreSQL SELECT 1)"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/openapi.json", summary="Схема OpenAPI (JSON, корень приложения)"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/docs", summary="Swagger UI (интранет / dev)"
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/auth/login", summary="JWT для администратора"
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/branding",
            summary="Имя системы и подзаголовок для UI (публично, без JWT)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/admin/connections/reactivate-all",
            summary="Включить все отключённые подключения СДО / ЕСПП / АИХ ИТ (мягкое удаление)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/admin/settings",
            summary="Список настроек приложения (БД + фоллбэк .env, только admin)",
        ),
        NavigatorCoreEndpoint(
            method="PUT",
            path="/api/admin/settings/{key}",
            summary="Изменить настройку по ключу",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/admin/settings/{key}/reset",
            summary="Сбросить настройку (удалить из БД, использовать .env)",
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/sdo-connections", summary="Список активных подключений СДО"
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/sdo-connections",
            summary="Создать подключение",
        ),
        NavigatorCoreEndpoint(
            method="PATCH", path="/api/sdo-connections/{id}", summary="Изменить"
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/sdo-connections/{id}/test",
            summary="Проверка signed API v2",
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/scenarios/", summary="Каталог сценариев + JSON Schema форм"
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/scenarios/import-python",
            summary="Импорт Python-кода как динамического сценария (admin; проверка безопасности AST)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/scenarios/builder/compile",
            summary="Конструктор: компиляция definition_json (граф) в Python без сохранения (admin)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/recorder/sessions/{session_id}/artifact",
            summary="Артефакт записи рекордера v2 (заметки, обогащённые шаги)",
        ),
        NavigatorCoreEndpoint(
            method="PUT",
            path="/api/recorder/sessions/{session_id}/artifact",
            summary="Обновить артефакт записи рекордера v2",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/recorder/sessions/{session_id}/builder-draft",
            summary="Черновик для конструктора: код рекордера + заготовка definition_json",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/robin/import",
            summary="Импорт Robin (.itrobot / .rfs): транспиляция в Python-сценарий (admin)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/robin/import/validate",
            summary="Проверка Robin-файла без сохранения (compatibility_score)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/robin/import",
            summary="История импортов Robin",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/robin/import/{import_id}/promote",
            summary="Публикация импорта в каталог (ScenarioDefinition)",
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/files", summary="Загрузка файла (Excel/CSV для сценариев)"
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/scenario-runs",
            summary="Журнал запусков (аудит); query slug, scenario_type=api|browser",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/espp-connections",
            summary="Список подключений ЕСПП (query include_inactive)",
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/espp-connections", summary="Создать подключение ЕСПП"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/espp-connections/{id}", summary="Получить подключение ЕСПП"
        ),
        NavigatorCoreEndpoint(
            method="PATCH", path="/api/espp-connections/{id}", summary="Изменить подключение ЕСПП"
        ),
        NavigatorCoreEndpoint(
            method="DELETE",
            path="/api/espp-connections/{id}",
            summary="Отключить подключение ЕСПП (мягко: is_active=false)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/espp-connections/{id}/test",
            summary="Проверка GetChangeList (без кеша Redis)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/espp-connections/{id}/sync-doc-hello",
            summary="Импорт из hello.py на сервере API (как seed_espp_connections; query hello_py, verify_tls)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/tnk-catalog",
            summary="Каталог ТНК (фильтры: catalog_type, subprocess_name, process_contains, system_*, assignment_contains, work_kind_contains, tnk_name_contains, q)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/tnk-catalog/distinct-fields",
            summary="Уникальные значения для фильтров UI (процесс, подпроцесс, системы, группы, виды работ)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/tnk-catalog/export",
            summary="Выгрузка каталога ТНК в Excel (admin; те же query-фильтры, что у GET списка)",
        ),
        NavigatorCoreEndpoint(method="POST", path="/api/tnk-catalog", summary="Создать запись ТНК"),
        NavigatorCoreEndpoint(
            method="PATCH",
            path="/api/tnk-catalog/{id}",
            summary="Изменить запись ТНК (частично)",
        ),
        NavigatorCoreEndpoint(method="DELETE", path="/api/tnk-catalog/{id}", summary="Удалить запись ТНК"),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/tnk-catalog/bulk-delete",
            summary="Массовое удаление записей ТНК (тело: ids)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/tnk-catalog/bulk-patch",
            summary="Массовое изменение полей у выбранных записей ТНК",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/tnk-catalog/bulk-create",
            summary="Массовое добавление записей ТНК",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/tnk-catalog/import-excel",
            summary="Импорт каталога ТНК из Excel; query replace=true — удалить все строки catalog_type перед импортом",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/executors",
            summary="Список исполнителей ЕСПП (admin — все; labor_user — только свои, без пароля в ответе)",
        ),
        NavigatorCoreEndpoint(method="POST", path="/api/executors", summary="Создать исполнителя"),
        NavigatorCoreEndpoint(method="PATCH", path="/api/executors/{id}", summary="Изменить исполнителя"),
        NavigatorCoreEndpoint(method="DELETE", path="/api/executors/{id}", summary="Удалить исполнителя"),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/executors/import-excel",
            summary="Импорт исполнителей из Excel (+ привязка к User)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/executors/provision-smartlms-users",
            summary="Пользователи SmartLMS из исполнителей (логин/пароль ЕСПП, роль labor_user)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/executors/deduplicate",
            summary="Убрать дубликаты исполнителей по ФИО (оставить запись с email в логине ЕСПП)",
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/labor/changes",
            summary="Список изменений ЕСПП (GetChangeList; EsppUser/EsppPassword только из подключения, как hello.py)",
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/labor/preview", summary="План нарядов (bin-packing по ТНК)"
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/labor/calculate",
            summary="Синоним preview (расчёт плана)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/labor/execute",
            summary="Создать наряды и поставить batch в Celery (очередь default)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/labor/batches/{batch_id}/retry",
            summary="Повторно поставить в очередь обработку pending-нарядов batch (воркер Celery)",
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/labor/orders", summary="Журнал нарядов (фильтр batch_id)"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/progress/demo", summary="Демо SSE прогресса"
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/tasks/demo-progress", summary="Демо Celery + прогресс"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/navigator/catalog", summary="Этот справочник"
        ),
        NavigatorCoreEndpoint(
            method="GET", path="/api/navigator/search", summary="Поиск по справочнику (q=)"
        ),
        NavigatorCoreEndpoint(
            method="GET",
            path="/api/rag/status",
            summary="RAG: ChromaDB, нужны RAG_ENABLED и pip install [rag]",
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/rag/ingest", summary="RAG: добавить тексты (чанки)"
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/rag/ingest-pdf", summary="RAG: загрузка PDF → текст → Chroma"
        ),
        NavigatorCoreEndpoint(
            method="POST", path="/api/rag/query", summary="RAG: семантический поиск"
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/assistant/scenario-generator",
            summary="AI #2: чертёж сценария (Ollama, AI_ASSISTANTS_ENABLED)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/assistant/execution-copilot",
            summary="AI #3: разбор сбоя запуска (Ollama)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/assistant/result-analyzer",
            summary="AI #4: анализ результата запуска (Ollama)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/assistant/data-prep",
            summary="AI #5: подготовка данных / колонки (Ollama)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/assistant/troubleshooter",
            summary="AI #6: диагностика инфраструктуры (Ollama)",
        ),
        NavigatorCoreEndpoint(
            method="POST",
            path="/api/assistant/training-report-assistant",
            summary="AI #7: отчёты обучения / успеваемость (Ollama)",
        ),
    ]
    hints = [
        (
            "Подпись REST v2 реализована в SDOClient (backend); "
            "секреты подключений хранятся зашифрованно (Fernet)."
        ),
        (
            "Сценарии с веб-действиями (/lms/Do) требуют web_login и web_password "
            "в подключении."
        ),
        (
            "Фоновое удаление файлов: после POST .../start слушайте "
            "GET /api/tasks/{task_id}/stream."
        ),
        (
            "RAG: `pip install 'smartlms-backend[rag]'`, `RAG_ENABLED=true`, "
            "`CHROMA_PERSIST_DIR`, опционально `RAG_CHROMA_EMBEDDING_MODEL` + `[rag-embed]`; "
            "PDF — `pypdf`, OCR (`[rag-ocr]`, `RAG_PDF_OCR_FALLBACK`, Tesseract+poppler), "
            "`RAG_PDF_MAX_PAGES`."
        ),
        (
            "OpenAPI: JSON-схема — `python smartlms/tools/export_openapi.py -o openapi.json` "
            "из корня репозитория (venv с `pip install -e smartlms/backend`)."
        ),
        (
            "HTTP: на ответы `/api/*`, `/docs`, `/redoc`, `/openapi.json` навешиваются "
            "заголовки безопасности (`SecurityHeadersMiddleware`: nosniff, DENY frame, no-store)."
        ),
    ]
    links = {
        "project": "docs/Project.md",
        "tasktracker": "docs/tasktracker.md",
        "scripts_index": "docs/scripts/README.md",
    }
    return NavigatorCatalog(
        smartlms_version=__version__,
        mirapolis=mir,
        scenarios=scenarios,
        smartlms_api=core,
        hints=hints,
        doc_links=links,
    )


def _flatten_text_for_search(cat: NavigatorCatalog) -> list[tuple[str, str, dict[str, Any]]]:
    """Тип, текст для матчинга, объект для ответа."""
    out: list[tuple[str, str, dict[str, Any]]] = []
    for s in cat.scenarios:
        blob = f"{s.slug} {s.title} {s.description}"
        out.append(("scenario", blob, {"kind": "scenario", "slug": s.slug, "title": s.title}))
    for m in cat.mirapolis.modules:
        blob = f"{m.name} {m.hint}"
        out.append(
            (
                "mirapolis_module",
                blob,
                {"kind": "mirapolis_module", "name": m.name, "hint": m.hint},
            )
        )
    for e in cat.smartlms_api:
        blob = f"{e.method} {e.path} {e.summary}"
        out.append(("api", blob, {"kind": "smartlms_endpoint", **e.model_dump()}))
    for i, h in enumerate(cat.hints):
        out.append(("hint", h, {"kind": "hint", "index": i, "text": h}))
    return out


def search_catalog(cat: NavigatorCatalog, query: str, *, limit: int = 30) -> NavigatorSearchResult:
    q = query.strip().lower()
    if not q:
        return NavigatorSearchResult(query=query, matches=[])
    tokens = [t for t in re.split(r"\s+", q) if t]
    if not tokens:
        return NavigatorSearchResult(query=query, matches=[])

    matches: list[dict[str, Any]] = []
    for _typ, blob, obj in _flatten_text_for_search(cat):
        low = blob.lower()
        if all(t in low for t in tokens):
            matches.append(obj)
            if len(matches) >= limit:
                break
    return NavigatorSearchResult(query=query, matches=matches)
