#!/usr/bin/env python3
"""
CLI: массовый аудит статических сценариев (app/scenarios) + JSON/Markdown отчёт.
Использование из корня репозитория:
  cd smartlms/backend && python scripts/audit_scenarios.py --out ../../docs/_audit_scenarios.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.services.scenario_audit_engine import audit_file, iter_scenario_python_files  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Audit SmartLMS scenario Python files")
    ap.add_argument("--repo-root", type=Path, default=_ROOT.parent.parent)
    ap.add_argument("--out", type=Path, default=None, help="JSON report path")
    ap.add_argument("--md", type=Path, default=None, help="Markdown summary path")
    args = ap.parse_args()

    repo = args.repo_root.resolve()
    files = iter_scenario_python_files(repo)
    reports = [audit_file(p).to_dict() for p in files]
    by_sev = {"critical": 0, "high": 0, "medium": 0, "info": 0}
    for r in reports:
        for f in r["findings"]:
            s = str(f.get("severity", "info"))
            if s in by_sev:
                by_sev[s] += 1
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "files_count": len(files),
        "by_severity": by_sev,
        "reports": reports,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote {args.out}")

    if args.md:
        lines = [
            "# Scenario audit",
            "",
            f"Generated: {summary['generated_at']}",
            "",
            "## Counts by severity",
            "",
            json.dumps(summary["by_severity"], ensure_ascii=False, indent=2),
            "",
        ]
        args.md.parent.mkdir(parents=True, exist_ok=True)
        args.md.write_text("\n".join(lines), encoding="utf-8")
        print(f"Wrote {args.md}")

    print(f"Audited {len(files)} files")


if __name__ == "__main__":
    main()
