/**
 * Сборка payload_template расписания из плоской модели формы (как на странице запуска).
 */
import type { Scenario } from "@/types/scenario";
import { defaultsFromSchema, type ParametersSchema } from "@/utils/scenarioSchema";

const CRED_KEYS = ["appid_override", "secretkey_override", "web_login_override", "web_password_override"] as const;

function credOvFromFlat(flat: Record<string, unknown>): Record<string, string> {
  const ov: Record<string, string> = {};
  for (const k of CRED_KEYS) {
    const v = String(flat[k] ?? "").trim();
    if (v) ov[k] = v;
  }
  return ov;
}

function buildBrowserStartBody(
  flat: Record<string, unknown>,
  connId: string | null,
  sdoUsage: string,
): Record<string, unknown> | null {
  if (sdoUsage !== "none" && !connId) return null;
  const base = { ...flat };
  const { dry_run, debug_screenshots, execution_mode, ...rest } = base;
  const kwargs = { ...rest } as Record<string, unknown>;
  for (const k of CRED_KEYS) {
    delete kwargs[k];
  }
  return {
    sdo_connection_id: connId,
    kwargs,
    dry_run: dry_run === true,
    debug_screenshots: debug_screenshots === true,
    execution_mode:
      execution_mode === "headless" || execution_mode === "headed" || execution_mode === "auto"
        ? execution_mode
        : "auto",
    ...credOvFromFlat(flat),
  };
}

function buildApiStartBody(flat: Record<string, unknown>, connId: string | null, sdoUsage: string): Record<string, unknown> | null {
  if (sdoUsage !== "none" && !connId) return null;
  const body: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(flat)) {
    if (!CRED_KEYS.includes(k as (typeof CRED_KEYS)[number])) body[k] = v;
  }
  return {
    sdo_connection_id: connId,
    ...body,
    ...credOvFromFlat(flat),
  };
}

/** Инициализация плоской модели и connId из сохранённого payload_template. */
export function initScheduleFormState(
  payload: Record<string, unknown>,
  schema: ParametersSchema,
  scenario: Scenario,
): { flat: Record<string, unknown>; connId: string | null } {
  const defaults = defaultsFromSchema(schema);
  const connId = typeof payload.sdo_connection_id === "string" ? payload.sdo_connection_id : null;
  const browser = scenario.scenario_type === "browser";

  const credFromPayload: Record<string, unknown> = {};
  for (const k of CRED_KEYS) {
    if (typeof payload[k] === "string") credFromPayload[k] = payload[k];
  }

  if (browser) {
    if (payload.kwargs && typeof payload.kwargs === "object") {
      const kw = payload.kwargs as Record<string, unknown>;
      const flat: Record<string, unknown> = {
        ...defaults,
        ...kw,
        dry_run: payload.dry_run === true,
        debug_screenshots: payload.debug_screenshots === true,
        execution_mode:
          payload.execution_mode === "headless" || payload.execution_mode === "headed" || payload.execution_mode === "auto"
            ? payload.execution_mode
            : "auto",
        ...credFromPayload,
      };
      return { flat, connId };
    }
    const meta = new Set<string>(["sdo_connection_id", "dry_run", "debug_screenshots", "execution_mode", ...CRED_KEYS]);
    const flat: Record<string, unknown> = { ...defaults };
    for (const [k, v] of Object.entries(payload)) {
      if (!meta.has(k)) flat[k] = v;
    }
    if ("dry_run" in payload) flat.dry_run = payload.dry_run === true;
    if ("debug_screenshots" in payload) flat.debug_screenshots = payload.debug_screenshots === true;
    if (
      payload.execution_mode === "headless" ||
      payload.execution_mode === "headed" ||
      payload.execution_mode === "auto"
    ) {
      flat.execution_mode = payload.execution_mode;
    }
    Object.assign(flat, credFromPayload);
    return { flat, connId };
  }

  const flat: Record<string, unknown> = { ...defaults };
  for (const [k, v] of Object.entries(payload)) {
    if (k === "sdo_connection_id") continue;
    flat[k] = v;
  }
  Object.assign(flat, credFromPayload);
  return { flat, connId };
}

/** Дефолты полей браузерного сценария, если в parameters_schema нет свойств (как ensureForms на странице запуска). */
export function ensureBrowserScheduleDefaults(flat: Record<string, unknown>): void {
  if (typeof flat.dry_run !== "boolean") flat.dry_run = true;
  if (typeof flat.debug_screenshots !== "boolean") flat.debug_screenshots = false;
  const mode = String(flat.execution_mode ?? "");
  if (mode !== "auto" && mode !== "headless" && mode !== "headed") flat.execution_mode = "auto";
  if (typeof flat.content_folder !== "string") flat.content_folder = "";
  if (typeof flat.scorm_directory_bundle_id !== "string") flat.scorm_directory_bundle_id = "";
  if (typeof flat.excel_filename !== "string") flat.excel_filename = "";
}

/** Тело POST /api/scenarios/{slug}/start для сохранения в payload_template. */
export function buildPayloadTemplateForSchedule(
  scenario: Scenario,
  flat: Record<string, unknown>,
  connId: string | null,
): Record<string, unknown> | null {
  const u = scenario.sdo_usage ?? "required";
  if (scenario.scenario_type === "browser") {
    return buildBrowserStartBody(flat, connId, u);
  }
  return buildApiStartBody(flat, connId, u);
}
