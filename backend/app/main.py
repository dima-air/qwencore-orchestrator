"""
@file: main.py
@description: Точка входа FastAPI SmartLMS.
@created: 2026-03-23
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import OperationalError

import app.models  # noqa: F401 — регистрация ORM-таблиц для create_all (SQLite dev)
from app.api.activity import router as activity_router
from app.api.admin_connections_reactivate import router as admin_connections_reactivate_router
from app.api.admin_monitoring import router as admin_monitoring_router
from app.api.scenario_schedules import router as scenario_schedules_router
from app.api.admin_settings import router as admin_settings_router
from app.api.assistant import router as assistant_router
from app.api.auth import router as auth_router
from app.api.branding import router as branding_router
from app.api.espp_connections import router as espp_connections_router
from app.api.executors_api import router as executors_router
from app.api.files import router as files_router
from app.api.health import router as health_router
from app.api.labor import router as labor_router
from app.api.notifications import router as notifications_router
from app.api.navigator import router as navigator_router
from app.api.progress import router as progress_router
from app.api.rag import router as rag_router
from app.api.orchestrator import router as orchestrator_router
from app.api.recorder import router as recorder_router
from app.api.robin_import import router as robin_import_router
from app.api.scenario_builder import router as scenario_builder_router
from app.api.scenarios_io import router as scenarios_io_router
from app.api.sco_aihit_connections import router as sco_aihit_connections_router
from app.sco.api.router import router as sco_router
from app.api.scenario_runs import router as scenario_runs_router
from app.api.scenarios import router as scenarios_router
from app.api.sdo_connections import router as sdo_router
from app.api.tasks import router as tasks_router
from app.api.tnk_catalog import router as tnk_catalog_router
from app.api.users_mgmt import router as users_mgmt_router
from app.core.config import get_settings
from app.core.starlette_multipart import apply_starlette_multipart_limits
from app.core.security import hash_password
from app.core.version import __version__
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.db.sqlite_dev_migrate import apply_sqlite_schema_patches
from app.sco.services.db_repository import normalize_sco_week_period_labels
from app.db.sqlite_local import ensure_sqlite_parent_dir
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.models.user import User
from app.monitoring.metrics import metrics_router
from app.rate_limit import limiter
from app.services.executor_xlsx_import import import_executors_from_path
from fastapi.openapi.docs import get_swagger_ui_html

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        ensure_sqlite_parent_dir(settings.database_url)
        Base.metadata.create_all(bind=engine)
        apply_sqlite_schema_patches(engine)
    try:
        _db_sco = SessionLocal()
        try:
            _n_labels = normalize_sco_week_period_labels(_db_sco)
            if _n_labels:
                logger.info("СЦО: подписи недель приведены к ДД.ММ.ГГГГ (%s строк)", _n_labels)
        finally:
            _db_sco.close()
    except Exception as _e:
        logger.debug("СЦО: нормализация подписей недель пропущена: %s", _e)
    if settings.bootstrap_admin_login and settings.bootstrap_admin_password:
        try:
            db = SessionLocal()
            try:
                exists = db.query(User).filter(User.login == settings.bootstrap_admin_login).first()
                if not exists:
                    db.add(
                        User(
                            login=settings.bootstrap_admin_login,
                            hashed_password=hash_password(settings.bootstrap_admin_password),
                            role="admin",
                        )
                    )
                    db.commit()
            finally:
                db.close()
        except OperationalError as e:
            logger.warning(
                "Bootstrap admin пропущен: нет связи с БД (%s). "
                "Для отладки без PostgreSQL задайте DATABASE_URL=sqlite+pysqlite:///./data/smartlms_dev.sqlite3",
                e,
            )
    if settings.executors_auto_import_enabled:
        xlsx = settings.resolve_executors_import_xlsx_path()
        if xlsx is not None:
            try:
                db = SessionLocal()
                try:
                    imported, updated = import_executors_from_path(db, xlsx)
                    db.commit()
                    if imported or updated:
                        logger.info(
                            "Автоимпорт исполнителей ЕСПП: новых %s, обновлено %s (%s)",
                            imported,
                            updated,
                            xlsx,
                        )
                finally:
                    db.close()
            except Exception as e:
                logger.warning("Автоимпорт исполнителей ЕСПП не выполнен: %s", e)
    yield


def _configure_logging() -> None:
    """Настройка уровня логирования для app-модулей (STEP/STAGE видны при INFO)."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    root = logging.getLogger()
    root.setLevel(min(root.level or logging.WARNING, level))
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
            )
        )
        root.addHandler(handler)


