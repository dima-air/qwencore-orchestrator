/**
 * @file parser.ts
 * @description Regex-парсер .itrobot (C#-подобный вывод Robin) для MCP robin-converter.
 * @dependencies: node:fs
 * @created: 2026-03-24
 */

import { readFileSync } from "node:fs";

export interface RobinVariable {
  name: string;
  type: string;
  default_value: string;
  description: string;
}

export interface MainFlowStep {
  type: string;
  label: string;
  action_guid: string;
  raw_snippet: string;
}

export interface SharpcodeBlock {
  index: number;
  patterns: string[];
  urls: string[];
  parameters_hint: string[];
  preview: string;
}

export interface ApiCallSummary {
  method: string;
  url_pattern: string;
  purpose: string;
}

export interface BrowserActionHint {
  type: string;
  xpath: string;
  text_hint: string;
}

export interface ParseItrobotResult {
  variables: RobinVariable[];
  main_flow: MainFlowStep[];
  sharpcode_blocks: SharpcodeBlock[];
  api_calls: ApiCallSummary[];
  excel_mapping: Record<string, string>;
  report_templates_used: number[];
  security_findings: string[];
  /** Эвристика по вызовам ``Web.*`` в исходнике. */
  robot_type: "browser" | "api" | "mixed";
  /** XPath / URL из verbatim-строк рядом с ``Web.SetText`` / ``Web.Click`` / ``Web.Navigate``. */
  browser_actions: BrowserActionHint[];
}

function extractBlock(source: string, startIdx: number): { body: string; end: number } | null {
  const open = source.indexOf("{", startIdx);
  if (open < 0) return null;
  let depth = 0;
  for (let i = open; i < source.length; i++) {
    const c = source[i];
    if (c === "{") depth++;
    else if (c === "}") {
      depth--;
      if (depth === 0) return { body: source.slice(open + 1, i), end: i + 1 };
    }
  }
  return null;
}

const URL_RE = /https?:\/\/[^\s"'<>]+|\/service\/v\d\/[^\s"'<>]+|reportTemplates\/\d+\/[^\s"'<>]+/gi;
const REPORT_TEMPLATE_RE = /reportTemplates\/(\d+)/gi;

function detectPatterns(text: string): string[] {
  const p: string[] = [];
  const t = text.toLowerCase();
  const checks: [string, string][] = [
    ["md5", "md5_sign"],
    ["customloginformaction", "web_login"],
    ["uploadfileaction", "upload_file"],
    ["importcourseaction", "import_course"],
    ["contentsectionlist", "grid_content_section"],
    ["include(", "include"],
    ["save(", "save"],
    [".get(", "api_get"],
    [".post(", "api_post"],
    [".put(", "api_put"],
    [".delete(", "api_delete"],
  ];
  for (const [needle, name] of checks) {
    if (t.includes(needle)) p.push(name);
  }
  return [...new Set(p)];
}

function extractUrls(text: string): string[] {
  const m = text.match(URL_RE);
  return m ? [...new Set(m.map((u) => u.replace(/[,;).]+$/, "")))] : [];
}

function excelColumnRefs(text: string): Record<string, string> {
  const map: Record<string, string> = {};
  const re = /GetTextCell\s*\(\s*"[^"]*"\s*,\s*\$?@"COL(\d+)"\s*\)/gi;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const col = m[1];
    const before = text.slice(Math.max(0, m.index - 80), m.index);
    const assign = before.match(/(\w+)\s*=\s*$/);
    const varName = assign ? assign[1] : `col_${col}`;
    map[`COL${col}`] = varName;
  }
  return map;
}

function securityScan(source: string): string[] {
  const lines = source.split(/\r?\n/);
  const out: string[] = [];
  const bad = /(secretkey|SecretKey|password\s*=\s*"[^"]{3,}"|appid\s*=\s*"[^"]+"\s*;\s*[\s\S]{0,120}secret)/i;
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i] ?? "";
    if (bad.test(ln) && !ln.trim().startsWith("//")) {
      out.push(`L${i + 1}: ${ln.trim().slice(0, 200)}`);
    }
  }
  return out.slice(0, 80);
}

