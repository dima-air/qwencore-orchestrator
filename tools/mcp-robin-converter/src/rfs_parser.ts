/**
 * @file rfs_parser.ts
 * @description Парсер XML .rfs (Robin Studio) → дерево действий и переменные.
 * @dependencies: fast-xml-parser, node:fs
 * @created: 2026-03-25
 */

import { readFileSync } from "node:fs";

import { XMLParser } from "fast-xml-parser";

export interface RfsVariable {
  guid: string;
  name: string;
  robin_type: string;
  value: string;
}

export interface RfsAction {
  type: string;
  name: string;
  guid: string;
  exclude: boolean;
  properties: Record<string, string>;
  children: RfsAction[];
}

function attr(obj: unknown, key: string): string {
  if (!obj || typeof obj !== "object") return "";
  const prefix = `@_${key}`;
  const o = obj as Record<string, unknown>;
  const v = o[prefix];
  return v === undefined || v === null ? "" : String(v);
}

function textVal(v: unknown): string {
  if (v === undefined || v === null) return "";
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
  if (typeof v === "object" && v !== null && "#text" in v) {
    const t = (v as Record<string, unknown>)["#text"];
    return t === undefined ? "" : String(t);
  }
  return "";
}

/** Плоские текстовые поля из узла Properties. */
function flattenProperties(props: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!props || typeof props !== "object") return out;
  const o = props as Record<string, unknown>;
  for (const [k, v] of Object.entries(o)) {
    if (k.startsWith("@_")) continue;
    const s = textVal(v);
    if (s !== "") out[k] = s;
  }
  return out;
}

function isActionTag(tag: string): boolean {
  return tag.includes(".") && !tag.startsWith("#");
}

function listToItems(listVal: unknown): Array<{ tag: string; body: unknown }> {
  if (!listVal || typeof listVal !== "object") return [];
  const o = listVal as Record<string, unknown>;
  const out: Array<{ tag: string; body: unknown }> = [];
  for (const [tag, body] of Object.entries(o)) {
    if (tag === "#text") continue;
    if (Array.isArray(body)) {
      for (const b of body) out.push({ tag, body: b });
    } else {
      out.push({ tag, body });
    }
  }
  return out;
}

function parseActionNode(tag: string, body: unknown): RfsAction | null {
  if (!body || typeof body !== "object") return null;
  const b = body as Record<string, unknown>;
  const exclude = attr(b, "Exclude").toLowerCase() === "true";
  const guid = attr(b, "GUID");
  const name = attr(b, "Name");
  const props = flattenProperties(b.Properties);
  let children: RfsAction[] = [];
  if (b.List) {
    children = listToItems(b.List)
      .filter((x) => isActionTag(x.tag))
      .map((x) => parseActionNode(x.tag, x.body))
      .filter((x): x is RfsAction => x !== null);
  }
  return {
    type: tag,
    name,
    guid,
    exclude,
    properties: props,
    children,
  };
}

function parseVariablesSection(robot: Record<string, unknown>): RfsVariable[] {
  const vars: RfsVariable[] = [];
  const section = robot.Variables as Record<string, unknown> | undefined;
  if (!section?.List) return vars;
  const items = listToItems(section.List);
  for (const { tag, body } of items) {
    if (!body || typeof body !== "object") continue;
    const b = body as Record<string, unknown>;
    const guid = attr(b, "GUID");
    const name = attr(b, "Name");
    const val = textVal(b.Value);
    vars.push({ guid, name, robin_type: tag, value: val });
  }
  return vars;
}

function findRootActions(robot: Record<string, unknown>): RfsAction[] {
  const schema = robot.Schema as Record<string, unknown> | undefined;
  if (!schema) return [];
  const seqKey = Object.keys(schema).find((k) => k.includes("Sequence"));
  if (!seqKey) return [];
  const seq = schema[seqKey] as Record<string, unknown> | undefined;
  if (!seq?.List) return [];
  return listToItems(seq.List)
    .filter((x) => isActionTag(x.tag))
    .map((x) => parseActionNode(x.tag, x.body))
    .filter((x): x is RfsAction => x !== null);
}

export interface ParseRfsResult {
  variables: RfsVariable[];
  /** Корневые шаги; узлы с ``Exclude=\"true\"`` помечены ``exclude: true`` (дети сохраняются). */
  actions: RfsAction[];
}

export function parseRfsFile(filePath: string): ParseRfsResult {
  const xml = readFileSync(filePath, "utf-8");
  const parser = new XMLParser({
    ignoreAttributes: false,
    attributeNamePrefix: "@_",
    textNodeName: "#text",
    trimValues: true,
  });
  const doc = parser.parse(xml) as Record<string, unknown>;
  const robot = doc.Robot as Record<string, unknown>;
  if (!robot) {
    throw new Error("Некорректный .rfs: нет корня Robot");
  }
  const variables = parseVariablesSection(robot);
  const actions = findRootActions(robot);
  return { variables, actions };
}
