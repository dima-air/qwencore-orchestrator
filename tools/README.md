# Утилиты SmartLMS (`smartlms/tools/`)

Скрипты вне пакета **`smartlms/backend`**, запуск из корня репозитория или из указанных каталогов.

| Утилита | Назначение |
|--------|------------|
| **[export_openapi.py](export_openapi.py)** | Снимок OpenAPI в JSON (`-o` или stdout); нужен venv с `pip install -e smartlms/backend` |
| **[load/smoke_load.py](load/smoke_load.py)** | Смоук нагрузки (httpx async); см. [docs/load-testing.md](../../docs/load-testing.md) |
| **[generate_frontend_package_lock.sh](generate_frontend_package_lock.sh)** | `package-lock.json` через Docker **node:20** (Linux/macOS/WSL) |
| **[generate_frontend_package_lock.ps1](generate_frontend_package_lock.ps1)** | То же из PowerShell при установленном Docker |
| **[wait-and-migrate.mjs](wait-and-migrate.mjs)** | При PostgreSQL: ждёт `127.0.0.1:5432`, затем `alembic upgrade head` в `backend/.venv` (локально: `node smartlms/tools/wait-and-migrate.mjs` из корня после `docker compose up -d db`) |
| **[mcp-robin-converter/](mcp-robin-converter/)** | MCP-сервер Cursor: парсинг Robin `.itrobot`, заготовки сценариев SmartLMS; см. [README](mcp-robin-converter/README.md) |

Подробнее о фронте и lockfile: **[../frontend/README.md](../frontend/README.md)**.

Релиз в GitHub Actions: workflow **[../../.github/workflows/smartlms-release.yml](../../.github/workflows/smartlms-release.yml)** при **`create_github_release`** прикрепляет к Release файл **`openapi-smartlms.json`** (этот скрипт) и архив **`dist`** фронтенда.