function parseVariables(source: string): RobinVariable[] {
  const vars: RobinVariable[] = [];
  const propRe =
    /(?:public|private)\s+(string|decimal|bool|DateTime|int|long|double)\s+(\w+)\s*\{\s*get/gi;
  let m: RegExpExecArray | null;
  while ((m = propRe.exec(source)) !== null) {
    const type = m[1];
    const name = m[2];
    const before = source.slice(0, m.index);
    const defMatch = before.match(new RegExp(`(?:string|decimal|bool|DateTime|int|long|double)\\s+_a_${name}\\s*=\\s*@?"([^"]*)"`, "i"));
    vars.push({
      name,
      type,
      default_value: defMatch?.[1] ?? "",
      description: "",
    });
  }
  return vars;
}

function parseMainFlow(mainBody: string): MainFlowStep[] {
  const steps: MainFlowStep[] = [];
  const guidRe = /ActionGuid\s*\(\s*"([a-f0-9-]{36})"\s*,\s*([^;]+);/gi;
  let m: RegExpExecArray | null;
  while ((m = guidRe.exec(mainBody)) !== null) {
    const guid = m[1];
    const rest = m[2].trim();
    let label = rest;
    if (rest.startsWith("@\"")) {
      const end = rest.indexOf("\"", 2);
      label = end > 0 ? rest.slice(2, end).replace(/""/g, '"') : rest;
    } else if (rest.startsWith('"')) {
      const end = rest.indexOf('"', 1);
      label = end > 0 ? rest.slice(1, end) : rest;
    }
    let type = "step";
    const before = mainBody.slice(Math.max(0, m.index - 200), m.index);
    if (/\bif\s*\([^)]*\)\s*\{[^}]*$/i.test(before) || /\bif\s*\(/.test(before.slice(-80))) type = "if_context";
    if (/\bwhile\s*\(/i.test(before.slice(-100))) type = "while_context";
    if (/\bforeach\s*\(/i.test(before.slice(-100))) type = "foreach_context";
    steps.push({
      type,
      label: label.slice(0, 500),
      action_guid: guid,
      raw_snippet: m[0].slice(0, 300),
    });
  }
  return steps;
}

function parseSharpBlocks(source: string): SharpcodeBlock[] {
  const blocks: SharpcodeBlock[] = [];
  const re = /\bvoid\s+sharpcode(\d+)\s*\(\s*\)\s*/gi;
  let m: RegExpExecArray | null;
  while ((m = re.exec(source)) !== null) {
    const idx = parseInt(m[1], 10);
    const blk = extractBlock(source, m.index);
    if (!blk) continue;
    const body = blk.body;
    blocks.push({
      index: idx,
      patterns: detectPatterns(body),
      urls: extractUrls(body),
      parameters_hint: body.match(/\bnew\s+NameValueCollection\b|\bMultipartFormDataContent\b/gi) ?? [],
      preview: body.replace(/\s+/g, " ").trim().slice(0, 400),
    });
  }
  blocks.sort((a, b) => a.index - b.index);
  return blocks;
}

function collectApiCalls(source: string, sharps: SharpcodeBlock[]): ApiCallSummary[] {
  const set = new Map<string, ApiCallSummary>();
  const add = (method: string, url: string, purpose: string) => {
    const key = `${method} ${url}`;
    if (!set.has(key)) set.set(key, { method, url_pattern: url, purpose });
  };
  const all = [source, ...sharps.map((s) => s.preview)].join("\n");
  const serviceRe = /(GET|POST|PUT|DELETE)\s+[`"']?([`/][^`"'\s]+[`"']?)/gi;
  let m: RegExpExecArray | null;
  while ((m = serviceRe.exec(all)) !== null) {
    add(m[1].toUpperCase(), m[2].replace(/[`'"]/g, ""), "service");
  }
  for (const u of extractUrls(source)) {
    if (u.includes("reportTemplates")) add("GET", u.split("?")[0] ?? u, "report");
  }
  return [...set.values()].slice(0, 200);
}

function unescapeCSharpVerbatim(s: string): string {
  return s.replace(/""/g, '"');
}

/** Извлекает подстроки вида $@"..." из строки C#. */
function verbatimStrings(line: string): string[] {
  const out: string[] = [];
  const re = /\$@"((?:[^"]|"")*)"/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line)) !== null) {
    out.push(unescapeCSharpVerbatim(m[1] ?? ""));
  }
  return out;
}

function looksLikeXPath(s: string): boolean {
  return s.includes("//") || s.includes("@id=") || s.includes("]/");
}

function extractBrowserActions(source: string): BrowserActionHint[] {
  const hints: BrowserActionHint[] = [];
  const lines = source.split(/\r?\n/);
  const webRe = /Web\.(\w+)\s*\(/;
  for (const line of lines) {
    const wm = webRe.exec(line);
    if (!wm) continue;
    const kind = wm[1];
    const strs = verbatimStrings(line);
    if (strs.length === 0) continue;
    if (kind === "Navigate") {
      const url = strs[0] ?? "";
      hints.push({ type: "Web.Navigate", xpath: "", text_hint: url.slice(0, 500) });
      continue;
    }
    const xpath = strs.find(looksLikeXPath) ?? strs[0] ?? "";
    const textHint =
      kind === "SetText" && strs.length >= 2 ? strs.find((s) => s !== xpath) ?? "" : "";
    hints.push({
      type: `Web.${kind}`,
      xpath: xpath.slice(0, 2000),
      text_hint: (textHint || "").slice(0, 200),
    });
  }
  return hints.slice(0, 500);
}

function detectRobotType(
  source: string,
  browserActions: BrowserActionHint[],
  apiPatterns: string[],
): "browser" | "api" | "mixed" {
  const webish = browserActions.length > 0 || /\bWeb\.\w+\s*\(/i.test(source);
  const apiish =
    apiPatterns.some((p) => ["api_get", "api_post", "api_put", "api_delete", "md5_sign"].includes(p)) ||
    /\/service\/v\d\//i.test(source);
  if (webish && apiish) return "mixed";
  if (webish) return "browser";
  return "api";
}

function reportTemplateIds(source: string): number[] {
  const ids: number[] = [];
  let m: RegExpExecArray | null;
  while ((m = REPORT_TEMPLATE_RE.exec(source)) !== null) {
    ids.push(parseInt(m[1], 10));
  }
  return [...new Set(ids)].sort((a, b) => a - b);
}

export function parseItrobotFile(filePath: string): ParseItrobotResult {
  const source = readFileSync(filePath, "utf-8");
  const variables = parseVariables(source);
  const mainIdx = source.search(/\bpublic\s+void\s+Main\s*\(/);
  let mainBody = "";
  if (mainIdx >= 0) {
    const blk = extractBlock(source, mainIdx);
    if (blk) mainBody = blk.body;
  }
  const main_flow = parseMainFlow(mainBody);
  const sharpcode_blocks = parseSharpBlocks(source);
  const api_calls = collectApiCalls(source, sharpcode_blocks);
  const excel_mapping = excelColumnRefs(source);
  const report_templates_used = reportTemplateIds(source);
  const security_findings = securityScan(source);
  const patternUnion = [...new Set(sharpcode_blocks.flatMap((s) => s.patterns))];
  const browser_actions = extractBrowserActions(source);
  const robot_type = detectRobotType(source, browser_actions, patternUnion);

  return {
    variables,
    main_flow,
    sharpcode_blocks,
    api_calls,
    excel_mapping,
    report_templates_used,
    security_findings,
    robot_type,
    browser_actions,
  };
}

export function listRobinVariables(filePath: string): RobinVariable[] {
  const source = readFileSync(filePath, "utf-8");
  return parseVariables(source);
}

export function diffRobots(pathA: string, pathB: string): Record<string, unknown> {
  const pa = parseItrobotFile(pathA);
  const pb = parseItrobotFile(pathB);
  const va = new Set(pa.variables.map((v) => v.name));
  const vb = new Set(pb.variables.map((v) => v.name));
  const onlyA = [...va].filter((x) => !vb.has(x));
  const onlyB = [...vb].filter((x) => !va.has(x));
  const both = [...va].filter((x) => vb.has(x));
  const ua = new Set(pa.api_calls.map((c) => `${c.method} ${c.url_pattern}`));
  const ub = new Set(pb.api_calls.map((c) => `${c.method} ${c.url_pattern}`));
  return {
    variables_only_first: onlyA,
    variables_only_second: onlyB,
    variables_common_count: both.length,
    main_flow_steps_first: pa.main_flow.length,
    main_flow_steps_second: pb.main_flow.length,
    api_only_first: [...ua].filter((x) => !ub.has(x)).slice(0, 100),
    api_only_second: [...ub].filter((x) => !ua.has(x)).slice(0, 100),
    report_templates_first: pa.report_templates_used,
    report_templates_second: pb.report_templates_used,
  };
}
