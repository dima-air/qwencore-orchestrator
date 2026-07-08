# SmartLMS backend

Пакет FastAPI: `uvicorn app.main:app --reload` из каталога `smartlms/backend` (переменные окружения — см. `../.env.example`). На Linux с **PEP 668** используйте venv: `python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"`.

**Celery (фоновые задачи, наряды ЕСПП):** команда **`celery`** не из `apt`, а из venv. Из каталога **`smartlms/backend`**:  
`.venv/bin/celery -A app.celery_app:celery_app worker -l INFO -Q default,celery`  
(нужен Redis и переменные **`CELERY_BROKER_URL`** / **`CELERY_RESULT_BACKEND`** в `../.env`, как в **docker-compose**). Либо активируйте venv: `source .venv/bin/activate`, затем тот же вызов без префикса `.venv/bin/`.

**Линтер и тесты:** **`ruff check app tests`**, **`pytest tests/`** (как в **`.github/workflows/smartlms-backend.yml`**). В **`pyproject.toml`** отключено **E501** для длинных русских строк (промпты, описания сценариев).

Фронтенд (**Vue 3**): каталог **`../frontend`** — см. **[../frontend/README.md](../frontend/README.md)**; команды **`npm install`** / **`npm ci`**, **`npm run dev`**, **`npm run typecheck`**, **`npm run lint`**, **`npm run build`**. Lockfile без локального Node: **`../tools/generate_frontend_package_lock.sh`** (Docker).

### OpenAPI

- На запущенном API: **`GET /openapi.json`**, UI **`/docs`**.
- Снимок в файл из корня репозитория (venv с `pip install -e smartlms/backend`):  
  **`python smartlms/tools/export_openapi.py -o openapi-smartlms.json`** (оглавление утилит: **[../tools/README.md](../tools/README.md)**)

**Тестовые пользователи:** после миграций, из каталога **`smartlms/backend`**: **`python scripts/seed_test_users.py`**. Пароли и логины задаются переменными **`TEST_SEED_*`** (см. **`../.env.example`**). Учётка **viewer** (роль `user`) подходит для проверки RBAC; **operator** — второй администратор.

**Живость API:** **`GET /api/health`** — liveness (без БД); **`GET /api/ready`** — readiness (запрос `SELECT 1` к PostgreSQL, при сбое **503**).

**Заголовки безопасности:** ко всем ответам **`/api/*`**, **`/docs`**, **`/redoc`**, **`/openapi.json`** добавляются **`X-Content-Type-Options: nosniff`**, **`X-Frame-Options: DENY`**, **`Referrer-Policy`**, **`Permissions-Policy`**, для перечисленных путей — **`Cache-Control: no-store`** (см. **`app/middleware/security_headers.py`**).

Подключения СДО: **`POST /api/sdo-connections/{id}/test`** — подписанный **GET** `lms/service/v2/persons` (проверка appid/secret); **`POST /api/sdo-connections/{id}/set-default`** — назначить подключение по умолчанию.

**`DELETE /api/sdo-connections/{id}`** — мягкое отключение (**`is_active=false`**), строка в БД сохраняется. Список: **`GET /api/sdo-connections?include_inactive=true`** — показать отключённые.

При дублирующем **имени** подключения (**`POST` / `PATCH`**) ответ **409** и текст «Подключение с таким именем уже существует».

Версионирование: в `[tool.semantic_release]` заданы `version_toml` и `version_variables`; после [Conventional Commits](https://www.conventionalcommits.org/) можно выполнить `semantic-release version` из этого каталога (пакет в optional-deps `dev`). Подробнее: [docs/release-versioning.md](../../docs/release-versioning.md). Опционально ручной bump тега в GitHub: **[.github/workflows/smartlms-release.yml](../../.github/workflows/smartlms-release.yml)** (`workflow_dispatch`, при необходимости **`create_github_release`** — Release с OpenAPI и архивом **`dist`** фронтенда).

### RAG (ChromaDB, Sprint 3)

- Установка: **`uv pip install -e ".[rag]"`** (или **`pip install ".[rag]"`**) из каталога `smartlms/backend`.
- Окружение: **`RAG_ENABLED=true`**, опционально **`CHROMA_PERSIST_DIR`** (по умолчанию `data/chroma`).
- Прод-эмбеддинги: **`RAG_CHROMA_EMBEDDING_MODEL`** (например `all-MiniLM-L6-v2`) и **`pip install ".[rag, rag-embed]"`**. Смена модели после индексации требует **нового `CHROMA_PERSIST_DIR`** или очистки каталога persist (иначе несовпадение размерности векторов).
- API (admin JWT): **`GET /api/rag/status`**, **`POST /api/rag/ingest`**, **`POST /api/rag/ingest-pdf`** (multipart: `file` + опционально `document_id`), **`POST /api/rag/query`**.
- PDF: сначала **`pypdf`** (текстовый слой), до **`RAG_PDF_MAX_PAGES`** страниц. Скан без текста: **`RAG_PDF_OCR_FALLBACK=true`**, **`pip install ".[rag-ocr]"`**, в ОС — **[Tesseract](https://github.com/tesseract-ocr/tesseract)** и **poppler** (Ubuntu: `apt install tesseract-ocr tesseract-ocr-rus poppler-utils`). Ответ **`ingest-pdf`** содержит **`extraction_method`**: `pypdf` | `ocr`.
- В Docker по умолчанию extra **не** ставится — образ остаётся лёгким; для RAG пересоберите образ с установкой **`.[rag]`** или ставьте пакет вручную в контейнере.

### Нагрузочный смоук (Sprint 6)

Из venv с установленным пакетом (есть **httpx**):  
`python ../tools/load/smoke_load.py --base-url http://127.0.0.1:8000 --path /api/health --workers 20 --duration 10`  
Подробнее: [docs/load-testing.md](../../docs/load-testing.md).