def _cors_allow_origins() -> list[str]:
    """Список origin для CORS: app_settings.cors_origins при наличии, иначе .env."""
    s = get_settings()
    try:
        from app.db.session import SessionLocal
        from app.services.app_settings_service import get_str_setting

        db = SessionLocal()
        try:
            raw = get_str_setting(db, "cors_origins", s.cors_origins)
        finally:
            db.close()
        return [o.strip() for o in raw.split(",") if o.strip()]
    except Exception:
        return [o.strip() for o in s.cors_origins.split(",") if o.strip()]


def create_app() -> FastAPI:
    _configure_logging()
    apply_starlette_multipart_limits()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None
    )

    @app.get("/docs", include_in_schema=False)
    async def custom_swagger_ui_html():
        return get_swagger_ui_html(
            openapi_url=app.openapi_url,
            title=app.title + " - Swagger UI",
            oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
            # Используем стабильное и быстрое зеркало cdnjs
            swagger_js_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.9.0/swagger-ui-bundle.js",
            swagger_css_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.9.0/swagger-ui.css",
        )

    origins = _cors_allow_origins()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.exception_handler(OperationalError)
    async def _db_unavailable(_request, exc: OperationalError) -> JSONResponse:
        base = (
            "База данных недоступна. Для отладки без PostgreSQL: "
            "DATABASE_URL=sqlite+pysqlite:///./data/smartlms_dev.sqlite3 в smartlms/.env "
            "(путь к файлу резолвится от каталога smartlms/backend). "
            "Или поднимите PostgreSQL. Если SQLite уже используется — перезапустите API после обновления "
            "(схема подтягивается при старте); при сбоях удалите файл data/smartlms_dev.sqlite3 и войдите снова."
        )
        detail = base
        if settings.debug:
            orig = getattr(exc, "orig", None) or exc
            extra = f" Подробности (DEBUG): {orig!s}"
            detail = (base + extra)[:800]
        return JSONResponse(status_code=503, content={"detail": detail})

    #app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(health_router, prefix="/api")
    app.include_router(branding_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(activity_router, prefix="/api")
    app.include_router(users_mgmt_router, prefix="/api")
    app.include_router(admin_monitoring_router, prefix="/api")
    app.include_router(scenario_schedules_router, prefix="/api")
    app.include_router(admin_connections_reactivate_router, prefix="/api")
    app.include_router(admin_settings_router, prefix="/api")
    app.include_router(sdo_router, prefix="/api")
    app.include_router(espp_connections_router, prefix="/api")
    app.include_router(tnk_catalog_router, prefix="/api")
    app.include_router(executors_router, prefix="/api")
    app.include_router(labor_router, prefix="/api")
    app.include_router(progress_router, prefix="/api")
    app.include_router(tasks_router, prefix="/api")
    app.include_router(files_router, prefix="/api")
    app.include_router(notifications_router, prefix="/api")
    app.include_router(scenarios_router, prefix="/api")
    app.include_router(scenario_runs_router, prefix="/api")
    app.include_router(navigator_router, prefix="/api")
    app.include_router(assistant_router, prefix="/api")
    app.include_router(rag_router, prefix="/api")
    app.include_router(orchestrator_router, prefix="/api")
    app.include_router(robin_import_router, prefix="/api")
    app.include_router(recorder_router, prefix="/api")
    app.include_router(scenario_builder_router, prefix="/api")
    app.include_router(scenarios_io_router, prefix="/api")
    app.include_router(sco_aihit_connections_router, prefix="/api")
    app.include_router(sco_router, prefix="/api")
    app.include_router(metrics_router, prefix="/api")

    frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))

    # Если запуск идет из корня проекта и структура папок стандартная:
    if not os.path.exists(frontend_dist):
        # Резервный путь (если main.py лежит в корне бэкенда)
        frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "frontend", "dist"))

    # 2. Монтируем статические файлы сборки
    if os.path.exists(frontend_dist):
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
        logger.info(f"Интерфейс фронтенда (Production-сборка) успешно подключен из: {frontend_dist}")
    else:
        logger.warning(
            f"Папка собранного фронтенда не найдена по пути: {frontend_dist}. "
            f"Для работы в Production режиме запустите 'npm run build' в папке frontend. "
            f"Для разработки используйте запуск Vite dev-server на порту 5173."
        )

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)