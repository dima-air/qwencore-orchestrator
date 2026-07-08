/**
 * @file playwright_mapper.ts
 * @description Соответствие действий Robin (.rfs / .itrobot) вызовам Playwright (Python).
 * @created: 2026-03-25
 */

import type { ParseItrobotResult } from "./parser.js";
import type { RfsAction } from "./rfs_parser.js";

function pyStr(s: string): string {
  return JSON.stringify(s);
}

/** Одна строка Python с комментарием по исходному шагу. */
export function mapRfsActionToPython(a: RfsAction, depth: number): string[] {
  const pad = "    ".repeat(depth);
  if (a.exclude) {
    return [`${pad}# [Excluded] ${a.type} ${a.name || ""}`.trimEnd()];
  }
  const p = a.properties;
  const lines: string[] = [`${pad}# ${a.type} ${a.name || a.guid}`.trimEnd()];

  if (a.type === "Web.OpenBrowser") {
    lines.push(`${pad}# контекст страницы уже передан в execute()`);
  } else if (a.type === "Web.Navigate") {
    const url = p.URL || "";
    lines.push(`${pad}await page.goto(${pyStr(url)})`);
  } else if (a.type === "Web.SetText") {
    const xp = p.XPath || "";
    const txt = p.Text || "";
    lines.push(`${pad}await page.fill("xpath=${xp}", ${pyStr(txt)})`);
  } else if (a.type === "Web.Click") {
    const xp = p.XPath || "";
    lines.push(`${pad}await page.click("xpath=${xp}")`);
  } else if (a.type.startsWith("Excel.")) {
    lines.push(`${pad}# Excel: ${a.type} — перенести на openpyxl (${JSON.stringify(p)})`);
  } else if (a.type.startsWith("Base.While") || a.type.startsWith("Base.If")) {
    lines.push(`${pad}# ${a.type}: см. children ниже`);
  } else if (a.type.startsWith("SimulateSystem.")) {
    lines.push(`${pad}# SimulateSystem: ${a.type} — часто set_input_files или keyboard`);
  } else {
    lines.push(`${pad}# TODO: ${a.type} props=${JSON.stringify(p)}`);
  }

  for (const c of a.children) {
    lines.push(...mapRfsActionToPython(c, depth + 1));
  }
  return lines;
}

/** Черновик по эвристикам ``browser_actions`` из parse_itrobot. */
export function generatePlaywrightStubFromItrobot(parsed: ParseItrobotResult): string {
  const lines: string[] = [];
  for (const a of parsed.browser_actions.slice(0, 200)) {
    if (a.type === "Web.Navigate" && a.text_hint) {
      lines.push(`        # ${a.type}`);
      lines.push(`        await page.goto(${JSON.stringify(a.text_hint)})`);
    } else if (a.type === "Web.SetText" && a.xpath) {
      lines.push(`        # ${a.type}`);
      lines.push(
        `        await page.fill(${JSON.stringify(`xpath=${a.xpath}`)}, "")  # текст из переменной Robin`,
      );
    } else if (a.xpath) {
      lines.push(`        # ${a.type}`);
      lines.push(`        await page.click(${JSON.stringify(`xpath=${a.xpath}`)})`);
    }
  }
  const body = lines.length ? lines.join("\n") : "        pass";
  return `\
from __future__ import annotations

# Авточерновик из .itrobot (MCP robin-converter). Доработать вручную.
from playwright.async_api import Page


async def run_flow(page: Page) -> None:
${body}
`;
}

export function generatePlaywrightStubFromRfs(actions: RfsAction[]): string {
  const inner = actions.flatMap((a) => mapRfsActionToPython(a, 2)).join("\n");
  const body = inner.trim() ? inner : "        pass";
  return `\
from __future__ import annotations

# Авточерновик из .rfs (MCP robin-converter). Встройте в подкласс BrowserScenario.execute.
from playwright.async_api import Page


async def run_flow(page: Page) -> None:
${body}
`;
}
