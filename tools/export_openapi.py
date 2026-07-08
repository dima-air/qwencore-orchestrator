"""
@file: export_openapi.py
@description: Печать или сохранение JSON-схемы OpenAPI приложения SmartLMS.
@dependencies: FastAPI (как у backend)
@created: 2026-03-24
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


def main() -> int:
    p = argparse.ArgumentParser(description="Экспорт OpenAPI JSON для SmartLMS API.")
    p.add_argument(
        "-o",
        "--output",
        default="",
        help="Файл (UTF-8); пусто — stdout",
    )
    args = p.parse_args()

    from app.main import create_app

    schema = create_app().openapi()
    text = json.dumps(schema, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
