/**
 * Клиент API рекордера Playwright (backend: app.api.recorder).
 */

import { apiFetch, openAuthorizedEventStream } from "@/api/client";

export const RECORDER_PATHS = {
  list: "/api/recorder/sessions",
  start: "/api/recorder/sessions/start",
  detail: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}`,
  delete: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}`,
  steps: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/steps`,
  stepAt: (sessionId: string, index: number) =>
    `/api/recorder/sessions/${encodeURIComponent(sessionId)}/steps/${index}`,
  stop: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/stop`,
  analyzeSession: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/analyze`,
  analyzeUrl: "/api/recorder/analyze",
  screenshot: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/screenshot`,
  executeStep: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/execute-step`,
  autoRun: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/auto-run`,
  saveScenario: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/save-as-scenario`,
  artifact: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/artifact`,
  builderDraft: (sessionId: string) =>
    `/api/recorder/sessions/${encodeURIComponent(sessionId)}/builder-draft`,
  stream: (sessionId: string) => `/api/recorder/sessions/${encodeURIComponent(sessionId)}/stream`,
} as const;

export type RecorderRecordedStep = {
  action_description?: string;
  playwright_code?: string;
  kind?: string;
  ts?: string;
};

export type RecorderSessionOut = {
  id: string;
  session_id: string;
  target_url: string;
  status: string;
  mode: string;
  recorded_steps: RecorderRecordedStep[] | null;
  page_analysis: Record<string, unknown> | null;
  generated_code: string | null;
  suggested_schema: Record<string, unknown> | null;
  saved_scenario_id: string | null;
  saved_scenario_slug?: string | null;
  saved_scenario_title?: string | null;
  recording_artifact?: Record<string, unknown> | null;
  started_at: string | null;
  stopped_at: string | null;
  screenshots?: { ts?: string; base64?: string; step_index?: number | null }[] | null;
  total_steps?: number;
  error_message?: string | null;
  browser_pid?: number | null;
};

export type RecorderSessionListItem = {
  id: string;
  session_id: string;
  target_url: string;
  status: string;
  mode: string;
  total_steps: number;
  started_at: string | null;
};

export type RecorderStreamTick = {
  event?: string;
  status: string;
  steps: number;
  total_steps?: number;
  last_step?: RecorderRecordedStep | null;
  error?: string;
};

export type StartSessionBody = {
  target_url: string;
  mode: string;
  headed?: boolean;
  verify_tls?: boolean;
};

export async function listRecorderSessions(
  limit = 50,
  offset = 0,
): Promise<RecorderSessionListItem[]> {
  const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  const rows = await apiFetch<RecorderSessionListItem[]>(`${RECORDER_PATHS.list}?${q}`);
  return Array.isArray(rows) ? rows : [];
}

export async function startRecorderSession(body: StartSessionBody): Promise<RecorderSessionOut> {
  return apiFetch<RecorderSessionOut>(RECORDER_PATHS.start, {
    method: "POST",
    json: {
      target_url: body.target_url,
      mode: body.mode,
      headed: body.headed ?? true,
      verify_tls: body.verify_tls ?? true,
    },
  });
}

export async function getRecorderSession(sessionId: string): Promise<RecorderSessionOut> {
  return apiFetch<RecorderSessionOut>(RECORDER_PATHS.detail(sessionId));
}

export async function deleteRecorderSession(sessionId: string): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(RECORDER_PATHS.delete(sessionId), { method: "DELETE" });
}

export async function appendRecorderStep(
  sessionId: string,
  step: { action_description?: string; playwright_code?: string; kind?: string },
): Promise<RecorderSessionOut> {
  return apiFetch<RecorderSessionOut>(RECORDER_PATHS.steps(sessionId), {
    method: "POST",
    json: step,
  });
}

export async function removeRecorderStep(sessionId: string, stepIndex: number): Promise<RecorderSessionOut> {
  return apiFetch<RecorderSessionOut>(RECORDER_PATHS.stepAt(sessionId, stepIndex), { method: "DELETE" });
}

