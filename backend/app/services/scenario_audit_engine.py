"""
@file: scenario_audit_engine.py
@description: Единый статический аудит сценариев: compile, AST/security, секреты, verify=False, TODO.
@dependencies: ast, re, scenario_sandbox.security_analyzer
@created: 2026-04-13
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Severity = Literal["critical", "high", "medium", "info"]

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"secretkey\s*=\s*[\"'][^\"']+[\"']", re.I), "возможный secretkey в коде"),
    (re.compile(r"password\s*=\s*[\"'][^\"']{4,}[\"']", re.I), "возможный password в коде"),
    (re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{20,}", re.I), "похоже на токен Bearer"),
)

_VERIFY_FALSE = re.compile(r"verify\s*=\s*False")


@dataclass
class AuditFinding:
    severity: Severity
    code: str
    message: str
    path: str = ""


@dataclass
class AuditReport:
    path: str
    slug_hint: str = ""
    findings: list[AuditFinding] = field(default_factory=list)
    sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "slug_hint": self.slug_hint,
            "sha256": self.sha256,
            "findings": [
                {"severity": f.severity, "code": f.code, "message": f.message, "path": f.path}
                for f in self.findings
            ],
        }


def _compile_check(src: str, path: str, out: list[AuditFinding]) -> None:
    try:
        compile(src, path, "exec")
    except SyntaxError as e:
        out.append(
            AuditFinding(
                severity="critical",
                code="syntax",
                message=f"SyntaxError: {e}",
                path=path,
            )
        )


def _grep_patterns(src: str, path: str, out: list[AuditFinding]) -> None:
    for rx, msg in _SECRET_PATTERNS:
        if rx.search(src):
            out.append(
                AuditFinding(
                    severity="high",
                    code="possible_secret",
                    message=msg,
                    path=path,
                )
            )
    if _VERIFY_FALSE.search(src) and "# noqa" not in src and "param" not in src.lower():
        out.append(
            AuditFinding(
                severity="medium",
                code="verify_false",
                message="verify=False — допустимо только через параметры подключения СДО",
                path=path,
            )
        )
    todo_density = len(re.findall(r"\bTODO\b", src))
    if todo_density >= 8:
        out.append(
            AuditFinding(
                severity="info",
                code="todo_density",
                message=f"Много TODO в файле: {todo_density}",
                path=path,
            )
        )


def _security_analyzer(src: str, path: str, out: list[AuditFinding]) -> None:
    try:
        from app.services.scenario_sandbox import security_analyzer

        rep = security_analyzer.analyze(src)
        if not rep.is_safe:
            for v in rep.violations[:40]:
                out.append(
                    AuditFinding(
                        severity="critical",
                        code="ast_security",
                        message=v,
                        path=path,
                    )
                )
    except Exception as e:
        out.append(
            AuditFinding(
                severity="high",
                code="analyzer_error",
                message=str(e)[:500],
                path=path,
            )
        )


def audit_python_source(src: str, *, path: str = "<string>", slug_hint: str = "") -> AuditReport:
    """Полный аудит одного Python-файла сценария."""
    findings: list[AuditFinding] = []
    _compile_check(src, path, findings)
    if not any(f.code == "syntax" for f in findings):
        _security_analyzer(src, path, findings)
    _grep_patterns(src, path, findings)
    digest = hashlib.sha256(src.encode("utf-8")).hexdigest()
    return AuditReport(path=path, slug_hint=slug_hint, findings=findings, sha256=digest)


def audit_file(py_path: Path) -> AuditReport:
    src = py_path.read_text(encoding="utf-8", errors="replace")
    return audit_python_source(src, path=str(py_path))


def iter_scenario_python_files(repo_root: Path) -> list[Path]:
    """Статические сценарии под app/scenarios/**/*.py."""
    base = repo_root / "smartlms" / "backend" / "app" / "scenarios"
    if not base.is_dir():
        return []
    out: list[Path] = []
    for p in base.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        if p.name.startswith("test_"):
            continue
        out.append(p)
    return sorted(out)


def aggregate_severity(findings: list[AuditFinding]) -> Severity | None:
    order: tuple[Severity, ...] = ("critical", "high", "medium", "info")
    best: Severity | None = None
    for f in findings:
        if best is None or order.index(f.severity) < order.index(best):
            best = f.severity
    return best
