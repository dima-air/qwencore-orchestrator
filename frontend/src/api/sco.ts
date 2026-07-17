/**
 * @file sco.ts
 * @description Клиент API модуля «Дашборд СЦО» (/api/sco/*).
 * @dependencies ./client
 * @created 2026-03-30
 */

import { apiFetch, apiUpload } from "./client";

function scoQs(params: Record<string, string | number | boolean | undefined | null>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    u.set(k, String(v));
  }
  const s = u.toString();
  return s ? `?${s}` : "";
}

export type ScoPeriodGranularity = "week" | "month" | "quarter" | "year";

/** Статус подключения АИХ ИТ для СЦО (`GET /api/sco/aihit-connection-status`). */
export type ScoAihitConnectionStatus = {
  source: "database" | "env";
  name: string | null;
  base_url: string | null;
  username: string | null;
  is_default: boolean;
  is_active: boolean;
  verify_tls?: boolean;
  note?: string;
};

export type ScoPeriodItem = {
  id: string;
  week_id?: number;
  week_ids?: number[];
  label: string;
  start_date: string;
  end_date: string;
  has_data: boolean;
};

export async function scoGetOverview(period?: string | null): Promise<Record<string, unknown>> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch<Record<string, unknown>>(`/api/sco/overview${q}`);
}

export async function scoGetPeriods(granularity: ScoPeriodGranularity = "week"): Promise<{
  periods: ScoPeriodItem[];
  granularity: string;
}> {
  return apiFetch(`/api/sco/periods?granularity=${encodeURIComponent(granularity)}`);
}

export async function scoGetQuality(period?: string | null): Promise<Record<string, unknown>> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch<Record<string, unknown>>(`/api/sco/quality${q}`);
}

export async function scoGetQuantity(period?: string | null): Promise<Record<string, unknown>> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch<Record<string, unknown>>(`/api/sco/quantity${q}`);
}

/** Имена метрик для `GET /api/sco/trends` (см. backend `TREND_METRICS`). */
export type ScoTrendMetric =
  | "total_flow"
  | "automation_pct"
  | "digital_pct"
  | "robots_pct"
  | "chatbots_pct"
  | "asoz_pct"
  | "not_asoz_pct"
  | "self_pct"
  | "quality_level_pct"
  | "avg_resolution_time_hours"
  | "timeliness_pct"
  | "operativity_pct"
  | "independence_pct"
  | "complaints"
  | "returns"
  | "excellent_count"
  | "good_count"
  | "bad_count";

export type ScoTrendPoint = {
  week_id: number;
  label: string;
  start_date: string;
  value: number | null;
};

export async function scoGetTrends(params: {
  metric: ScoTrendMetric;
  weeks?: number;
  period?: string | null;
}): Promise<{ metric: string; data: ScoTrendPoint[] }> {
  const q = scoQs({
    metric: params.metric,
    weeks: params.weeks ?? 12,
    period: params.period ?? undefined,
  });
  return apiFetch(`/api/sco/trends${q}`);
}

export type ScoQualityGroup = {
  group: string;
  total_plan?: number | null;
  total_fact?: number | null;
  quality_fact?: number | null;
  timeliness_fact?: number | null;
  operativity_fact?: number | null;
  quality_status?: string;
  timeliness_status?: string;
  operativity_status?: string;
};

/** Справочник рабочих групп (`GET /api/sco/groups`). */
export type ScoGroupRegistryRow = {
  name: string;
  source: string;
  enabled: boolean;
  is_new: boolean;
  first_seen_at: string | null;
};

export async function scoGetGroups(): Promise<ScoGroupRegistryRow[]> {
  return apiFetch<ScoGroupRegistryRow[]>("/api/sco/groups");
}

export async function scoGetGroupsNewCount(): Promise<{ count: number }> {
  return apiFetch("/api/sco/groups/new-count");
}

export async function scoPutGroupEnabled(name: string, enabled: boolean): Promise<{ ok: boolean }> {
  const enc = encodeURIComponent(name);
  return apiFetch(`/api/sco/groups/${enc}`, { method: "PUT", json: { enabled } });
}

export async function scoPostGroupsAcknowledge(): Promise<{ acknowledged: number }> {
  return apiFetch("/api/sco/groups/acknowledge", { method: "POST" });
}

export async function scoPostGroupsToggleAll(enabled: boolean): Promise<{ updated: number }> {
  return apiFetch("/api/sco/groups/toggle-all", { method: "POST", json: { enabled } });
}

export async function scoDeleteGroup(name: string): Promise<{ ok: boolean }> {
  const enc = encodeURIComponent(name);
  return apiFetch(`/api/sco/groups/${enc}`, { method: "DELETE" });
}

export async function scoGetQualityTyped(
  period?: string | null,
): Promise<{ groups: ScoQualityGroup[]; period: string | null }> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch(`/api/sco/quality${q}`);
}

/** Агрегаты по `ScoQualityExtended` (оценки, жалобы, возвраты). */
export type ScoQualityExtendedGroup = {
  group: string;
  opened: number | null;
  violated_ks: number | null;
  completed: number | null;
  complaint: number | null;
  returned: number | null;
  bad: number | null;
  good: number | null;
  excellent: number | null;
  thanks: number | null;
  timeliness_fact?: number | null;
  operativity_fact?: number | null;
  independence_fact?: number | null;
};

