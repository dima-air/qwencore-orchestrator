#!/usr/bin/env python3
"""
Самопроверка цепочки импорта Python по файлу Doc/УЦПК/tests.py.

Режимы:
  --mock (по умолчанию) — LLM замокан, SQLite in-memory, без сети и ключей.
  --real-llm          — реальные analyze_import / debug_import через unified_llm_chat;
                        используется БД и настройки LLM из app_settings (как у работающего API).

Запуск из каталога smartlms/backend:
  .venv/bin/python scripts/selftest_python_import_ucpk.py
  .venv/bin/python scripts/selftest_python_import_ucpk.py --real-llm
  DATABASE_URL=sqlite+pysqlite:///./dev.db .venv/bin/python scripts/selftest_python_import_ucpk.py --real-llm

Перед --real-llm: в Администрировании включите «Импорт Python — анализ через LLM» и задайте провайдера (DeepSeek и т.д.).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

# корень backend на sys.path (до импортов app.*)
_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _ucpk_tests_py() -> Path:
    return _repo_root() / "Doc" / "УЦПК" / "tests.py"


def _meta_json() -> str:
    return json.dumps(
        {
            "scenario_meta": {
                "slug": "measure-test-processor",
                "title": "УЦПК",
                "description": "tests",
                "scenario_type": "api",
            },
            "parameters_schema": {"type": "object", "properties": {}},
            "kwargs_example": {},
            "ui_meta": {"guide": {"summary": "", "prerequisites": "", "steps": "", "warnings": ""}},
            "findings": [],
        },
        ensure_ascii=False,
    )


def _rewrite_json() -> str:
    code = """
import hashlib
import httpx

async def run_measure_test_processor(body: dict, progress_fn=None) -> dict:
    _ = progress_fn
    base = (body or {}).get("base_url", "")
    sign = hashlib.md5(base.encode("utf-8")).hexdigest().upper()
    return {"ok": True, "sign": sign}
"""
    return json.dumps({"rewritten_python": code.strip()}, ensure_ascii=False)


def run_mock() -> int:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db.base import Base
    from app.models import AppSetting  # noqa: F401 — метаданные таблиц
    from app.services.app_settings_service import seed_app_settings_if_empty
    from app.services.python_import_llm import analyze_import, debug_import
    from app.services.scenario_sandbox import security_analyzer

    p = _ucpk_tests_py()
    if not p.is_file():
        print(f"FAIL: нет файла {p}", file=sys.stderr)
        return 2

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine)
    db = S()
    seed_app_settings_if_empty(db)
    row = db.get(AppSetting, "python_import.llm_enabled")
    if row:
        row.value = "true"
        db.commit()

    src = p.read_text(encoding="utf-8", errors="replace")
    print(f"[mock] Исходник: {p} ({len(src)} символов)")

    with patch(
        "app.services.python_import_llm.unified_llm_chat",
        side_effect=[_meta_json(), _rewrite_json()],
    ):
        out = analyze_import(src, filename="tests.py", db=db)

    print("[mock] analyze_import: OK")
    print(f"  slug: {out['suggested_slug']}")
    preview = out["rewritten_python_preview"]
    print(f"  preview: {len(preview)} символов, run_*: {'run_' in preview}")

    compile(preview, "<selftest>", "exec")
    sec = security_analyzer.analyze(preview)
    if not sec.is_safe:
        print("FAIL: песочница:", sec.violations)
        return 1

    with patch(
        "app.services.python_import_llm.unified_llm_chat",
        return_value="Кратко: ок.\nREADY: yes",
    ):
        dbg = debug_import(preview, {"base_url": "https://x"}, db=db)

    print("[mock] debug_import: OK")
    print(f"  ready_for_import: {dbg['ready_for_import']}")
    if not dbg["ready_for_import"]:
        print("  blockers:", dbg["ready_blockers"])
        return 1

    print("SELFTEST OK (mock)")
    return 0


def run_real_llm() -> int:
    """Реальный LLM: настройки из БД (как у uvicorn), без мока."""
    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.services.app_settings_service import get_bool_setting_db
    from app.services.python_import_llm import analyze_import, debug_import
    from app.services.scenario_sandbox import security_analyzer

    p = _ucpk_tests_py()
    if not p.is_file():
        print(f"FAIL: нет файла {p}", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        if not get_bool_setting_db(db, "python_import.llm_enabled"):
            print(
                "FAIL: python_import.llm_enabled=false в app_settings. "
                "Включите «Импорт Python — анализ через LLM» в админке.",
                file=sys.stderr,
            )
            return 3

        settings = get_settings()
        print(f"[real] DATABASE_URL: {settings.database_url.split('@')[-1] if '@' in settings.database_url else settings.database_url}")

        src = p.read_text(encoding="utf-8", errors="replace")
        print(f"[real] Исходник: {p} ({len(src)} символов)")

        print("[real] analyze_import (2 вызова LLM)…")
        out = analyze_import(src, filename="tests.py", db=db)
        print("[real] analyze_import: OK")
        print(f"  slug: {out['suggested_slug']}")
        print(f"  title: {out['suggested_title'][:80]}…" if len(out["suggested_title"]) > 80 else f"  title: {out['suggested_title']}")
        preview = out["rewritten_python_preview"]
        print(f"  preview: {len(preview)} символов")
        if out.get("llm_findings"):
            print(f"  findings ({len(out['llm_findings'])}): {out['llm_findings'][:3]}…")

        try:
            compile(preview, "<real>", "exec")
        except SyntaxError as e:
            print(f"FAIL: синтаксис превью: {e}", file=sys.stderr)
            return 1

        sec = security_analyzer.analyze(preview)
        if not sec.is_safe:
            print("FAIL: песочница:", sec.violations)
            print("Подсказка: отредактируйте превью вручную (уберите os/subprocess/…) или повторите анализ.")
            return 1

        kw = out.get("suggested_kwargs_example") or {}
        if not isinstance(kw, dict):
            kw = {}
        print("[real] debug_import…")
        dbg = debug_import(preview, kw, db=db)
        print("[real] debug_import: OK")
        print(f"  syntax_ok: {dbg['syntax_ok']}, security: {dbg['security_is_safe']}")
        print(f"  ready_for_import: {dbg['ready_for_import']}")
        if dbg.get("ready_blockers"):
            print("  blockers:", dbg["ready_blockers"])
        if not dbg["ready_for_import"]:
            return 1

        print("SELFTEST OK (real-llm)")
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Самопроверка импорта Python (УЦПК/tests.py)")
    parser.add_argument(
        "--real-llm",
        action="store_true",
        help="Вызвать настоящий LLM (настройки из БД); иначе мок без сети",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        metavar="URL",
        help="Переопределить DATABASE_URL (имеет смысл только с --real-llm; до импорта app.db.session)",
    )
    args = parser.parse_args()

    if args.database_url and not args.real_llm:
        print("Предупреждение: --database-url учитывается только вместе с --real-llm", file=sys.stderr)

    if args.real_llm and args.database_url:
        os.environ["DATABASE_URL"] = args.database_url
        from app.core.config import get_settings

        get_settings.cache_clear()
        # app.db.session ещё не импортирован — engine создастся с новым URL при первом import SessionLocal

    if args.real_llm:
        return run_real_llm()
    return run_mock()


if __name__ == "__main__":
    raise SystemExit(main())
