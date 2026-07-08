"""
@file: quality_csv_parser.py
@description: Парсинг CSV отчётов качества и динамики из ЕСПП
@dependencies: pandas
@created: 2025-03-17
"""

import logging
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)


def _find_col(df: pd.DataFrame, *keywords: str, exclude: set[str] | None = None) -> str | None:
    """
    Ищет колонку по ключевым словам (подстрока в названии, без учёта регистра).
    exclude — множество уже занятых колонок, чтобы одна колонка не присваивалась разным полям.
    """
    exclude = exclude or set()
    cols = [c for c in df.columns if c and str(c).strip() and c not in exclude]
    for col in cols:
        col_lower = str(col).lower()
        for kw in keywords:
            if kw.lower() in col_lower:
                return col
    return None


def _safe_val(val) -> float | int | None:
    """Преобразует значение в число или None."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    if isinstance(val, (int, float)):
        return val
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        if "." in s:
            return float(s)
        return int(float(s))
    except (ValueError, TypeError):
        return None


def parse_quality_csv(path: Path) -> dict[str, Any]:
    """
    Парсит CSV отчёта «Уровень качества и лояльности».
    Возвращает формат, совместимый с data_engine.load_report():
    {"groups": [{"group", "period", "total_plan", "total_fact", ...}], "period": str}
    """
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
    except Exception:
        try:
            df = pd.read_csv(path, encoding="cp1251")
        except Exception as e:
            logger.warning("Ошибка чтения %s: %s", path, e)
            return {"groups": [], "period": None}

    if df.empty:
        logger.info("Пустой CSV %s", path.name)
        return {"groups": [], "period": None}

    # Пропускаем пустые строки заголовки (SSRS иногда добавляет лишние)
    while len(df) > 0 and df.iloc[0].astype(str).str.strip().eq("").all():
        df = df.iloc[1:].reset_index(drop=True)
    if df.empty:
        return {"groups": [], "period": None}

    header = df.columns.tolist()
    logger.debug("CSV Quality заголовки: %s", header[:15])

    used: set[str] = set()
    col_group = _find_col(df, "рабочая группа", "рабочая_группа", "группа", exclude=used)
    if col_group:
        used.add(col_group)
    col_period = _find_col(df, "период", "дата", exclude=used)
    if col_period:
        used.add(col_period)
    col_plan = _find_col(df, "план", "пр/п", "всего обращений", exclude=used)
    if col_plan:
        used.add(col_plan)
    col_fact = _find_col(df, "факт", "всего обращений", exclude=used)
    if col_fact:
        used.add(col_fact)
    col_quality = _find_col(df, "уровень качества", "качество", exclude=used)
    if col_quality:
        used.add(col_quality)
    col_quality_pct = _find_col(df, "качество", "% плана", exclude=used)
    if col_quality_pct:
        used.add(col_quality_pct)
    col_timeliness = _find_col(df, "своевременность", exclude=used)
    if col_timeliness:
        used.add(col_timeliness)
    col_timeliness_pct = _find_col(df, "своевременность", "%", exclude=used)
    if col_timeliness_pct:
        used.add(col_timeliness_pct)
    col_operativity = _find_col(df, "оперативность", exclude=used)
    if col_operativity:
        used.add(col_operativity)
    col_operativity_pct = _find_col(df, "оперативность", "%", exclude=used)
    if col_operativity_pct:
        used.add(col_operativity_pct)
    col_independence_plan = _find_col(df, "самостоятельность", "план", exclude=used)
    if col_independence_plan:
        used.add(col_independence_plan)
    col_independence_fact = _find_col(df, "самостоятельность", "факт", exclude=used)
    if col_independence_fact:
        used.add(col_independence_fact)
    col_resolution_plan = _find_col(df, "время решения", "план", exclude=used)
    if col_resolution_plan:
        used.add(col_resolution_plan)
    col_resolution_fact = _find_col(df, "время решения", "факт", exclude=used)
    if col_resolution_fact:
        used.add(col_resolution_fact)
    col_wait_plan = _find_col(df, "время ожидания", "план", exclude=used)
    if col_wait_plan:
        used.add(col_wait_plan)
    col_wait_fact = _find_col(df, "время ожидания", "факт", exclude=used)
    # Extended (отчёт «Уровень качества» при ЗО=ЦИК)
    col_returned = _find_col(df, "возвращенных на доработку", "доработку", exclude=used)
    if col_returned:
        used.add(col_returned)
    col_complaint = _find_col(df, "жалоб", "обоснованных", exclude=used)
    if col_complaint:
        used.add(col_complaint)
    col_thanks = _find_col(df, "благодарност", exclude=used)
    if col_thanks:
        used.add(col_thanks)
    col_excellent = _find_col(df, "отличной оценкой", "отличной", exclude=used)
    if col_excellent:
        used.add(col_excellent)
    col_good = _find_col(df, "хорошей оценкой", "хорошей", exclude=used)
    if col_good:
        used.add(col_good)
    col_bad = _find_col(df, "неудовл", "неудовлетвор", exclude=used)
    if col_bad:
        used.add(col_bad)

    if not col_group:
        logger.warning("CSV %s: не найдена колонка «Рабочая группа», заголовки: %s", path.name, header)
        return {"groups": [], "period": None}

    groups = []
    period = None
    for _, row in df.iterrows():
        group_val = row.get(col_group)
        if group_val is None or (isinstance(group_val, float) and pd.isna(group_val)):
            continue
        group_str = str(group_val).strip()
        if not group_str or "рабочая" in group_str.lower() or "группа" in group_str.lower():
            continue
        if group_str.lower() in ("итог", "итого"):
            continue

        period_val = row.get(col_period) if col_period else None
        if period is None and period_val is not None:
            period = str(period_val)

        g = {
            "group": group_str,
            "period": str(period_val) if period_val is not None else None,
            "total_plan": _safe_val(row.get(col_plan)) if col_plan else None,
            "total_fact": _safe_val(row.get(col_fact)) if col_fact else None,
            "quality_fact": _safe_val(row.get(col_quality)) if col_quality else None,
            "quality_plan_pct": _safe_val(row.get(col_quality_pct)) if col_quality_pct else None,
            "timeliness_fact": _safe_val(row.get(col_timeliness)) if col_timeliness else None,
            "timeliness_plan_pct": _safe_val(row.get(col_timeliness_pct)) if col_timeliness_pct else None,
            "operativity_fact": _safe_val(row.get(col_operativity)) if col_operativity else None,
            "operativity_plan_pct": _safe_val(row.get(col_operativity_pct)) if col_operativity_pct else None,
            "independence_plan": _safe_val(row.get(col_independence_plan)) if col_independence_plan else None,
            "independence_fact": _safe_val(row.get(col_independence_fact)) if col_independence_fact else None,
            "resolution_time_plan": _safe_val(row.get(col_resolution_plan)) if col_resolution_plan else None,
            "resolution_time_fact": _safe_val(row.get(col_resolution_fact)) if col_resolution_fact else None,
            "wait_time_plan": _safe_val(row.get(col_wait_plan)) if col_wait_plan else None,
            "wait_time_fact": _safe_val(row.get(col_wait_fact)) if col_wait_fact else None,
            "returned": _safe_val(row.get(col_returned)) if col_returned else None,
            "complaint": _safe_val(row.get(col_complaint)) if col_complaint else None,
            "thanks": _safe_val(row.get(col_thanks)) if col_thanks else None,
            "excellent": _safe_val(row.get(col_excellent)) if col_excellent else None,
            "good": _safe_val(row.get(col_good)) if col_good else None,
            "bad": _safe_val(row.get(col_bad)) if col_bad else None,
        }
        groups.append(g)

    return {"groups": groups, "period": period}


def _extract_timeliness_table(path: Path) -> tuple[str, str]:
    """
    Извлекает таблицу с РГ и Своевременностью из CSV отчёта «Своевременность».
    SSRS может экспортировать несколько таблиц — ищем секцию с колонкой РГ.
    """
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = path.read_text(encoding=enc)
            break
        except Exception:
            continue
    else:
        return ("", "utf-8-sig")

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = -1
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        lower = line.lower()
        if ("рг" in lower or "рабочая" in lower) and ("своевременность" in lower or "оперативность" in lower):
            start = i
            break
    if start < 0:
        return ("", enc)

    block = [lines[start]]
    for j in range(start + 1, len(lines)):
        if not lines[j].strip():
            break
        block.append(lines[j])
    return ("\n".join(block), enc)


def parse_timeliness_csv(path: Path) -> dict[str, Any]:
    """
    Парсит CSV отчёта «Своевременность» (группы СЦО).
    Возвращает формат, совместимый с import_quality_from_data:
    {"groups": [{"group", "timeliness_fact", "operativity_fact", "total_fact", ...}], "period": str}
    """
    from io import StringIO

    table_content, enc = _extract_timeliness_table(path)
    if not table_content:
        try:
            df = pd.read_csv(path, encoding="utf-8-sig")
        except Exception:
            try:
                df = pd.read_csv(path, encoding="cp1251")
            except Exception as e:
                logger.warning("Ошибка чтения %s: %s", path, e)
                return {"groups": [], "period": None}
    else:
        try:
            df = pd.read_csv(StringIO(table_content), encoding=enc)
        except Exception:
            try:
                df = pd.read_csv(StringIO(table_content), encoding="cp1251" if enc == "utf-8-sig" else "utf-8-sig")
            except Exception as e:
                logger.warning("Ошибка чтения %s: %s", path, e)
                return {"groups": [], "period": None}

    if df.empty:
        logger.info("Пустой CSV %s", path.name)
        return {"groups": [], "period": None}

    while len(df) > 0 and df.iloc[0].astype(str).str.strip().eq("").all():
        df = df.iloc[1:].reset_index(drop=True)
    if df.empty:
        return {"groups": [], "period": None}

    header = df.columns.tolist()
    logger.debug("CSV Timeliness заголовки: %s", header[:15])

    used: set[str] = set()
    col_group = _find_col(df, "рг", "рабочая группа", "рабочая_группа", "группа", exclude=used)
    if col_group:
        used.add(col_group)
    col_timeliness = _find_col(df, "своевременность", "%", exclude=used)
    if col_timeliness:
        used.add(col_timeliness)
    col_operativity = _find_col(df, "оперативность", "%", exclude=used)
    if col_operativity:
        used.add(col_operativity)
    col_total = _find_col(df, "всего", exclude=used)
    if col_total:
        used.add(col_total)
    col_violated = _find_col(df, "с нарушением", "кс", exclude=used)

    if not col_group:
        logger.warning("CSV %s: не найдена колонка РГ/группа, заголовки: %s", path.name, header)
        return {"groups": [], "period": None}

    groups = []
    period = None
    for _, row in df.iterrows():
        group_val = row.get(col_group)
        if group_val is None or (isinstance(group_val, float) and pd.isna(group_val)):
            continue
        group_str = str(group_val).strip()
        if not group_str:
            continue

        g = {
            "group": group_str,
            "period": None,
            "total_plan": None,
            "total_fact": _safe_val(row.get(col_total)) if col_total else None,
            "quality_fact": None,
            "quality_plan_pct": None,
            "timeliness_fact": _safe_val(row.get(col_timeliness)) if col_timeliness else None,
            "timeliness_plan_pct": _safe_val(row.get(col_timeliness)) if col_timeliness else None,
            "operativity_fact": _safe_val(row.get(col_operativity)) if col_operativity else None,
            "operativity_plan_pct": _safe_val(row.get(col_operativity)) if col_operativity else None,
            "independence_plan": None,
            "independence_fact": None,
            "resolution_time_plan": None,
            "resolution_time_fact": None,
            "wait_time_plan": None,
            "wait_time_fact": None,
        }
        groups.append(g)

    return {"groups": groups, "period": period}


def _extract_rg_dashboard_table(path: Path) -> tuple[str, str]:
    """
    Извлекает таблицу «Дашборд с выбором РГ» из многотабличного CSV ЕСПП.
    Ищем блок с «Рабочая группа» и метриками качества (Жалоб, Отлично и т.д.).
    """
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = path.read_text(encoding=enc)
            break
        except Exception:
            continue
    else:
        return ("", "utf-8-sig")

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = -1
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        lower = line.lower()
        has_rg = "рабочая" in lower and "группа" in lower or "рг" in lower
        has_quality = (
            "жалоб" in lower or "отлично" in lower or "благодарност" in lower
            or "возвращено" in lower or "неуд" in lower or "хорошо" in lower
        )
        if has_rg and (has_quality or "своевременность" in lower or "всего" in lower):
            start = i
            break
    if start < 0:
        return ("", enc)

    block = [lines[start]]
    for j in range(start + 1, len(lines)):
        if not lines[j].strip():
            break
        block.append(lines[j])
    return ("\n".join(block), enc)


def parse_rg_dashboard_csv(path: Path) -> dict[str, Any]:
    """
    Парсит CSV отчёта «Дашборд с выбором РГ».
    Возвращает формат, совместимый с import_quality_from_data и import_quality_extended_from_data.
    """
    from io import StringIO

    table_content, enc = _extract_rg_dashboard_table(path)
    if not table_content:
        try:
            df = pd.read_csv(path, encoding="utf-8-sig")
        except Exception:
            try:
                df = pd.read_csv(path, encoding="cp1251")
            except Exception as e:
                logger.warning("Ошибка чтения %s: %s", path, e)
                return {"groups": [], "period": None}
    else:
        try:
            df = pd.read_csv(StringIO(table_content), encoding=enc)
        except Exception:
            try:
                df = pd.read_csv(
                    StringIO(table_content),
                    encoding="cp1251" if enc == "utf-8-sig" else "utf-8-sig",
                )
            except Exception as e:
                logger.warning("Ошибка чтения %s: %s", path, e)
                return {"groups": [], "period": None}

    if df.empty:
        logger.info("Пустой CSV %s", path.name)
        return {"groups": [], "period": None}

    while len(df) > 0 and df.iloc[0].astype(str).str.strip().eq("").all():
        df = df.iloc[1:].reset_index(drop=True)
    if df.empty:
        return {"groups": [], "period": None}

    header = df.columns.tolist()
    logger.debug("CSV RG Dashboard заголовки: %s", header[:20])

    used: set[str] = set()
    col_group = _find_col(df, "рабочая группа", "рабочая_группа", "рг", "группа", exclude=used)
    if col_group:
        used.add(col_group)
    col_complaint = _find_col(df, "жалоб", "обоснован", exclude=used)
    if col_complaint:
        used.add(col_complaint)
    col_returned = _find_col(df, "возвращено", "доработку", exclude=used)
    if col_returned:
        used.add(col_returned)
    col_bad = _find_col(df, "неуд", "неудовл", exclude=used)
    if col_bad:
        used.add(col_bad)
    col_good = _find_col(df, "хорошо", "хорошей", exclude=used)
    if col_good:
        used.add(col_good)
    col_excellent = _find_col(df, "отлично", "отличной", exclude=used)
    if col_excellent:
        used.add(col_excellent)
    col_thanks = _find_col(df, "благодарност", exclude=used)
    if col_thanks:
        used.add(col_thanks)
    col_quality_fact = _find_col(df, "факт", "качество", "кпу", exclude=used)
    if col_quality_fact:
        used.add(col_quality_fact)
    col_violated = _find_col(df, "нарушено", "наруш", exclude=used)
    if col_violated:
        used.add(col_violated)
    col_total = _find_col(df, "всего", exclude=used)
    if col_total:
        used.add(col_total)
    col_timeliness_fact = _find_col(df, "своевременность", "факт", exclude=used)
    if col_timeliness_fact:
        used.add(col_timeliness_fact)

    if not col_group:
        logger.warning(
            "CSV %s: не найдена колонка «Рабочая группа», заголовки: %s",
            path.name, header,
        )
        return {"groups": [], "period": None}

    groups = []
    period = None
    for _, row in df.iterrows():
        group_val = row.get(col_group)
        if group_val is None or (isinstance(group_val, float) and pd.isna(group_val)):
            continue
        group_str = str(group_val).strip()
        if not group_str:
            continue
        if "рабочая" in group_str.lower() or "группа" in group_str.lower():
            continue
        if group_str.lower() in ("итог", "итого"):
            continue

        g = {
            "group": group_str,
            "period": period,
            "total_plan": None,
            "total_fact": _safe_val(row.get(col_total)) if col_total else None,
            "quality_fact": _safe_val(row.get(col_quality_fact)) if col_quality_fact else None,
            "quality_plan_pct": None,
            "timeliness_fact": _safe_val(row.get(col_timeliness_fact)) if col_timeliness_fact else None,
            "timeliness_plan_pct": _safe_val(row.get(col_timeliness_fact)) if col_timeliness_fact else None,
            "operativity_fact": None,
            "operativity_plan_pct": None,
            "independence_plan": None,
            "independence_fact": None,
            "resolution_time_plan": None,
            "resolution_time_fact": None,
            "wait_time_plan": None,
            "wait_time_fact": None,
            "returned": _safe_val(row.get(col_returned)) if col_returned else None,
            "complaint": _safe_val(row.get(col_complaint)) if col_complaint else None,
            "thanks": _safe_val(row.get(col_thanks)) if col_thanks else None,
            "excellent": _safe_val(row.get(col_excellent)) if col_excellent else None,
            "good": _safe_val(row.get(col_good)) if col_good else None,
            "bad": _safe_val(row.get(col_bad)) if col_bad else None,
            "violated_ks": _safe_val(row.get(col_violated)) if col_violated else None,
        }
        groups.append(g)

    return {"groups": groups, "period": period}


def _extract_dynamics_table(path: Path) -> tuple[str, str]:
    """
    Извлекает первую таблицу с «Рабочая_группа» из многотабличного CSV ЕСПП.
    Возвращает (csv_content, encoding).
    """
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = path.read_text(encoding=enc)
            break
        except Exception:
            continue
    else:
        return ("", "utf-8-sig")

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = -1
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        lower = line.lower()
        if "рабочая_группа" in lower or ("рабочая" in lower and "группа" in lower):
            start = i
            break
    if start < 0:
        return ("", enc)

    # Берём строки до следующей пустой (конец таблицы)
    block = [lines[start]]
    for i in range(start + 1, len(lines)):
        if not lines[i].strip():
            break
        block.append(lines[i])
    return ("\n".join(block), enc)


def parse_dynamics_csv(path: Path) -> dict[str, Any]:
    """
    Парсит CSV отчёта «Динамика обращений_ОЦТС».
    SSRS может экспортировать несколько таблиц — ищем секцию с «Рабочая_группа».
    Возвращает формат, совместимый с data_engine.load_report_extended():
    {"groups": [{"group", "opened", "violated_ks", "completed", ...}], "period": str}
    """
    from io import StringIO

    table_content, enc = _extract_dynamics_table(path)
    if not table_content:
        logger.warning("CSV %s: таблица с «Рабочая_группа» не найдена", path.name)
        return {"groups": [], "period": None}
    try:
        df = pd.read_csv(StringIO(table_content), encoding=enc)
    except Exception:
        try:
            df = pd.read_csv(StringIO(table_content), encoding="cp1251" if enc == "utf-8-sig" else "utf-8-sig")
        except Exception as e:
            logger.warning("Ошибка чтения %s: %s", path, e)
            return {"groups": [], "period": None}

    if df.empty:
        logger.info("Пустой CSV %s", path.name)
        return {"groups": [], "period": None}

    while len(df) > 0 and df.iloc[0].astype(str).str.strip().eq("").all():
        df = df.iloc[1:].reset_index(drop=True)
    if df.empty:
        return {"groups": [], "period": None}

    header = df.columns.tolist()
    logger.debug("CSV Dynamics заголовки: %s", header[:15])

    col_group = _find_col(df, "рабочая группа", "рабочая_группа", "группа")
    col_period = _find_col(df, "период", "дата")
    col_opened = _find_col(df, "открыто", "opened")
    col_violated = _find_col(df, "нарушено", "кс", "violated")
    col_completed = _find_col(df, "завершено", "completed")
    col_complaint = _find_col(df, "жалобы", "complaint")
    col_returned = _find_col(df, "возвращено", "returned")
    col_bad = _find_col(df, "плохо", "bad")
    col_good = _find_col(df, "хорошо", "good")
    col_excellent = _find_col(df, "отлично", "excellent")
    col_thanks = _find_col(df, "благодарност", "thanks")
    col_timeliness = _find_col(df, "своевременность")
    col_operativity = _find_col(df, "оперативность")
    col_independence = _find_col(df, "самостоятельность")

    if not col_group:
        logger.warning("CSV %s: не найдена колонка «Рабочая группа», заголовки: %s", path.name, header)
        return {"groups": [], "period": None}

    # Агрегируем по группе (в отчёте ЕСПП — несколько строк на группу по дням)
    agg: dict[str, dict] = {}
    period = None
    for _, row in df.iterrows():
        group_val = row.get(col_group)
        if group_val is None or (isinstance(group_val, float) and pd.isna(group_val)):
            continue
        group_str = str(group_val).strip()
        if not group_str or "рабочая" in group_str.lower() or "группа" in group_str.lower():
            continue

        period_val = row.get(col_period) if col_period else None
        if period is None and period_val is not None:
            period = str(period_val)

        def _add_num(key: str, val) -> None:
            v = _safe_val(val)
            if v is not None:
                agg[group_str][key] = (agg[group_str].get(key) or 0) + v

        if group_str not in agg:
            agg[group_str] = {
                "group": group_str,
                "opened": _safe_val(row.get(col_opened)) if col_opened else None,
                "violated_ks": _safe_val(row.get(col_violated)) if col_violated else None,
                "completed": _safe_val(row.get(col_completed)) if col_completed else None,
                "complaint": _safe_val(row.get(col_complaint)) if col_complaint else None,
                "returned": _safe_val(row.get(col_returned)) if col_returned else None,
                "bad": _safe_val(row.get(col_bad)) if col_bad else None,
                "good": _safe_val(row.get(col_good)) if col_good else None,
                "excellent": _safe_val(row.get(col_excellent)) if col_excellent else None,
                "thanks": _safe_val(row.get(col_thanks)) if col_thanks else None,
                "timeliness_fact": _safe_val(row.get(col_timeliness)) if col_timeliness else None,
                "operativity_fact": _safe_val(row.get(col_operativity)) if col_operativity else None,
                "independence_fact": _safe_val(row.get(col_independence)) if col_independence else None,
            }
        else:
            _add_num("opened", row.get(col_opened) if col_opened else None)
            _add_num("violated_ks", row.get(col_violated) if col_violated else None)
            _add_num("completed", row.get(col_completed) if col_completed else None)
            _add_num("complaint", row.get(col_complaint) if col_complaint else None)
            _add_num("returned", row.get(col_returned) if col_returned else None)
            _add_num("bad", row.get(col_bad) if col_bad else None)
            _add_num("good", row.get(col_good) if col_good else None)
            _add_num("excellent", row.get(col_excellent) if col_excellent else None)
            _add_num("thanks", row.get(col_thanks) if col_thanks else None)

    groups = list(agg.values())
    return {"groups": groups, "period": period}
