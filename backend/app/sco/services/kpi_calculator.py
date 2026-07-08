"""
@file: kpi_calculator.py
@description: Расчёт KPI и отклонений от плана (модуль СЦО).
@dependencies: sqlalchemy, app.models.app_setting, app.sco.constants
@created: 2026-03-25
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.app_setting import AppSetting
from app.sco.services.settings_loader import SCO_SETTING_PREFIX

PLAN_QUALITY = 0.98
PLAN_TIMELINESS = 0.97
PLAN_OPERATIVITY = 0.90

KPI_DEFAULTS = {
    "plan_quality": "0.98",
    "plan_timeliness": "0.97",
    "plan_operativity": "0.90",
    "threshold_warning_pct": "0.95",
    "threshold_critical_pct": "0.95",
}


def get_kpi_plans() -> dict[str, float]:
    keys = [
        "plan_quality",
        "plan_timeliness",
        "plan_operativity",
        "threshold_warning_pct",
        "threshold_critical_pct",
    ]
    fallback = {
        "plan_quality": PLAN_QUALITY,
        "plan_timeliness": PLAN_TIMELINESS,
        "plan_operativity": PLAN_OPERATIVITY,
        "threshold_warning_pct": 0.95,
        "threshold_critical_pct": 0.95,
    }
    out: dict[str, float] = {}
    db_keys = [f"{SCO_SETTING_PREFIX}{k}" for k in keys]
    with SessionLocal() as session:
        rows = session.execute(select(AppSetting).where(AppSetting.key.in_(db_keys))).scalars().all()
        short: dict[str, str] = {}
        for r in rows:
            if r.key.startswith(SCO_SETTING_PREFIX):
                short[r.key[len(SCO_SETTING_PREFIX) :]] = r.value
    for k in keys:
        val = short.get(k) or KPI_DEFAULTS.get(k, "")
        try:
            out[k] = float(val)
        except (TypeError, ValueError):
            out[k] = fallback[k]
    return out


def calc_deviation_status(
    plan: float | None,
    fact: float | None,
    higher_is_better: bool = True,
    threshold_warning: float = 0.95,
    threshold_critical: float = 0.95,
) -> str:
    if plan is None or fact is None:
        return "unknown"
    try:
        plan_f = float(plan)
        fact_f = float(fact)
    except (TypeError, ValueError):
        return "unknown"

    if plan_f == 0:
        return "ok"

    if higher_is_better:
        pct = fact_f / plan_f if plan_f else 0
        if pct >= 1:
            return "ok"
        if pct >= threshold_warning:
            return "warning"
        return "critical"
    pct = fact_f / plan_f if plan_f else 0
    if pct <= 1:
        return "ok"
    if pct <= 1.05:
        return "warning"
    return "critical"


def compute_overview(quality: dict, weekly: dict) -> dict[str, Any]:
    total_flow = 0.0
    automation_pct = 0.0
    quality_level = 0.0
    resolution_times: list[float] = []

    w = weekly.get("weekly", {}) or {}
    pct_vals: dict[str, float] = {}
    if isinstance(w, dict):
        total_flow = w.get("Входной поток (всего)", 0) or 0
        pct = w.get("Процент цифровых сервисов", 0) or 0
        automation_pct = float(pct) * 100 if isinstance(pct, (int, float)) else 0
        for key, out_key in [
            ("Процент цифровых сервисов", "digital_pct"),
            ("Процент роботов", "robots_pct"),
            ("Процент чат-ботов", "chatbots_pct"),
            ("Процент АС ОЗ", "asoz_pct"),
            ("Процент не АС ОЗ", "not_asoz_pct"),
            ("Процент самостоятельности", "self_pct"),
        ]:
            v = w.get(key)
            if v is not None:
                pct_vals[out_key] = float(v) * 100

    groups = quality.get("groups", [])
    if groups:
        quality_vals = [g.get("quality_fact") for g in groups if g.get("quality_fact") is not None]
        if quality_vals:
            quality_level = sum(float(v) for v in quality_vals) / len(quality_vals) * 100
        for g in groups:
            rt = g.get("resolution_time_fact")
            if rt is not None:
                try:
                    resolution_times.append(float(rt))
                except (TypeError, ValueError):
                    pass

    avg_resolution = sum(resolution_times) / len(resolution_times) if resolution_times else 0

    result: dict[str, Any] = {
        "total_flow": total_flow,
        "automation_pct": round(automation_pct, 2),
        "avg_resolution_time_hours": round(avg_resolution, 2),
        "quality_level_pct": round(quality_level, 2),
    }
    for k, v in pct_vals.items():
        result[k] = round(v, 2)
    return result


def enrich_quality_data(groups: list[dict]) -> list[dict]:
    plans = get_kpi_plans()
    plan_q = plans.get("plan_quality", PLAN_QUALITY)
    plan_t = plans.get("plan_timeliness", PLAN_TIMELINESS)
    plan_o = plans.get("plan_operativity", PLAN_OPERATIVITY)
    th_w = plans.get("threshold_warning_pct", 0.95)
    th_c = plans.get("threshold_critical_pct", 0.95)
    result = []
    for g in groups:
        row = dict(g)
        row["quality_status"] = calc_deviation_status(plan_q, g.get("quality_fact"), True, th_w, th_c)
        row["timeliness_status"] = calc_deviation_status(plan_t, g.get("timeliness_fact"), True, th_w, th_c)
        row["operativity_status"] = calc_deviation_status(plan_o, g.get("operativity_fact"), True, th_w, th_c)
        row["independence_status"] = calc_deviation_status(
            g.get("independence_plan"), g.get("independence_fact"), True, th_w, th_c
        )
        row["resolution_status"] = calc_deviation_status(
            g.get("resolution_time_plan"), g.get("resolution_time_fact"), False, th_w, th_c
        )
        result.append(row)
    return result
