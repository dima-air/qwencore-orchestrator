import { apiFetch } from "@/api/client";

export interface BuilderSavePayload {
  slug: string;
  title: string;
  scenario_type?: string;
  category?: string;
  definition_json?: Record<string, unknown>;
  compiled_python?: string;
  parameters_schema?: Record<string, unknown>;
  description?: string;
  /** ISO-8601 `updated_at` с последней загрузки/сохранения — optimistic lock при обновлении. */
  expected_updated_at?: string;
}

export interface BuilderSaveResult {
  scenario_id: string;
  slug: string;
  title: string;
  url: string;
  message: string;
  security_warnings: string[];
  updated_at: string;
}

export interface BuilderCompilePayload {
  definition_json?: Record<string, unknown>;
  title?: string;
  scenario_type?: "api" | "browser" | "hybrid";
}

export interface BuilderCompileResult {
  python: string;
}

export interface BuilderScenarioItem {
  scenario_id: string;
  slug: string;
  title: string;
  scenario_type: string;
  category: string;
  version: string;
  updated_at: string | null;
  has_code: boolean;
}

export function builderSave(payload: BuilderSavePayload): Promise<BuilderSaveResult> {
  return apiFetch("/api/scenarios/builder/save", {
    method: "POST",
    json: payload,
  }) as Promise<BuilderSaveResult>;
}

/** Серверная компиляция графа в Python (должна совпадать с локальным buildPython). */
export function builderCompile(payload: BuilderCompilePayload): Promise<BuilderCompileResult> {
  return apiFetch("/api/scenarios/builder/compile", {
    method: "POST",
    json: payload,
  }) as Promise<BuilderCompileResult>;
}

export function builderList(): Promise<BuilderScenarioItem[]> {
  return apiFetch("/api/scenarios/builder/scenarios") as Promise<BuilderScenarioItem[]>;
}

export interface BuilderLoadResult {
  slug: string;
  title: string;
  description: string;
  scenario_type: string;
  category: string;
  version: string;
  updated_at: string;
  definition_json: Record<string, unknown> | null;
  compiled_python: string | null;
  parameters_schema: Record<string, unknown> | null;
}

export function builderLoad(slug: string): Promise<BuilderLoadResult> {
  return apiFetch(`/api/scenarios/builder/load/${encodeURIComponent(slug)}`) as Promise<BuilderLoadResult>;
}

export function builderValidateCode(
  code: string,
): Promise<{ is_safe: boolean; violations: string[]; warnings: string[] }> {
  return apiFetch("/api/scenarios/builder/validate-code", {
    method: "POST",
    json: { code },
  }) as Promise<{ is_safe: boolean; violations: string[]; warnings: string[] }>;
}

export function builderDelete(slug: string): Promise<void> {
  return apiFetch(`/api/scenarios/builder/${encodeURIComponent(slug)}`, {
    method: "DELETE",
  }) as Promise<void>;
}

export interface BuilderDebugRunPayload {
  definition_json?: Record<string, unknown>;
  title?: string;
  scenario_type?: "api" | "browser" | "hybrid";
  kwargs?: Record<string, unknown>;
  sdo_connection_id?: string | null;
  dry_run?: boolean;
  debug_screenshots?: boolean;
  execution_mode?: "headless" | "headed" | "auto";
  appid_override?: string | null;
  secretkey_override?: string | null;
  web_login_override?: string | null;
  web_password_override?: string | null;
  /** Таймаут навигации/действий Playwright (мс), по умолчанию 120000 на сервере */
  navigation_timeout_ms?: number | null;
}

export interface TaskStartedPayload {
  task_id: string;
  scenario_run_id: string | null;
  scenario_slug?: string | null;
}

/** Черновик отладки + постановка в Celery (прогресс: GET /api/tasks/{task_id}/stream). */
export function builderDebugRun(payload: BuilderDebugRunPayload): Promise<TaskStartedPayload> {
  return apiFetch("/api/scenarios/builder/debug-run", {
    method: "POST",
    json: payload,
  }) as Promise<TaskStartedPayload>;
}

export interface PythonImportPayload {
  slug: string;
  title: string;
  description?: string;
  compiled_python: string;
  scenario_type?: string;
  category?: string;
  parameters_schema?: Record<string, unknown>;
  /** Подсказки каталога / guide (если не задано — генерирует сервер). */
  ui_meta?: Record<string, unknown>;
  skip_security_check?: boolean;
}

export interface PythonImportResult {
  scenario_id: string;
  slug: string;
  title: string;
  url: string;
  message: string;
  security_warnings: string[];
}

/** Импорт готового Python как динамического сценария (замена роботов / standalone-скрипты). */
export function importPythonScenario(payload: PythonImportPayload): Promise<PythonImportResult> {
  return apiFetch("/api/scenarios/import-python", {
    method: "POST",
    json: payload,
  }) as Promise<PythonImportResult>;
}

/** LLM: автозаполнение полей и предпросмотр кода (требует python_import.llm_enabled в настройках). */
export interface PythonImportAnalyzePayload {
  source_code: string;
  filename?: string | null;
}

export interface PythonImportAnalyzeResult {
  suggested_slug: string;
  suggested_title: string;
  suggested_description: string;
  suggested_scenario_type: "api" | "browser" | "hybrid";
  suggested_parameters_schema: Record<string, unknown>;
  suggested_kwargs_example: Record<string, unknown>;
  suggested_ui_meta: Record<string, unknown>;
  rewritten_python_preview: string;
  llm_findings: string[];
  prompt_version: string;
  llm_provider: string;
  truncated: boolean;
  truncation_note: string;
}

export function analyzePythonImport(payload: PythonImportAnalyzePayload): Promise<PythonImportAnalyzeResult> {
  return apiFetch("/api/scenarios/import-python/analyze", {
    method: "POST",
    json: payload,
  }) as Promise<PythonImportAnalyzeResult>;
}

export interface PythonImportDebugResult {
  syntax_ok: boolean;
  syntax_error: string | null;
  security_is_safe: boolean;
  security_violations: string[];
  security_warnings: string[];
  llm_debug_report: string;
  ready_for_import: boolean;
  ready_blockers: string[];
  prompt_version: string;
  llm_provider: string;
}

export function debugPythonImportLlm(payload: {
  compiled_python: string;
  kwargs_sample?: Record<string, unknown>;
}): Promise<PythonImportDebugResult> {
  return apiFetch("/api/scenarios/import-python/debug-llm", {
    method: "POST",
    json: payload,
  }) as Promise<PythonImportDebugResult>;
}
