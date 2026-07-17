/**
 * @file useActivityPing.ts
 * @description Периодический ping активности сессии для модуля мониторинга (аналог VisitActivityPing).
 * @dependencies vue, api/client
 * @created 2026-03-27
 */

import { onMounted, onUnmounted } from "vue";

import { apiFetch, getToken } from "@/api/client";

const INTERVAL_MS = 120_000;

export function useActivityPing() {
  let timer: ReturnType<typeof setInterval> | null = null;

  async function ping() {
    if (!getToken()) return;
    try {
      await apiFetch<{ ok?: boolean }>("/api/activity/ping", { method: "POST", json: {} });
    } catch {
      /* сеть / 401 — не блокируем UI */
    }
  }

  onMounted(() => {
    void ping();
    timer = setInterval(() => void ping(), INTERVAL_MS);
  });

  onUnmounted(() => {
    if (timer) clearInterval(timer);
    timer = null;
  });
}
