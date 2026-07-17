/**
 * Клиент REST API импорта Robin (бэкенд: app.api.robin_import).
 * Все запросы — один файл в multipart (поле `file`). Мультифайловый импорт — отдельная доработка бэкенда.
 */

import { apiFetch, apiUpload } from "@/api/client";

export const ROBIN_IMPORT_PATHS = {
  /** GET — список импортов */
  list: "/api/robin/import",
  /** POST multipart — валидация без сохранения */
  validate: "/api/robin/import/validate",
  /** POST multipart — импорт и запись в БД */
  import: "/api/robin/import",
  /** GET — детали одного импорта */
  detail: (importId: string) => `/api/robin/import/${encodeURIComponent(importId)}`,
  /** POST — опубликовать импорт в каталог сценариев (ScenarioDefinition) */
  promote: (importId: string) => `/api/robin/import/${encodeURIComponent(importId)}/promote`,
} as const;

export type RobinValidationIssue = {
  level: string;
  action_type: string;
  message: string;
  count: number;
};

export type RobinValidationReport = {
  compatibility_score: number;
  robot_type: string;
  total_actions: number;
  supported_count: number;
  partial_count: number;
  unsupported_count: number;
  security_findings: string[];
  issues: RobinValidationIssue[];
};

export type RobinValidateResponse = {
  filename: string;
  format: string;
  validation: RobinValidationReport;
};

export type RobinImportResponse = {
  import_id: string;
  slug: string;
  title: string;
  scenario_type: string;
  compatibility_score: number;
  generated_code: string;
  parameters_schema: Record<string, unknown>;
  validation: RobinValidationReport;
  status: string;
};

export type RobinImportListItem = {
  import_id: string;
  slug: string;
  title: string;
  source_filename: string;
  source_format: string;
  compatibility_score: number;
  robot_type: string;
  status: string;
  created_at: string;
};

export type RobinPromoteResponse = {
  slug: string;
  scenario_url: string;
  definition_id: string;
  updated: boolean;
};

function formDataWithFile(file: File): FormData {
  const fd = new FormData();
  fd.append("file", file);
  return fd;
}

/** Список последних импортов (админ). */
export async function listRobinImports(): Promise<RobinImportListItem[]> {
  const rows = await apiFetch<RobinImportListItem[]>(ROBIN_IMPORT_PATHS.list);
  return Array.isArray(rows) ? rows : [];
}

/** Проверка совместимости без сохранения в БД. */
export async function validateRobinFile(file: File): Promise<RobinValidateResponse> {
  return apiUpload<RobinValidateResponse>(ROBIN_IMPORT_PATHS.validate, formDataWithFile(file));
}

export type RobinImportOptions = {
  slug?: string;
  title?: string;
};

/** Импорт робота: один файл + опционально slug/title. */
export async function importRobinFile(file: File, options: RobinImportOptions = {}): Promise<RobinImportResponse> {
  const fd = formDataWithFile(file);
  const s = options.slug?.trim();
  const t = options.title?.trim();
  if (s) fd.append("slug", s);
  if (t) fd.append("title", t);
  return apiUpload<RobinImportResponse>(ROBIN_IMPORT_PATHS.import, fd);
}

/** Детали сохранённого импорта по id. */
export async function getRobinImport(importId: string): Promise<RobinImportResponse> {
  return apiFetch<RobinImportResponse>(ROBIN_IMPORT_PATHS.detail(importId));
}

/** Опубликовать импорт в каталог сценариев (таблица scenario_definitions). */
export async function promoteRobinImport(importId: string): Promise<RobinPromoteResponse> {
  return apiFetch<RobinPromoteResponse>(ROBIN_IMPORT_PATHS.promote(importId), { method: "POST" });
}

/** Подходит ли имя файла под импорт (.rfs / .itrobot / .txt как в бэкенде). */
export function isRobinSourceFilename(name: string): boolean {
  const lower = name.toLowerCase();
  if (lower.endsWith(".rfs")) return true;
  if (lower.endsWith(".itrobot")) return true;
  if (lower.endsWith(".txt")) return true;
  return false;
}
