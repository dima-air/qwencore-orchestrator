"""
@file: robin_validator.py
@description: Оценка совместимости Robin-импорта (0–100) и классификация robot_type.
@dependencies: robin_parser (ParseItrobotResult, ParseRfsResult)
@created: 2026-04-09
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.robin_parser import ParseItrobotResult, ParseRfsResult, collect_rfs_web_actions


@dataclass
class ValidationIssue:
    level: str
    action_type: str
    message: str
    count: int


@dataclass
class ValidationReport:
    compatibility_score: int
    robot_type: str
    total_actions: int
    supported_count: int
    partial_count: int
    unsupported_count: int
    security_findings: list[str]
    issues: list[ValidationIssue] = field(default_factory=list)


_SUPPORTED_WEB = frozenset({"Web.Navigate", "Web.Click", "Web.SetText"})
_RFS_SUPPORTED_WEB = frozenset(
    {
        "Web.Navigate",
        "Web.Click",
        "Web.SetText",
        "Web.Select",  # транспиляция → page.select_option
        "Web.Wait",
    }
)
_RFS_PARTIAL = frozenset(
    {
        "Excel.Open",
        "Excel.GetTextCell",
        "Excel.Close",
        "Standard.SetVariable",
        "Base.While",
        "Base.If",
    }
)


def _score_from_counts(
    total: int,
    supported: int,
    partial: int,
    unsupported: int,
    security_penalty: int,
) -> int:
    if total <= 0:
        base = 50
    else:
        # Веса: полная поддержка 1.0, частичная 0.45
        raw = supported + 0.45 * min(partial, total)
        base = int(100 * raw / total)
        base = max(0, min(100, base))
    base -= min(30, security_penalty * 3)
    return max(0, min(100, base))


class RobinValidator:
    def validate_itrobot(self, parsed: ParseItrobotResult) -> ValidationReport:
        issues: list[ValidationIssue] = []
        sec = list(parsed.security_findings)
        if sec:
            issues.append(
                ValidationIssue(
                    level="warning",
                    action_type="security",
                    message="В исходнике найдены строки, похожие на секреты — проверьте вручную перед продом.",
                    count=len(sec),
                )
            )

        supported = sum(1 for b in parsed.browser_actions if b.type in _SUPPORTED_WEB)
        partial = len(parsed.main_flow)
        for s in parsed.sharpcode_blocks:
            if "md5_sign" in s.patterns or "api_get" in s.patterns:
                partial += 1
        total = len(parsed.browser_actions) + len(parsed.main_flow) + len(parsed.sharpcode_blocks)
        if total == 0 and parsed.variables:
            total = max(1, len(parsed.api_calls))
        unsupported = max(0, total - supported - min(partial, total))

        rt = str(parsed.robot_type)
        robot_type = rt if rt in ("browser", "api", "mixed") else "browser"

        score = _score_from_counts(total, supported, partial, unsupported, len(sec))

        return ValidationReport(
            compatibility_score=score,
            robot_type=robot_type,
            total_actions=max(1, total),
            supported_count=supported,
            partial_count=partial,
            unsupported_count=unsupported,
            security_findings=sec,
            issues=issues,
        )

    def validate_rfs(self, parsed: ParseRfsResult) -> ValidationReport:
        flat = parsed.flat_action_types
        web_nodes = collect_rfs_web_actions(parsed.actions)
        supported = sum(1 for t in flat if t in _RFS_SUPPORTED_WEB)
        partial = sum(1 for t in flat if t in _RFS_PARTIAL)
        total = len(flat) if flat else len(parsed.variables)
        if total == 0:
            total = 1
        unsupported = max(0, total - supported - partial)

        has_web = len(web_nodes) > 0 or any(t.startswith("Web.") for t in flat)
        has_excel = any(t.startswith("Excel.") for t in flat)
        if has_web:
            robot_type = "browser"
        elif has_excel:
            robot_type = "api"
        else:
            robot_type = "api"

        score = _score_from_counts(total, supported, partial, unsupported, 0)

        issues: list[ValidationIssue] = []
        if not flat:
            issues.append(
                ValidationIssue(
                    level="warning",
                    action_type="empty",
                    message="В корневой последовательности не найдено действий — проверьте структуру .rfs.",
                    count=1,
                )
            )

        return ValidationReport(
            compatibility_score=score,
            robot_type=robot_type,
            total_actions=max(1, len(flat)),
            supported_count=supported,
            partial_count=partial,
            unsupported_count=unsupported,
            security_findings=[],
            issues=issues,
        )


validator = RobinValidator()
