"""
@file: models.py
@description: ORM-модели модуля СЦО (недели, KPI, синхронизация, подключение АИХ ИТ).
@dependencies: sqlalchemy, app.db.base
@created: 2026-03-25
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ScoAihitConnection(Base):
    """Подключение к серверу отчётов АИХ ИТ (NTLM, SSRS)."""

    __tablename__ = "sco_aihit_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    username: Mapped[str] = mapped_column(String(256), nullable=False)
    password_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verify_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ScoWeekPeriod(Base):
    __tablename__ = "sco_week_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    label: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    quality_kpis: Mapped[list[ScoQualityKpi]] = relationship(
        back_populates="week", cascade="all, delete-orphan"
    )
    quality_extended: Mapped[list[ScoQualityExtended]] = relationship(
        back_populates="week", cascade="all, delete-orphan"
    )
    daily_metrics: Mapped[list[ScoDailyMetric]] = relationship(
        back_populates="week", cascade="all, delete-orphan"
    )
    weekly_summaries: Mapped[list[ScoWeeklySummary]] = relationship(
        back_populates="week", cascade="all, delete-orphan"
    )


class ScoQualityKpi(Base):
    __tablename__ = "sco_quality_kpi"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_id: Mapped[int] = mapped_column(
        ForeignKey("sco_week_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_name: Mapped[str] = mapped_column(String(256), nullable=False)

    total_plan: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_plan_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    timeliness_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    timeliness_plan_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    operativity_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    operativity_plan_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    independence_plan: Mapped[float | None] = mapped_column(Float, nullable=True)
    independence_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_time_plan: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_time_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    wait_time_plan: Mapped[float | None] = mapped_column(Float, nullable=True)
    wait_time_fact: Mapped[float | None] = mapped_column(Float, nullable=True)

    week: Mapped[ScoWeekPeriod] = relationship(back_populates="quality_kpis")


class ScoQualityExtended(Base):
    __tablename__ = "sco_quality_extended"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_id: Mapped[int] = mapped_column(
        ForeignKey("sco_week_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_name: Mapped[str] = mapped_column(String(256), nullable=False)

    opened: Mapped[int | None] = mapped_column(Integer, nullable=True)
    violated_ks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    complaint: Mapped[int | None] = mapped_column(Integer, nullable=True)
    returned: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bad: Mapped[int | None] = mapped_column(Integer, nullable=True)
    good: Mapped[int | None] = mapped_column(Integer, nullable=True)
    excellent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thanks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timeliness_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    operativity_fact: Mapped[float | None] = mapped_column(Float, nullable=True)
    independence_fact: Mapped[float | None] = mapped_column(Float, nullable=True)

    week: Mapped[ScoWeekPeriod] = relationship(back_populates="quality_extended")


class ScoDailyMetric(Base):
    __tablename__ = "sco_daily_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_id: Mapped[int] = mapped_column(
        ForeignKey("sco_week_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date_str: Mapped[str] = mapped_column(String(32), nullable=False)

    input_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    digital_services: Mapped[float | None] = mapped_column(Float, nullable=True)
    robots: Mapped[float | None] = mapped_column(Float, nullable=True)
    chatbots: Mapped[float | None] = mapped_column(Float, nullable=True)
    asoz: Mapped[float | None] = mapped_column(Float, nullable=True)
    not_asoz: Mapped[float | None] = mapped_column(Float, nullable=True)
    asoz_digital: Mapped[float | None] = mapped_column(Float, nullable=True)
    not_asoz_digital: Mapped[float | None] = mapped_column(Float, nullable=True)
    self_resolved: Mapped[float | None] = mapped_column(Float, nullable=True)

    week: Mapped[ScoWeekPeriod] = relationship(back_populates="daily_metrics")


class ScoWeeklySummary(Base):
    __tablename__ = "sco_weekly_summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_id: Mapped[int] = mapped_column(
        ForeignKey("sco_week_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)

    week: Mapped[ScoWeekPeriod] = relationship(back_populates="weekly_summaries")


class ScoGroupRegistry(Base):
    __tablename__ = "sco_group_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[int] = mapped_column(Integer, default=1)
    is_new: Mapped[int] = mapped_column(Integer, default=1)
    first_seen_at: Mapped[str] = mapped_column(String(64), nullable=False)


class ScoSyncJob(Base):
    __tablename__ = "sco_sync_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[str] = mapped_column(String(64), nullable=False)
    finished_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_days: Mapped[int] = mapped_column(Integer, default=0)
    processed_days: Mapped[int] = mapped_column(Integer, default=0)
    days_loaded: Mapped[int] = mapped_column(Integer, default=0)
    days_skipped: Mapped[int] = mapped_column(Integer, default=0)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    success: Mapped[int] = mapped_column(Integer, default=0)
    errors_json: Mapped[str] = mapped_column(Text, default="[]")
    failed_dates_json: Mapped[str] = mapped_column(Text, default="[]")
    retry_of_job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    phase: Mapped[str] = mapped_column(String(32), default="download")
    start_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    updated_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    job_type: Mapped[str] = mapped_column(String(16), default="csv")


class ScoLlmProvider(Base):
    __tablename__ = "sco_llm_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    api_base: Mapped[str] = mapped_column(String(512), nullable=False)
    api_key_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    temperature: Mapped[float] = mapped_column(Float, default=0.3)
    max_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class ScoPromptTemplate(Base):
    __tablename__ = "sco_prompt_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)
