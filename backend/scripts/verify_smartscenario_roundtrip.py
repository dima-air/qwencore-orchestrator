#!/usr/bin/env python3
"""
Проверка цикла экспорт → импорт .smartscenario.

По умолчанию: для каждого slug из SCENARIOS — экспорт в форматах 1.1 / 2.0 / 3.0 и
import_from_bytes(..., dry_run=True, overwrite=True) с полной валидацией (песочница).

Опционально --scan-all-py: AST-обход всех *.py под app/scenarios/ (диагностика).

Запуск из каталога smartlms/backend:
  .venv/bin/python scripts/verify_smartscenario_roundtrip.py
  .venv/bin/python scripts/verify_smartscenario_roundtrip.py --slug install-courses-simple
  .venv/bin/python scripts/verify_smartscenario_roundtrip.py --scan-all-py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


def _scan_scenario_sources() -> list[Path]:
    root = _BACKEND / "app" / "scenarios"
    return sorted(p for p in root.rglob("*.py") if p.is_file())


def _run_ast_scan() -> int:
    from app.services.scenario_sandbox import security_analyzer

    errors = 0
    for path in _scan_scenario_sources():
        text = path.read_text(encoding="utf-8", errors="replace")
        rep = security_analyzer.analyze(text)
        if not rep.is_safe:
            rel = path.relative_to(_BACKEND)
            print(f"FAIL {rel}: {rep.violations}", file=sys.stderr)
            errors += 1
    if errors:
        print(f"AST scan: {errors} file(s) failed", file=sys.stderr)
    else:
        n = len(_scan_scenario_sources())
        print(f"AST scan: OK ({n} files under app/scenarios/)")
    return errors


def _run_db_roundtrip(*, slug_filter: str | None) -> int:
    from app.db.session import SessionLocal
    from app.scenarios import registry as reg
    from app.services.scenario_io import ScenarioExporter, ScenarioImporter

    formats = ("1.1", "2.0", "3.0")
    exp = ScenarioExporter()
    imp = ScenarioImporter()
    errors = 0

    db = SessionLocal()
    try:
        slugs = [s["slug"] for s in reg.SCENARIOS]
        if slug_filter:
            slugs = [s for s in slugs if s == slug_filter]
            if not slugs:
                print(f"No such slug in SCENARIOS: {slug_filter}", file=sys.stderr)
                return 1

        for slug in slugs:
            for fmt in formats:
                try:
                    zip_bytes, _name = exp.export_to_bytes(
                        slug,
                        db,
                        include_tests=False,
                        manifest_format=fmt,  # type: ignore[arg-type]
                    )
                except Exception as exc:
                    print(f"FAIL export {slug!r} {fmt}: {exc}", file=sys.stderr)
                    errors += 1
                    continue
                result = imp.import_from_bytes(
                    zip_bytes,
                    db,
                    dry_run=True,
                    overwrite=True,
                )
                if not result.success:
                    print(
                        f"FAIL import {slug!r} {fmt}: {result.errors}",
                        file=sys.stderr,
                    )
                    errors += 1
                else:
                    print(f"OK  {slug} format={fmt} dry_run import")
    finally:
        db.close()

    if errors:
        print(f"Roundtrip: {errors} failure(s)", file=sys.stderr)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--slug",
        help="Только один slug из SCENARIOS",
    )
    parser.add_argument(
        "--scan-all-py",
        action="store_true",
        help="Дополнительно: AST всех app/scenarios/**/*.py через песочницу",
    )
    args = parser.parse_args()

    code = 0
    if args.scan_all_py:
        code += _run_ast_scan()

    try:
        code += _run_db_roundtrip(slug_filter=args.slug)
    except Exception as exc:
        print(f"DB roundtrip failed: {exc}", file=sys.stderr)
        return min(code + 1, 255)

    return min(code, 255)


if __name__ == "__main__":
    raise SystemExit(main())
