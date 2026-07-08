#!/usr/bin/env node
/**
 * @file index.ts
 * @description MCP-сервер robin-converter: парсинг .itrobot и генерация заготовок SmartLMS.
 * @dependencies: @modelcontextprotocol/sdk, zod
 * @created: 2026-03-24
 */

import * as z from "zod/v4";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

import { generateScenarioSkeleton } from "./generate.js";
import {
  diffRobots,
  listRobinVariables,
  parseItrobotFile,
} from "./parser.js";
import {
  generatePlaywrightStubFromItrobot,
  generatePlaywrightStubFromRfs,
} from "./playwright_mapper.js";
import { parseRfsFile } from "./rfs_parser.js";

const server = new McpServer(
  {
    name: "robin-converter",
    version: "0.1.0",
  },
  {
    capabilities: { tools: {} },
  },
);

server.registerTool(
  "parse_itrobot",
  {
    description:
      "Парсит файл Robin .itrobot: переменные, Main (ActionGuid), sharpcode, API, Excel COL*, отчёты, заметки по безопасности.",
    inputSchema: {
      path: z.string().describe("Абсолютный или относительный путь к .itrobot"),
    },
  },
  async ({ path }) => {
    try {
      const data = parseItrobotFile(path);
      return {
        content: [{ type: "text", text: JSON.stringify(data, null, 2) }],
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return { content: [{ type: "text", text: JSON.stringify({ error: msg }) }] };
    }
  },
);

server.registerTool(
  "generate_scenario_skeleton",
  {
    description:
      "По JSON из parse_itrobot (или заново парсит path) генерирует фрагменты для registry.py, scenario_ui.py, шаблон Python-модуля и markdown-карточку.",
    inputSchema: {
      path: z.string().describe("Путь к .itrobot"),
      title_hint: z.string().optional().describe("Человекочитаемое имя сценария"),
    },
  },
  async ({ path, title_hint }) => {
    try {
      const parsed = parseItrobotFile(path);
      const out = generateScenarioSkeleton(parsed, {
        title_hint: title_hint ?? undefined,
        source_filename: path.split(/[/\\]/).pop(),
      });
      return {
        content: [{ type: "text", text: JSON.stringify(out, null, 2) }],
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return { content: [{ type: "text", text: JSON.stringify({ error: msg }) }] };
    }
  },
);

server.registerTool(
  "list_robin_variables",
  {
    description: "Быстрый список объявленных свойств-переменных в .itrobot без полного разбора потока.",
    inputSchema: {
      path: z.string(),
    },
  },
  async ({ path }) => {
    try {
      const vars = listRobinVariables(path);
      return {
        content: [{ type: "text", text: JSON.stringify(vars, null, 2) }],
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return { content: [{ type: "text", text: JSON.stringify({ error: msg }) }] };
    }
  },
);

server.registerTool(
  "parse_rfs",
  {
    description:
      "Парсит Robin Studio .rfs (XML): переменные (GUID), дерево действий Web.*/Excel.*/Base.* с Properties и флагом Exclude.",
    inputSchema: {
      path: z.string().describe("Путь к файлу .rfs"),
    },
  },
  async ({ path }) => {
    try {
      const data = parseRfsFile(path);
      return {
        content: [{ type: "text", text: JSON.stringify(data, null, 2) }],
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return { content: [{ type: "text", text: JSON.stringify({ error: msg }) }] };
    }
  },
);

server.registerTool(
  "robin_to_playwright",
  {
    description:
      "Генерирует черновик Python (playwright.async_api) по .rfs или .itrobot: parse_rfs / parse_itrobot + playwright_mapper.",
    inputSchema: {
      path: z.string().describe("Путь к .rfs или .itrobot"),
    },
  },
  async ({ path }) => {
    try {
      const lower = path.toLowerCase();
      let python: string;
      if (lower.endsWith(".rfs")) {
        const { actions } = parseRfsFile(path);
        python = generatePlaywrightStubFromRfs(actions);
      } else {
        const parsed = parseItrobotFile(path);
        python = generatePlaywrightStubFromItrobot(parsed);
      }
      return {
        content: [{ type: "text", text: JSON.stringify({ python, path }, null, 2) }],
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return { content: [{ type: "text", text: JSON.stringify({ error: msg }) }] };
    }
  },
);

server.registerTool(
  "diff_robots",
  {
    description: "Сравнивает два .itrobot: переменные, число шагов, отчёты, отличия URL API.",
    inputSchema: {
      path_a: z.string(),
      path_b: z.string(),
    },
  },
  async ({ path_a, path_b }) => {
    try {
      const d = diffRobots(path_a, path_b);
      return {
        content: [{ type: "text", text: JSON.stringify(d, null, 2) }],
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      return { content: [{ type: "text", text: JSON.stringify({ error: msg }) }] };
    }
  },
);

async function main(): Promise<void> {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

void main();
