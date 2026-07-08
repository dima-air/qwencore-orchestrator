"""
@file: scenario_sandbox.py
@description: Статический AST-анализатор безопасности Python-кода динамических сценариев.
    Запускается перед сохранением в ScenarioDefinition и перед exec в диспетчере.
    Встроенные сценарии в пакете ``app/scenarios/`` выполняются вне этой песочницы;
    allowlist ниже относится только к коду из БД.
@created: 2026-04-08
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Политики безопасности
# ---------------------------------------------------------------------------

_BLOCKED_IMPORTS: frozenset[str] = frozenset({
    "os", "subprocess", "sys", "socket", "shutil", "ctypes", "pickle",
    "importlib", "tempfile", "signal", "resource", "pwd", "grp",
    "pty", "tty", "termios", "fcntl", "mmap", "multiprocessing", "threading",
    "concurrent", "__builtin__",
})

_ALLOWED_IMPORTS: frozenset[str] = frozenset({
    "asyncio", "json", "re", "uuid", "datetime", "decimal", "math",
    "collections", "itertools", "functools", "operator",
    "httpx", "pydantic", "typing", "logging",
    "hashlib", "urllib",
    "__future__",
    "app",
    # stdlib: типичные сценарии (Excel, пути, архивы) без os/subprocess
    "pathlib",
    "time",
    "io",
    "contextlib",
    "zipfile",
    "copy",
    "base64",
    "struct",
    "enum",
    "dataclasses",
    "string",
    "textwrap",
    "traceback",
    # сторонние пакеты, используемые встроенными сценариями
    "openpyxl",
    "xlsxwriter",
    "requests",
})

_BLOCKED_CALLS: frozenset[str] = frozenset({
    "eval", "exec", "compile", "__import__",
    "globals", "locals", "vars", "dir",
    "delattr", "setattr",
    "open", "input", "breakpoint",
})

_BLOCKED_ATTRS: frozenset[str] = frozenset({
    "__class__", "__bases__", "__subclasses__", "__mro__",
    "__globals__", "__code__", "__closure__", "__builtins__",
})


@dataclass
class SecurityReport:
    is_safe: bool = True
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_violation(self, msg: str) -> None:
        self.violations.append(msg)
        self.is_safe = False

    def add_warning(self, msg: str) -> None:
        self.warnings.append(msg)


class ScenarioSecurityAnalyzer:
    """Статический анализатор безопасности Python-кода сценариев (AST-обход)."""

    def analyze(self, code: str) -> SecurityReport:
        from app.services.sandbox_policy import get_merged_sandbox_sets

        bi, ai, bc, ba = get_merged_sandbox_sets()
        report = SecurityReport()
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            report.add_violation(f"Синтаксическая ошибка: {exc}")
            return report

        for node in ast.walk(tree):
            self._check_node(node, report, bi, ai, bc, ba)

        self._check_has_entry_point(tree, report)
        return report

    def _check_node(  # noqa: C901
        self,
        node: ast.AST,
        report: SecurityReport,
        blocked_imports: frozenset[str],
        allowed_imports: frozenset[str],
        blocked_calls: frozenset[str],
        blocked_attrs: frozenset[str],
    ) -> None:
        # Импорты
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in blocked_imports:
                    report.add_violation(f"Запрещённый импорт: {alias.name!r} (стр. {node.lineno})")
                elif root not in allowed_imports:
                    report.add_warning(f"Нестандартный импорт: {alias.name!r} (стр. {node.lineno})")

        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            root = module.split(".")[0]
            if root in blocked_imports:
                report.add_violation(f"Запрещённый импорт: from {module} (стр. {node.lineno})")
            elif root not in allowed_imports:
                report.add_warning(f"Нестандартный импорт: from {module} (стр. {node.lineno})")

        # Прямые вызовы запрещённых функций (eval, exec, open…)
        elif isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
                # re.compile — не встроенный compile()
                if func_name == "compile":
                    base = node.func.value
                    if isinstance(base, ast.Name) and base.id == "re":
                        func_name = ""
                    elif isinstance(base, ast.Attribute) and base.attr == "re":
                        func_name = ""
            if func_name in blocked_calls:
                lineno = getattr(node, "lineno", "?")
                report.add_violation(f"Запрещённый вызов: {func_name}() (стр. {lineno})")

        # Обращения к опасным атрибутам (__class__, __builtins__ и т.п.)
        elif isinstance(node, ast.Attribute):
            if node.attr in blocked_attrs:
                lineno = getattr(node, "lineno", "?")
                report.add_violation(f"Доступ к запрещённому атрибуту: .{node.attr} (стр. {lineno})")

    def _check_has_entry_point(self, tree: ast.Module, report: SecurityReport) -> None:
        """Предупреждение, если нет функции run_*() и нет BrowserScenario-класса."""
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("run_"):
                return
            # Robin-импорт генерирует класс, унаследованный от BrowserScenario
            if isinstance(node, ast.ClassDef) and any(
                (isinstance(b, ast.Name) and b.id == "BrowserScenario")
                or (isinstance(b, ast.Attribute) and b.attr == "BrowserScenario")
                for b in node.bases
            ):
                return
        report.add_warning(
            "Не найдена функция run_*() и нет класса BrowserScenario — "
            "динамический диспетчер не сможет запустить сценарий."
        )


security_analyzer = ScenarioSecurityAnalyzer()
