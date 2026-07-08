"""
@file: recorder_privacy.py
@description: Маскирование чувствительных литералов в Playwright-коде шагов рекордера.
@dependencies: re
@created: 2026-04-10
"""

from __future__ import annotations

import re


def mask_sensitive_playwright_code(code: str) -> str:
    """
    Скрывает значение в `.fill(...)` для строк, где в селекторе/цепочке есть password/passwd.
    Best-effort, построчно (типичный вывод рекордера).
    """
    if not code:
        return code
    out_lines: list[str] = []
    for line in code.splitlines():
        low = line.lower()
        if "fill" in low and ("password" in low or "passwd" in low or "pwd" in low):
            line = re.sub(
                r"(\.fill\s*\(\s*)(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')",
                r'\1"***"',
                line,
                count=1,
            )
        out_lines.append(line)
    return "\n".join(out_lines)
