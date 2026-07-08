#!/usr/bin/env python3
"""
Импорт скриптов УЦПК (tests.py / tests_fpk.py) в scenario_definitions + регистрация в каталоге.

Пример:
  cd smartlms/backend
  python scripts/import_ucpk_to_scenarios.py --dir ../../Doc/УЦПК --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _slug_from_filename(name: str) -> str:
    base = Path(name).stem.lower()
    safe = re.sub(r"[^a-z0-9\-]+", "-", base).strip("-")
    return safe or "ucpk-import"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True, help="Каталог с tests.py / tests_fpk.py")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--force-not-ready",
        action="store_true",
        help="Сохранить даже если AST/security не ready (не рекомендуется)",
    )
    args = ap.parse_args()

    from sqlalchemy.orm import Session

    from app.db.session import SessionLocal
    from app.models.scenario_definition import ScenarioDefinition
    from app.services.scenario_audit_engine import audit_python_source
    from app.services.scenario_io import register_scenario_in_catalog
    from app.services.scenario_sandbox import security_analyzer

    d = args.dir.resolve()
    if not d.is_dir():
        print(f"Not a directory: {d}")
        sys.exit(1)

    py_files = sorted(d.glob("*.py"))
    if not py_files:
        print(f"No .py in {d}")
        sys.exit(1)

    db: Session = SessionLocal()
    try:
        for fp in py_files:
            slug = _slug_from_filename(fp.name)
            src = fp.read_text(encoding="utf-8", errors="replace")
            rep = audit_python_source(src, path=str(fp), slug_hint=slug)
            sec = security_analyzer.analyze(src)
            ok = sec.is_safe and not any(f["code"] == "syntax" for f in rep.to_dict()["findings"])
            print(f"[{fp.name}] slug={slug} safe_ast={sec.is_safe} audit_ok={ok}")
            if not ok and not args.force_not_ready:
                print("  skip (use --force-not-ready to upsert anyway)")
                continue
            title = f"УЦПК {fp.stem}"
            if args.dry_run:
                print(f"  dry-run: would upsert {slug}")
                continue
            now = datetime.now(timezone.utc)
            row = db.query(ScenarioDefinition).filter(ScenarioDefinition.slug == slug).first()
            if row:
                row.title = title
                row.compiled_python = src
                row.scenario_type = "api"
                row.category = "orchestrator"
                row.source = "ucpk_import"
                row.updated_at = now
            else:
                row = ScenarioDefinition(
                    slug=slug,
                    title=title,
                    description=f"Импорт из {fp.name} (УЦПК).",
                    version="1.0.0",
                    scenario_type="api",
                    category="orchestrator",
                    source="ucpk_import",
                    compiled_python=src,
                    parameters_schema={"type": "object", "properties": {}},
                    ui_meta={"guide": {"summary": f"# {title}"}, "sdo_usage": "api"},
                    is_active=True,
                )
                db.add(row)
            db.commit()
            db.refresh(row)
            register_scenario_in_catalog(
                slug=slug,
                title=title,
                description=row.description or "",
                category="orchestrator",
                scenario_type="api",
                parameters_schema=row.parameters_schema or {},
                source="ucpk_import",
            )
            print(f"  upserted {slug}, catalog registered")
    finally:
        db.close()


if __name__ == "__main__":
    main()
