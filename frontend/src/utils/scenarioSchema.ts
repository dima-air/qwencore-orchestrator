/**
 * Helpers for scenario parameters_schema (JSON Schema subset for FormRenderer).
 */

export type JsonSchemaPreset = { title: string; value: string };

export type JsonSchemaProperty = {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
  items?: JsonSchemaProperty & { properties?: Record<string, JsonSchemaProperty> };
  format?: string;
  properties?: Record<string, JsonSchemaProperty>;
  required?: string[];
  minLength?: number;
  maxLength?: number;
  minimum?: number;
  maximum?: number;
  /** Человекочитаемые подписи для enum (ключ = значение enum). */
  "x-enumLabels"?: Record<string, string>;
  /** Быстрый выбор + возможность ввести своё значение (технические строки API). */
  "x-presets"?: JsonSchemaPreset[];
  /** Не показывать в ScenarioFormRenderer (кастомные поля на форме сценария). */
  "x-uiHidden"?: boolean;
};

export type ParametersSchema = {
  type?: string;
  properties?: Record<string, JsonSchemaProperty>;
  required?: string[];
  /** Явный порядок полей; остальные ключи — в конце по алфавиту. */
  "x-propertyOrder"?: string[];
};

/** Многострочный текст: `type: string` + `format: textarea`. */
export function isTextareaString(spec: JsonSchemaProperty): boolean {
  return spec.type === "string" && spec.format === "textarea";
}

/** Пароль в форме: `type: string` + `format: password` (не пишется в аудит на бэкенде). */
export function isPasswordString(spec: JsonSchemaProperty): boolean {
  return spec.type === "string" && spec.format === "password";
}

export function isEnumString(spec: JsonSchemaProperty): boolean {
  return spec.type === "string" && Array.isArray(spec.enum) && spec.enum.length > 0;
}

export function enumStringValues(spec: JsonSchemaProperty): string[] {
  if (!Array.isArray(spec.enum)) return [];
  return spec.enum.map((x) => String(x));
}

/** Дата календарём: `type: string` + `format: date` (YYYY-MM-DD). */
export function isDateString(spec: JsonSchemaProperty): boolean {
  return spec.type === "string" && spec.format === "date";
}

export function isPresetString(spec: JsonSchemaProperty): boolean {
  return spec.type === "string" && Array.isArray(spec["x-presets"]) && spec["x-presets"].length > 0;
}

export type EnumSelectItem = { title: string; value: string };

export function enumLabeledItems(spec: JsonSchemaProperty): EnumSelectItem[] {
  const vals = enumStringValues(spec);
  const labels = spec["x-enumLabels"];
  if (!labels) return vals.map((v) => ({ title: v, value: v }));
  return vals.map((v) => ({ title: labels[v] ?? v, value: v }));
}

export function presetComboItems(spec: JsonSchemaProperty): JsonSchemaPreset[] {
  const p = spec["x-presets"];
  return Array.isArray(p) ? p : [];
}

function isObjectItemsRowField(spec: JsonSchemaProperty): boolean {
  const items = spec.items;
  if (!items || items.type !== "object" || !items.properties) return false;
  const p = items.properties;
  return !!(p.measure_id && p.end_date);
}

export function orderedPropertyKeys(schema: ParametersSchema): string[] {
  const props = schema.properties ?? {};
  const visible = (k: string) => props[k]?.["x-uiHidden"] !== true;
  const order = schema["x-propertyOrder"];
  if (Array.isArray(order) && order.length > 0) {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const k of order) {
      if (k in props && !seen.has(k) && visible(k)) {
        out.push(k);
        seen.add(k);
      }
    }
    const rest = Object.keys(props)
      .filter((k) => !seen.has(k) && visible(k))
      .sort();
    return [...out, ...rest];
  }
  const req = schema.required ?? [];
  const keys = Object.keys(props).filter(visible);
  const rest = keys.filter((k) => !req.includes(k)).sort();
  return [...req.filter((k) => k in props && visible(k)), ...rest];
}

export function defaultsFromSchema(schema: ParametersSchema): Record<string, unknown> {
  const props = schema.properties ?? {};
  const out: Record<string, unknown> = {};
  for (const [key, spec] of Object.entries(props)) {
    if ("default" in spec) {
      out[key] = spec.default;
      continue;
    }
    if (spec.type === "array") {
      out[key] = [];
      continue;
    }
    if (spec.type === "integer" || spec.type === "number") {
      out[key] = 0;
      continue;
    }
    if (isPasswordString(spec)) {
      out[key] = "";
      continue;
    }
    if (isEnumString(spec)) {
      const en = enumStringValues(spec);
      const d = spec.default;
      if (d !== undefined && d !== null && en.includes(String(d))) {
        out[key] = String(d);
      } else {
        out[key] = en[0] ?? "";
      }
      continue;
    }
    if (spec.type === "string") {
      if (isDateString(spec) && !("default" in spec)) {
        out[key] = "";
        continue;
      }
      out[key] = "";
      continue;
    }
    if (spec.type === "boolean") {
      out[key] = false;
      continue;
    }
    out[key] = null;
  }
  return out;
}

export function parseIdsText(s: string): number[] {
  const parts = s.split(/[\s,;]+/).filter(Boolean);
  const out: number[] = [];
  for (const p of parts) {
    const n = Number(p);
    if (Number.isInteger(n) && n > 0) out.push(n);
  }
  return out;
}

export type ProdlenieRow = { measure_id: number; end_date: string };

export function parseProdlenieLines(s: string): ProdlenieRow[] {
  const out: ProdlenieRow[] = [];
  for (const line of s
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)) {
    const parts = line.split(/[\s,;]+/).filter(Boolean);
    if (parts.length < 2) continue;
    const id = Number(parts[0]);
    const d = parts[1];
    if (!Number.isInteger(id) || id < 1) continue;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) continue;
    out.push({ measure_id: id, end_date: d });
  }
  return out;
}

export function intArrayToMultiline(v: unknown): string {
  if (!Array.isArray(v)) return "";
  return v.map((x) => String(x)).join("\n");
}

export function prodlenieRowsToText(v: unknown): string {
  if (!Array.isArray(v)) return "";
  const rows = v as ProdlenieRow[];
  return rows.map((r) => `${r.measure_id} ${r.end_date}`).join("\n");
}

export function fieldLabel(key: string, spec: JsonSchemaProperty): string {
  if (spec.title) return spec.title;
  return key;
}

export function isArrayOfIntegers(spec: JsonSchemaProperty): boolean {
  return spec.type === "array" && spec.items?.type === "integer";
}

export function isRowsField(spec: JsonSchemaProperty): boolean {
  return spec.type === "array" && isObjectItemsRowField(spec);
}

export function getIntArray(model: Record<string, unknown>, key: string): number[] {
  const v = model[key];
  if (!Array.isArray(v)) return [];
  return v.filter((x): x is number => typeof x === "number" && Number.isInteger(x) && x > 0);
}

export function getProdlenieRows(model: Record<string, unknown>, key: string): ProdlenieRow[] {
  const v = model[key];
  if (!Array.isArray(v)) return [];
  const out: ProdlenieRow[] = [];
  for (const row of v) {
    if (!row || typeof row !== "object") continue;
    const r = row as Record<string, unknown>;
    const mid = r.measure_id;
    const ed = r.end_date;
    if (typeof mid !== "number" || !Number.isInteger(mid) || mid < 1) continue;
    if (typeof ed !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(ed)) continue;
    out.push({ measure_id: mid, end_date: ed });
  }
  return out;
}
