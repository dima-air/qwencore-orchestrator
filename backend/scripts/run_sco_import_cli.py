#!/usr/bin/env python3
"""Одноразовый запуск импорта Excel СЦО (как POST /api/sco/import).

Запуск (уже находясь в каталоге smartlms/backend):
  PYTHONPATH=. .venv/bin/python scripts/run_sco_import_cli.py

Из корня репозитория:
  cd smartlms/backend && PYTHONPATH=. .venv/bin/python scripts/run_sco_import_cli.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.sco.services.importer import extract_week_start_from_filename, run_import, scan_and_collect_files  # noqa: E402
from app.sco.utils.excel_parser import detect_file_type  # noqa: E402

_ALLOWED = frozenset({"report", "report_extended", "weekly", "annual"})


def _resolved_data_dir() -> Path:
    p = Path(get_settings().sco_data_dir)
    if not p.is_absolute():
        p = (_BACKEND / p).resolve()
    return p


def _diagnose_files(data_dir: Path) -> list[dict[str, str | None]]:
    rows: list[dict[str, str | None]] = []
    for f in sorted(data_dir.glob("*.xlsx")):
        if f.name.startswith("~"):
            continue
        ftype = detect_file_type(f.name)
        wk = None if ftype == "annual" else extract_week_start_from_filename(f.name)
        problems: list[str] = []
        if ftype not in _ALLOWED:
            problems.append(
                "имя не по шаблону: Качество…xlsx, Количество…xlsx, ЦС СЦО…xlsx, "
                "Отчёт…год…xlsx (см. excel_parser.detect_file_type)"
            )
        elif ftype != "annual" and wk is None:
            problems.append("в имени нет даты недели (DDMMYYYY, YYYY-MM-DD или диапазон как в ЦС СЦО)")
        rows.append(
            {
                "file": f.name,
                "detected_type": ftype,
                "week_start": wk.isoformat() if wk else None,
                "problem": "; ".join(problems) if problems else None,
            }
        )
    return rows


def main() -> None:
    data_dir = _resolved_data_dir()
    scanned = scan_and_collect_files()
    diag = _diagnose_files(data_dir)
    r = run_import(skip_itogo=True)
    out = _BACKEND / "sco_import_last_run.json"
    payload = {
        "count": len(r),
        "items": r,
        "data_dir": str(data_dir),
        "files_in_scan": len(scanned),
        "diagnostics": diag,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Импортировано записей (недель/годовых блоков): {len(r)}")
    print(f"Каталог входных Excel (SCO_DATA_DIR): {data_dir}")
    xlsx = [f for f in data_dir.glob("*.xlsx") if not f.name.startswith("~")]
    print(f"Всего .xlsx: {len(xlsx)}; в очереди импорта (распознанный тип + дата/годовой): {len(scanned)}")
    if diag:
        print("По файлам:")
        for row in diag:
            extra = f" — {row['problem']}" if row.get("problem") else ""
            print(
                f"  • {row['file']}: type={row['detected_type']}, "
                f"week_start={row.get('week_start')}{extra}"
            )
    print(f"JSON-отчёт: {out}")
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
