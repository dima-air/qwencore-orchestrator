"""
@file: date_utils.py
@description: Утилиты для работы с датами
@created: 2025-03-17
"""

from datetime import date, datetime, timedelta


def week_monday(d: date) -> date:
    """Понедельник недели, содержащей дату d."""
    return d - timedelta(days=d.weekday())


def week_sunday(d: date) -> date:
    """Воскресенье недели."""
    return week_monday(d) + timedelta(days=6)


def format_daily_metric_date(d: date) -> str:
    """Строка даты для API/дашборда (как в CSV)."""
    return d.strftime("%d.%m.%Y")


def parse_daily_metric_date(s: str, default_year: int | None = None) -> date | None:
    """
    Парсит date_str из daily_metrics / Excel.
    Поддержка: DD.MM.YYYY, YYYY-MM-DD, DD.MM (год из default_year).
    """
    if not s or not str(s).strip():
        return None
    s = str(s).strip()
    for fmt, ln in (("%d.%m.%Y", 10), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(s[:ln], fmt).date()
        except ValueError:
            continue
    if default_year:
        try:
            dt = datetime.strptime(s, "%d.%m")
            return date(default_year, dt.month, dt.day)
        except ValueError:
            pass
    return None
