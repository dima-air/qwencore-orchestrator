"""
@file: assistant_context.py
@description: Сжатый контекст каталога Navigator для промптов AI-помощников.
@created: 2026-03-23
"""

from __future__ import annotations

from app.services.api_navigator_catalog import build_navigator_catalog


def compact_navigator_context(*, max_chars: int = 14_000) -> str:
    """Текст для system/user prompt: сценарии, модули Mirapolis, ключевые API."""
    cat = build_navigator_catalog()
    lines: list[str] = [
        f"SmartLMS версия: {cat.smartlms_version}",
        "",
        "Встроенные сценарии (slug — кратко):",
    ]
    for s in cat.scenarios:
        lines.append(f"- {s.slug}: {s.title}")
    lines.extend(["", "Mirapolis REST v2 (модули):", cat.mirapolis.base_path_pattern])
    sig = cat.mirapolis.signing
    lines.append(f"Подпись: {sig[:400]}…" if len(sig) > 400 else f"Подпись: {sig}")
    for m in cat.mirapolis.modules:
        lines.append(f"- {m.name}: {m.hint}")
    lines.extend(["", "Эндпоинты оркестратора SmartLMS:"])
    for e in cat.smartlms_api:
        lines.append(f"- {e.method} {e.path} — {e.summary}")
    lines.extend(["", "Подсказки:"])
    for h in cat.hints:
        lines.append(f"- {h}")
    text = "\n".join(lines)
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 20] + "\n…(обрезано)"
