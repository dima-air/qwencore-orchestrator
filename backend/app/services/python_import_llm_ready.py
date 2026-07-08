"""Разбор строки READY: yes|no из отчёта LLM (импорт без тяжёлых зависимостей)."""


def parse_ready_from_llm_report(report: str) -> bool | None:
    """Последняя непустая строка вида READY: yes|no; иначе None."""
    for line in reversed([ln.strip() for ln in (report or "").strip().splitlines()]):
        if not line:
            continue
        if line.upper().startswith("READY:"):
            tail = line.split(":", 1)[1].strip().lower()
            if tail.startswith("yes"):
                return True
            if tail.startswith("no"):
                return False
    return None
