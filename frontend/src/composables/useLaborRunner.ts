/**
 * @file useLaborRunner.ts
 * @description: API учёта трудозатрат и SSE прогресса Celery.
 * @created: 2026-03-28
 */

import { ref } from "vue";

import { apiFetch, openAuthorizedEventStream } from "@/api/client";

export type LaborChange = { recordid: string; title: string };

export type LaborChangesPayload = {
  items: LaborChange[];
  last_fetched_at: string | null;
};

export function useLaborRunner() {
  const loading = ref(false);
  const err = ref("");
  const progressPct = ref(0);
  const progressMsg = ref("");

  async function fetchChanges(
    esppConnectionId: string,
    opts?: { silent?: boolean },
  ): Promise<LaborChangesPayload> {
    if (!opts?.silent) {
      loading.value = true;
    }
    err.value = "";
    try {
      const q = new URLSearchParams({
        espp_connection_id: esppConnectionId,
      });
      const res = await apiFetch<{ items: LaborChange[]; last_fetched_at?: string | null }>(
        `/api/labor/changes?${q.toString()}`,
      );
      return {
        items: res.items,
        last_fetched_at: res.last_fetched_at ?? null,
      };
    } catch (e) {
      err.value = e instanceof Error ? e.message : String(e);
      return { items: [], last_fetched_at: null };
    } finally {
      if (!opts?.silent) {
        loading.value = false;
      }
    }
  }

  async function refreshChanges(esppConnectionId: string): Promise<LaborChangesPayload> {
    loading.value = true;
    err.value = "";
    try {
      const q = new URLSearchParams({
        espp_connection_id: esppConnectionId,
      });
      const res = await apiFetch<{ items: LaborChange[]; last_fetched_at?: string | null }>(
        `/api/labor/changes/refresh?${q.toString()}`,
        { method: "POST" },
      );
      return {
        items: res.items,
        last_fetched_at: res.last_fetched_at ?? null,
      };
    } catch (e) {
      err.value = e instanceof Error ? e.message : String(e);
      return { items: [], last_fetched_at: null };
    } finally {
      loading.value = false;
    }
  }

  async function preview(body: {
    catalog_type: string;
    subprocess_name?: string;
    process_name?: string;
    process_names?: string[];
    work_counts?: Record<string, number>;
    system_name?: string | null;
    system_type?: string | null;
    system_task_counts?: Record<string, number>;
  }): Promise<{ planned: Record<string, unknown>[]; total_orders: number } | null> {
    loading.value = true;
    err.value = "";
    try {
      return await apiFetch("/api/labor/preview", { method: "POST", json: body });
    } catch (e) {
      err.value = e instanceof Error ? e.message : String(e);
      return null;
    } finally {
      loading.value = false;
    }
  }

  async function execute(body: {
    espp_connection_id: string;
    executor_id: string;
    change_recordid: string;
    catalog_type: string;
    subprocess_name?: string;
    process_name?: string;
    process_names?: string[];
    work_counts?: Record<string, number>;
    system_name?: string | null;
    system_type?: string | null;
    system_task_counts?: Record<string, number>;
  }): Promise<{ batch_id: string; task_id: string; orders_created: number } | null> {
    loading.value = true;
    err.value = "";
    try {
      return await apiFetch("/api/labor/execute", { method: "POST", json: body });
    } catch (e) {
      err.value = e instanceof Error ? e.message : String(e);
      return null;
    } finally {
      loading.value = false;
    }
  }

  async function streamTask(
    taskId: string,
    onDone: () => void,
    signal?: AbortSignal,
  ): Promise<void> {
    progressPct.value = 0;
    progressMsg.value = "";
    await openAuthorizedEventStream(
      `/api/tasks/${encodeURIComponent(taskId)}/stream`,
      (data) => {
        try {
          const j = JSON.parse(data) as {
            pct?: number;
            message?: string;
            done?: boolean;
            error?: string;
            result?: unknown;
          };
          if (typeof j.pct === "number") progressPct.value = j.pct;
          if (j.message) progressMsg.value = j.message;
          if (j.done) onDone();
        } catch {
          /* ignore */
        }
      },
      signal,
    );
  }

  return {
    loading,
    err,
    progressPct,
    progressMsg,
    fetchChanges,
    refreshChanges,
    preview,
    execute,
    streamTask,
  };
}