export async function scoGetQualityExtended(
  period?: string | null,
): Promise<{ groups: ScoQualityExtendedGroup[]; period: string | null }> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch(`/api/sco/quality-extended${q}`);
}

export async function scoGetDigitalServicesTyped(period?: string | null): Promise<{
  digital_pct?: number | null;
  robots_pct?: number | null;
  chatbots_pct?: number | null;
  asoz_pct?: number | null;
  not_asoz_pct?: number | null;
  independence_pct?: number | null;
  daily?: Record<string, unknown>[];
}> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch(`/api/sco/digital-services${q}`);
}

export async function scoGetDigitalServices(period?: string | null): Promise<Record<string, unknown>> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch<Record<string, unknown>>(`/api/sco/digital-services${q}`);
}

export async function scoChat(message: string): Promise<{ reply: string }> {
  return apiFetch(`/api/sco/ai/chat`, { method: "POST", json: { message } });
}

export async function scoSummary(period?: string | null): Promise<{ summary: string }> {
  const q = period ? `?period=${encodeURIComponent(period)}` : "";
  return apiFetch<{ summary: string }>(`/api/sco/ai/summary${q}`);
}

export async function scoGetSettings(): Promise<Record<string, string>> {
  return apiFetch(`/api/sco/settings`);
}

export async function scoGetAihitConnectionStatus(): Promise<ScoAihitConnectionStatus> {
  return apiFetch(`/api/sco/aihit-connection-status`);
}

export async function scoPutSettings(settings: Record<string, string>): Promise<Record<string, string>> {
  return apiFetch(`/api/sco/settings`, { method: "PUT", json: { settings } });
}

export type ScoSyncStatus = {
  job_id: number | null;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string | null;
  total_days: number;
  processed_days: number;
  days_loaded: number;
  days_skipped: number;
  progress_pct: number;
  errors: unknown[];
  success: boolean;
  failed_dates: string[];
  phase: string;
  retry_of_job_id: number | null;
  start_date: string | null;
  end_date: string | null;
};

export async function scoGetSyncStatus(): Promise<ScoSyncStatus> {
  return apiFetch("/api/sco/sync/status");
}

export async function scoGetSyncGaps(): Promise<{
  gaps: string[];
  total: number;
  from: string;
  to: string;
  last_existing_date: string | null;
  first_missing: string | null;
  last_missing: string | null;
}> {
  return apiFetch("/api/sco/sync/gaps");
}

export async function scoPostSync(params?: { start_date?: string; end_date?: string }): Promise<{
  message: string;
  status: string;
}> {
  return apiFetch(`/api/sco/sync${scoQs(params ?? {})}`, { method: "POST" });
}

export async function scoPostSyncRetry(jobId?: number | null): Promise<{ message: string; status: string }> {
  return apiFetch(`/api/sco/sync/retry${scoQs({ job_id: jobId ?? undefined })}`, { method: "POST" });
}

export async function scoPostSyncInterrupt(jobId: number): Promise<{ ok: boolean; message: string }> {
  return apiFetch(`/api/sco/sync/interrupt${scoQs({ job_id: jobId })}`, { method: "POST" });
}

export async function scoPostSyncAuto24h(params?: {
  start_date?: string;
  end_date?: string;
  duration_hours?: number;
  interval_minutes?: number;
}): Promise<{ message: string; status: string }> {
  return apiFetch(`/api/sco/sync/auto-24h${scoQs(params ?? {})}`, { method: "POST" });
}

export async function scoPostSyncOvernight(params?: {
  duration_hours?: number;
  interval_minutes?: number;
}): Promise<{ message: string; status: string }> {
  return apiFetch(`/api/sco/sync/overnight${scoQs(params ?? {})}`, { method: "POST" });
}

export async function scoPostSyncQuality(params?: { start_date?: string; end_date?: string }): Promise<{
  message: string;
  status: string;
}> {
  return apiFetch(`/api/sco/sync/quality${scoQs(params ?? {})}`, { method: "POST" });
}

export async function scoGetSyncQualityStatus(): Promise<ScoSyncStatus> {
  return apiFetch("/api/sco/sync/quality/status");
}

export async function scoDeleteQualityCache(year?: number | null): Promise<{
  ok: boolean;
  deleted: number;
  message: string;
}> {
  return apiFetch(`/api/sco/sync/quality/cache${scoQs({ year: year ?? undefined })}`, { method: "DELETE" });
}

export async function scoGetSyncTestConnection(): Promise<Record<string, unknown>> {
  return apiFetch("/api/sco/sync/test-connection");
}

export async function scoGetSyncQualityTestConnection(): Promise<Record<string, unknown>> {
  return apiFetch("/api/sco/sync/quality/test-connection");
}

export async function scoPostImport(skipItogo = true): Promise<{ imported: unknown[]; count: number }> {
  return apiFetch(`/api/sco/import?skip_itogo=${skipItogo ? "true" : "false"}`, { method: "POST" });
}

export async function scoUploadExcel(file: File): Promise<{ filename: string; type: string; status: string }> {
  const fd = new FormData();
  fd.append("file", file);
  return apiUpload("/api/sco/upload", fd);
}
