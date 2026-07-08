"""
@file: csv_aggregator.py
@description: Агрегация CSV отчётов ЕСПП в метрики (логика из KPI_script_SCO.py)
@dependencies: pandas
@created: 2025-03-17
"""

import logging
from pathlib import Path

import pandas as pd

from app.sco.services.group_registry import get_enabled_groups, register_groups
from app.sco.services.settings_loader import (
    get_filter_exclude_groups,
    get_filter_sco_services,
    get_filter_sco_types,
)

logger = logging.getLogger(__name__)


def _zero_metrics(date_str: str) -> dict:
    """Метрики-нули для пустого дня."""
    return {
        "date": date_str,
        "Входной поток (всего)": 0.0,
        "Цифровые сервисы (всего)": 0.0,
        "Роботы": 0.0,
        "Чат-боты": 0.0,
        "АС ОЗ": 0.0,
        "не АС ОЗ": 0.0,
        "Цифровые сервисы АС ОЗ": 0.0,
        "Цифровые сервисы не АС ОЗ": 0.0,
        "Самостоятельность": 0.0,
    }


def aggregate_csv(path: Path) -> dict:
    """
    Парсит один CSV, агрегирует метрики за день.
    Возвращает dict, совместимый с DailyMetric (ключи для importer).
    При пустом CSV возвращает нули.
    """
    date_str = path.stem
    try:
        df = pd.read_csv(path, skiprows=2).fillna("")
    except Exception as e:
        logger.warning("Ошибка чтения %s: %s", path, e)
        return _zero_metrics(date_str)

    if df.empty:
        logger.info("Пустой CSV %s — день без обращений", path.name)
        return _zero_metrics(date_str)

    required = {"Рабочая_группа", "Обращение", "Услуга", "Шаблон_запроса", "Доля", "РПА", "АСОЗ"}
    missing = required - set(df.columns)
    if missing:
        logger.warning("CSV %s: отсутствуют колонки %s", path.name, missing)
        return _zero_metrics(date_str)

    unique_groups = df["Рабочая_группа"].dropna().astype(str).str.strip().unique().tolist()
    register_groups(unique_groups, source="csv")

    exclude_groups = get_filter_exclude_groups()
    if exclude_groups:
        for sub in exclude_groups:
            df = df[~df["Рабочая_группа"].astype(str).str.contains(sub, na=False)]

    enabled_groups = get_enabled_groups()
    if enabled_groups:
        df = df[df["Рабочая_группа"].astype(str).str.strip().isin(enabled_groups)]
    # если справочник пуст — фильтр не применяем (обратная совместимость)

    sco_services = get_filter_sco_services()
    sco_types = get_filter_sco_types()
    sco_mask = df["Услуга"].isin(sco_services) | df["Шаблон_запроса"].isin(sco_types)
    valid_obr = df.loc[sco_mask, "Обращение"].unique()
    df = df[df["Обращение"].isin(valid_obr)]

    df["Доля"] = pd.to_numeric(df["Доля"].astype(str).str.replace(",", "."), errors="coerce").fillna(0)

    sum1 = df["Доля"].sum()
    digital_mask = df["РПА"].isin(["RPA", "ЧБ", "ЧБП"])
    sum2 = df.loc[digital_mask, "Доля"].sum()

    robots = df[df["РПА"] == "RPA"]["Доля"].sum()
    chatbots = df[df["РПА"].isin(["ЧБ", "ЧБП"])]["Доля"].sum()

    df_asoz = df[df["АСОЗ"].astype(str).str.strip() == "да"]
    asoz_flow = df_asoz["Доля"].sum()
    asoz_digital = df_asoz.loc[df_asoz["РПА"].isin(["RPA", "ЧБ", "ЧБП"]), "Доля"].sum()

    df_not_asoz = df[df["АСОЗ"].astype(str).str.strip() != "да"]
    not_asoz_flow = df_not_asoz["Доля"].sum()
    not_asoz_digital = df_not_asoz.loc[df_not_asoz["РПА"].isin(["RPA", "ЧБ", "ЧБП"]), "Доля"].sum()

    df_self = df[df["Доля"] == 1]
    self_digital = df_self.loc[df_self["РПА"].isin(["RPA", "ЧБ", "ЧБП"]), "Доля"].sum()

    return {
        "date": date_str,
        "Входной поток (всего)": float(sum1),
        "Цифровые сервисы (всего)": float(sum2),
        "Роботы": float(robots),
        "Чат-боты": float(chatbots),
        "АС ОЗ": float(asoz_flow),
        "не АС ОЗ": float(not_asoz_flow),
        "Цифровые сервисы АС ОЗ": float(asoz_digital),
        "Цифровые сервисы не АС ОЗ": float(not_asoz_digital),
        "Самостоятельность": float(self_digital),
    }
