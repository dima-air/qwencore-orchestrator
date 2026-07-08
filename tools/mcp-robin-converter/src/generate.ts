/**
 * @file generate.ts
 * @description Генерация заготовок SmartLMS из результата parse_itrobot.
 * @created: 2026-03-24
 */

import type { ParseItrobotResult } from "./parser.js";

function slugify(raw: string): string {
  return (
    raw
      .toLowerCase()
      .replace(/[^a-z0-9а-яё]+/gi, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 48) || "robin-import"
  );
}

function toPascalCase(slug: string): string {
  return slug
    .split("-")
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join("");
}

export interface SkeletonOutput {
  registry_python_snippet: string;
  scenario_ui_python_snippet: string;
  python_module_template: string;
  docs_markdown: string;
  suggested_slug: string;
}

export function generateScenarioSkeleton(
  parsed: ParseItrobotResult,
  options: { title_hint?: string; source_filename?: string } = {},
): SkeletonOutput {
  const base =
    options.title_hint ||
    (options.source_filename ? options.source_filename.replace(/\.itrobot$/i, "") : "robin-scenario");
  const slug = slugify(base);
  const isBrowser = parsed.robot_type === "browser" || parsed.robot_type === "mixed";
  const pascal = toPascalCase(slug);

  const registry_python_snippet = isBrowser
    ? `    {
        "slug": "${slug}",
        "category": "orchestrator",
        "scenario_type": "browser",
        "title": "${base.replace(/"/g, '\\"')}",
        "description": "Авточерновик из Robin .itrobot (browser) — доработать вручную.",
        "parameters_schema": {
            "type": "object",
            "properties": {
                "sdo_connection_id": {"type": "string", "title": "Подключение СДО"}
            },
            "required": ["sdo_connection_id"],
        },
    },`
    : `    {
        "slug": "${slug}",
        "title": "${base.replace(/"/g, '\\"')}",
        "description": "Авточерновик из Robin .itrobot — доработать вручную.",
        "parameters_schema": {
            "type": "object",
            "properties": {
                "sdo_connection_id": {"type": "string", "title": "Подключение СДО"}
            },
            "required": ["sdo_connection_id"],
        },
    },`;

  const scenario_ui_python_snippet = `    "${slug}": _g(
        "required",
        "warning",
        "Авточерновик из Robin — проверить шаги и риски.",
        prerequisites="Заполнить после анализа parse_itrobot.",
        steps="1. Уточнить цепочку. 2. Тест на стенде.",
        warnings="Секреты только из подключения СДО.",
    ),`;

  const reportIds =
    parsed.report_templates_used.length > 0 ? parsed.report_templates_used.join(", ") : "—";
  const pySlug = slug.replace(/-/g, "_");
  const python_module_template = isBrowser
    ? `"""
@file: ${pySlug}.py
@description: Авточерновик BrowserScenario (из Robin). robot_type=${parsed.robot_type}, шагов Main: ${parsed.main_flow.length}.
@dependencies: playwright (optional [browser])
@created: 2026-03-24
"""

from __future__ import annotations

from typing import Any

from app.services.browser_scenario import BrowserScenario


class ${pascal}BrowserScenario(BrowserScenario):
    async def execute(self, page: Any, celery_task: Any, **kwargs: Any) -> dict[str, Any]:
        \"\"\"Перенести логику из sharpcode / Web.* (см. parse_itrobot browser_actions).\"\"\"
        # Report templates в исходнике: ${reportIds}
        raise NotImplementedError("Доработать по parse_itrobot / .rfs")
`
    : `"""
@file: ${pySlug}.py
@description: Авточерновик сценария (из Robin). Шаги: ${parsed.main_flow.length}, sharpcode: ${parsed.sharpcode_blocks.length}.
@dependencies: httpx, course_install_common (при необходимости)
@created: 2026-03-24
"""

from __future__ import annotations

from typing import Any


def run_${pySlug}(
    *,
    # TODO: параметры из variables / Excel mapping
) -> dict[str, Any]:
    \"\"\"Основной поток — перенести логику из sharpcode блоков.\"\"\"
    # Report templates в исходнике: ${reportIds}
    raise NotImplementedError("Доработать по результатам parse_itrobot")
`;

  const docs_markdown = `# ${base}

| Поле | Значение |
|------|----------|
| **Исходный робот** | ${options.source_filename ?? ".itrobot"} |
| **Статус** | черновик (slug: \`${slug}\`) |
| **robot_type** | ${parsed.robot_type} |
| **Шагов Main (ActionGuid)** | ${parsed.main_flow.length} |
| **Блоков sharpcode** | ${parsed.sharpcode_blocks.length} |
| **Подсказок Web/XPath** | ${parsed.browser_actions.length} |

## Переменные (первые 20)

${parsed.variables
  .slice(0, 20)
  .map((v) => `- \`${v.name}\` (${v.type})`)
  .join("\n")}

## Отчёты

${parsed.report_templates_used.map((id) => `- template **${id}**`).join("\n") || "—"}

## Риски

См. \`security_findings\` в JSON parse_itrobot — не копировать секреты в репозиторий.
`;

  return {
    registry_python_snippet,
    scenario_ui_python_snippet,
    python_module_template,
    docs_markdown,
    suggested_slug: slug,
  };
}