export async function stopRecorderSession(sessionId: string): Promise<RecorderSessionOut> {
  return apiFetch<RecorderSessionOut>(RECORDER_PATHS.stop(sessionId), { method: "POST" });
}

export async function takeRecorderScreenshot(
  sessionId: string,
  options?: { persist?: boolean; full_page?: boolean },
): Promise<{ image: string; timestamp: string }> {
  return apiFetch<{ image: string; timestamp: string }>(RECORDER_PATHS.screenshot(sessionId), {
    method: "POST",
    json: { persist: options?.persist ?? true, full_page: options?.full_page ?? false },
  });
}

export async function executeRecorderStep(sessionId: string, playwrightCode: string): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(RECORDER_PATHS.executeStep(sessionId), {
    method: "POST",
    json: { playwright_code: playwrightCode },
  });
}

export type RecorderAutoRunResultRow = {
  step_index: number;
  ok: boolean;
  action?: string;
  error?: string;
  has_screenshot?: boolean;
};

export type RecorderAutoRunResponse = {
  ok: boolean;
  results: RecorderAutoRunResultRow[];
  steps_total: number;
  steps_played: number;
};

export async function autoRunRecorderSession(
  sessionId: string,
  options?: { headed?: boolean; verify_tls?: boolean },
): Promise<RecorderAutoRunResponse> {
  return apiFetch<RecorderAutoRunResponse>(RECORDER_PATHS.autoRun(sessionId), {
    method: "POST",
    json: { headed: options?.headed ?? false, verify_tls: options?.verify_tls ?? true },
  });
}

export async function analyzeSessionUrl(sessionId: string, url?: string, verifyTls = true): Promise<RecorderSessionOut> {
  return apiFetch<RecorderSessionOut>(RECORDER_PATHS.analyzeSession(sessionId), {
    method: "POST",
    json: url ? { url, verify_tls: verifyTls } : { verify_tls: verifyTls },
  });
}

export async function saveRecorderAsScenario(
  sessionId: string,
  slug?: string,
  title?: string,
): Promise<{ scenario_id: string; slug: string; title: string }> {
  return apiFetch<{ scenario_id: string; slug: string; title: string }>(RECORDER_PATHS.saveScenario(sessionId), {
    method: "POST",
    json: { slug: slug?.trim() || undefined, title: title?.trim() || undefined },
  });
}

export async function getRecorderArtifact(sessionId: string): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(RECORDER_PATHS.artifact(sessionId));
}

export async function putRecorderArtifact(
  sessionId: string,
  body: {
    ui_notes?: string;
    candidate_parameters?: Record<string, unknown>;
    playback_reports?: unknown[];
    steps_enriched?: Record<string, unknown>[];
  },
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(RECORDER_PATHS.artifact(sessionId), {
    method: "PUT",
    json: body,
  });
}

export type RecorderBuilderDraft = {
  session_id: string;
  suggested_slug: string;
  title: string;
  scenario_type: string;
  definition_json: Record<string, unknown>;
  compiled_python: string;
  parameters_schema: Record<string, unknown>;
};

export async function getRecorderBuilderDraft(sessionId: string): Promise<RecorderBuilderDraft> {
  return apiFetch<RecorderBuilderDraft>(RECORDER_PATHS.builderDraft(sessionId));
}

/**
 * SSE поток сессии (fetch + Authorization). Вызывает onTick для каждого JSON-события.
 */
export async function subscribeRecorderSessionStream(
  sessionId: string,
  onTick: (data: RecorderStreamTick) => void,
  signal?: AbortSignal,
): Promise<void> {
  await openAuthorizedEventStream(
    RECORDER_PATHS.stream(sessionId),
    (raw) => {
      try {
        const j = JSON.parse(raw) as RecorderStreamTick;
        onTick(j);
      } catch {
        /* ignore */
      }
    },
    signal,
  );
}
