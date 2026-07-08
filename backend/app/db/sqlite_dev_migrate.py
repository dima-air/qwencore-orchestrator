"""
@file: sqlite_dev_migrate.py
@description: Для файлового SQLite без Alembic: добавить недостающие колонки/таблицы после create_all.
@dependencies: sqlalchemy
@created: 2026-03-24
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.models.app_setting import AppSetting
from app.models.espp_change_cache import EsppChangeCache
from app.models.espp_connection import EsppConnection
from app.models.executor import Executor
from app.models.labor_order import LaborOrder
from app.models.tnk_catalog_entry import TnkCatalogEntry
from app.models.user_visit_session import UserVisitSession

logger = logging.getLogger(__name__)


def _decrypt_executor_blob(blob: bytes | memoryview | None) -> str:
    if blob is None:
        return ""
    raw = bytes(blob) if isinstance(blob, memoryview) else blob
    if not raw:
        return ""
    try:
        from app.services.encryption import decrypt_secret

        return decrypt_secret(raw)
    except Exception:
        return ""


def _sqlite_migrate_executors_plain(engine: Engine) -> None:
    """Старые dev-БД: espp_login_enc → espp_login (открытый текст)."""
    insp = inspect(engine)
    if "executors" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("executors")}
    if "espp_login" in cols:
        return
    if "espp_login_enc" not in cols:
        return
    logger.info("SQLite dev: executors — перенос логина/пароля из Fernet в открытый вид")
    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE executors ADD COLUMN espp_login VARCHAR(256) NOT NULL DEFAULT ''")
        )
        conn.execute(
            text("ALTER TABLE executors ADD COLUMN espp_password VARCHAR(512) NOT NULL DEFAULT ''")
        )
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, espp_login_enc, espp_password_enc FROM executors")
        ).fetchall()
    with engine.begin() as conn:
        for rid, le, pe in rows:
            conn.execute(
                text("UPDATE executors SET espp_login = :l, espp_password = :p WHERE id = :i"),
                {"l": _decrypt_executor_blob(le), "p": _decrypt_executor_blob(pe), "i": rid},
            )
    with engine.begin() as conn:
        try:
            conn.execute(text("ALTER TABLE executors DROP COLUMN espp_login_enc"))
            conn.execute(text("ALTER TABLE executors DROP COLUMN espp_password_enc"))
        except Exception as ex:
            logger.warning(
                "SQLite dev: не удалось DROP COLUMN espp_login_enc (нужен SQLite 3.35+): %s",
                ex,
            )


_USER_EXTRA_COLS: tuple[tuple[str, str], ...] = (
    ("full_name", "VARCHAR(255)"),
    ("email", "VARCHAR(255)"),
    ("position", "VARCHAR(255)"),
    ("organization_name", "VARCHAR(512)"),
)


def apply_sqlite_schema_patches(engine: Engine) -> None:
    """
    create_all не добавляет колонки в существующие таблицы.
    Для dev-файла smartlms_dev.sqlite3 после обновления кода — идемпотентно догоняем схему.
    """
    url = str(engine.url)
    if not url.startswith("sqlite"):
        return
    if ":memory:" in url:
        return

    insp = inspect(engine)
    tables = set(insp.get_table_names())

    if "executors" in tables:
        _sqlite_migrate_executors_plain(engine)
        ex_cols = {c["name"] for c in insp.get_columns("executors")}
        with engine.begin() as conn:
            if "source_personnel_id" not in ex_cols:
                logger.info("SQLite dev: executors ADD COLUMN source_personnel_id")
                conn.execute(
                    text("ALTER TABLE executors ADD COLUMN source_personnel_id VARCHAR(128)")
                )
            if "gender" not in ex_cols:
                logger.info("SQLite dev: executors ADD COLUMN gender")
                conn.execute(text("ALTER TABLE executors ADD COLUMN gender VARCHAR(8)"))
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_executors_source_personnel_id "
                    "ON executors (source_personnel_id)"
                )
            )

    if "users" in tables:
        cols = {c["name"] for c in insp.get_columns("users")}
        with engine.begin() as conn:
            for col, sql_type in _USER_EXTRA_COLS:
                if col not in cols:
                    logger.info("SQLite dev: ALTER TABLE users ADD COLUMN %s", col)
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col} {sql_type}"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)"))

    if "user_visit_sessions" not in tables:
        logger.info("SQLite dev: создаём таблицу user_visit_sessions")
        UserVisitSession.__table__.create(bind=engine, checkfirst=True)

    if "scenario_runs" in tables:
        cols_sr = {c["name"] for c in insp.get_columns("scenario_runs")}
        if "scenario_type" not in cols_sr:
            logger.info("SQLite dev: ALTER TABLE scenario_runs ADD COLUMN scenario_type")
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE scenario_runs ADD COLUMN scenario_type VARCHAR(16) "
                        "NOT NULL DEFAULT 'api'"
                    )
                )
        if "scenario_schedule_id" not in cols_sr:
            logger.info("SQLite dev: ALTER TABLE scenario_runs ADD COLUMN scenario_schedule_id")
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE scenario_runs ADD COLUMN scenario_schedule_id VARCHAR(36)")
                )
        if "connections_used" not in cols_sr:
            logger.info("SQLite dev: ALTER TABLE scenario_runs ADD COLUMN connections_used")
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE scenario_runs ADD COLUMN connections_used JSON"))
        if "artifacts" not in cols_sr:
            logger.info("SQLite dev: ALTER TABLE scenario_runs ADD COLUMN artifacts")
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE scenario_runs ADD COLUMN artifacts JSON"))

    from app.models.orchestrator_idempotency import OrchestratorIdempotency
    from app.models.orchestrator_run import OrchestratorRun
    from app.models.recording_session import RecordingSession
    from app.models.notification_read import NotificationRead, NotificationReadCursor
    from app.models.robin_import import RobinImport
    from app.models.scenario_definition import ScenarioDefinition
    from app.models.scenario_schedule import ScenarioSchedule

    for tbl, label in (
        (EsppConnection.__table__, "espp_connections"),
        (EsppChangeCache.__table__, "espp_change_cache"),
        (TnkCatalogEntry.__table__, "tnk_catalog_entries"),
        (Executor.__table__, "executors"),
        (LaborOrder.__table__, "labor_orders"),
        (AppSetting.__table__, "app_settings"),
        (ScenarioDefinition.__table__, "scenario_definitions"),
        (ScenarioSchedule.__table__, "scenario_schedules"),
        (OrchestratorRun.__table__, "orchestrator_runs"),
        (OrchestratorIdempotency.__table__, "orchestrator_idempotency_keys"),
        (RobinImport.__table__, "robin_imports"),
        (RecordingSession.__table__, "recording_sessions"),
        (NotificationRead.__table__, "notification_reads"),
        (NotificationReadCursor.__table__, "notification_read_cursors"),
    ):
        if label not in tables:
            logger.info("SQLite dev: создаём таблицу %s", label)
            tbl.create(bind=engine, checkfirst=True)

    if "scenario_definitions" in inspect(engine).get_table_names():
        insp_sd = inspect(engine)
        cols_sd = {c["name"] for c in insp_sd.get_columns("scenario_definitions")}
        with engine.begin() as conn:
            for col, sql in (
                ("execution_config", "JSON"),
                ("connection_requirements", "JSON"),
                ("security_policy", "JSON"),
                ("compatibility_spec", "JSON"),
                ("artifacts_spec", "JSON"),
            ):
                if col not in cols_sd:
                    logger.info("SQLite dev: scenario_definitions ADD COLUMN %s", col)
                    conn.execute(text(f"ALTER TABLE scenario_definitions ADD COLUMN {col} {sql}"))

    if "recording_sessions" in inspect(engine).get_table_names():
        insp_rs = inspect(engine)
        cols_rs = {c["name"] for c in insp_rs.get_columns("recording_sessions")}
        with engine.begin() as conn:
            if "screenshots" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD screenshots")
                conn.execute(text("ALTER TABLE recording_sessions ADD COLUMN screenshots JSON"))
            if "total_steps" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD total_steps")
                conn.execute(
                    text("ALTER TABLE recording_sessions ADD COLUMN total_steps INTEGER NOT NULL DEFAULT 0")
                )
            if "error_message" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD error_message")
                conn.execute(text("ALTER TABLE recording_sessions ADD COLUMN error_message TEXT"))
            if "browser_pid" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD browser_pid")
                conn.execute(text("ALTER TABLE recording_sessions ADD COLUMN browser_pid INTEGER"))
            if "saved_scenario_slug" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD saved_scenario_slug")
                conn.execute(
                    text("ALTER TABLE recording_sessions ADD COLUMN saved_scenario_slug VARCHAR(100)")
                )
            if "saved_scenario_title" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD saved_scenario_title")
                conn.execute(
                    text("ALTER TABLE recording_sessions ADD COLUMN saved_scenario_title VARCHAR(255)")
                )
            if "recording_artifact" not in cols_rs:
                logger.info("SQLite dev: ALTER TABLE recording_sessions ADD recording_artifact JSON")
                conn.execute(text("ALTER TABLE recording_sessions ADD COLUMN recording_artifact JSON"))

    if "app_settings" in set(inspect(engine).get_table_names()):
        from sqlalchemy.orm import sessionmaker

        from app.services.app_settings_service import seed_app_settings_if_empty

        mk = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        sess = mk()
        try:
            inserted = seed_app_settings_if_empty(sess)
            if inserted:
                logger.info("SQLite dev: заполнено app_settings (%s строк)", inserted)
        finally:
            sess.close()

    # Модуль СЦО: create_all не добавляет новые таблицы в существующий файл SQLite.
    from app.sco.models import (
        ScoAihitConnection,
        ScoDailyMetric,
        ScoGroupRegistry,
        ScoLlmProvider,
        ScoPromptTemplate,
        ScoQualityExtended,
        ScoQualityKpi,
        ScoSyncJob,
        ScoWeeklySummary,
        ScoWeekPeriod,
    )

    insp = inspect(engine)
    sco_tables = set(insp.get_table_names())
    for tbl, label in (
        (ScoAihitConnection.__table__, "sco_aihit_connections"),
        (ScoWeekPeriod.__table__, "sco_week_periods"),
        (ScoQualityKpi.__table__, "sco_quality_kpi"),
        (ScoQualityExtended.__table__, "sco_quality_extended"),
        (ScoDailyMetric.__table__, "sco_daily_metrics"),
        (ScoWeeklySummary.__table__, "sco_weekly_summaries"),
        (ScoGroupRegistry.__table__, "sco_group_registry"),
        (ScoSyncJob.__table__, "sco_sync_jobs"),
        (ScoLlmProvider.__table__, "sco_llm_providers"),
        (ScoPromptTemplate.__table__, "sco_prompt_templates"),
    ):
        if label not in sco_tables:
            logger.info("SQLite dev: создаём таблицу %s", label)
            tbl.create(bind=engine, checkfirst=True)
            sco_tables.add(label)
