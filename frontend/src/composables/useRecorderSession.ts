import { onUnmounted, ref, shallowRef } from "vue";

import {
  appendRecorderStep,
  autoRunRecorderSession,
  getRecorderSession,
  startRecorderSession,
  stopRecorderSession,
  subscribeRecorderSessionStream,
  takeRecorderScreenshot,
  type RecorderSessionOut,
  type RecorderStreamTick,
} from "@/api/recorder";

/**
 * Реактивное состояние активной сессии рекордера + SSE.
 */
export function useRecorderSession() {
  const sessionId = ref("");
  const session = shallowRef<RecorderSessionOut | null>(null);
  const streamError = ref("");
  const loading = ref(false);
  const lastTick = shallowRef<RecorderStreamTick | null>(null);
  let streamAbort: AbortController | null = null;

  async function refresh() {
    if (!sessionId.value) return;
    try {
      session.value = await getRecorderSession(sessionId.value);
    } catch (e) {
      streamError.value = e instanceof Error ? e.message : String(e);
    }
  }

  function stopStream() {
    if (streamRefreshTimer) {
      clearTimeout(streamRefreshTimer);
      streamRefreshTimer = null;
    }
    streamAbort?.abort();
    streamAbort = null;
  }

  let streamRefreshTimer: ReturnType<typeof setTimeout> | null = null;

  function startStream() {
    stopStream();
    if (!sessionId.value) return;
    streamAbort = new AbortController();
    void subscribeRecorderSessionStream(
      sessionId.value,
      (tick) => {
        lastTick.value = tick;
        if (tick.status === undefined || tick.steps === undefined) return;
        if (streamRefreshTimer) return;
        streamRefreshTimer = setTimeout(() => {
          streamRefreshTimer = null;
          void refresh();
        }, 320);
      },
      streamAbort.signal,
    ).catch((e: unknown) => {
      if ((e as Error)?.name === "AbortError") return;
      streamError.value = e instanceof Error ? e.message : String(e);
    });
  }

  async function start(targetUrl: string, mode: string, headed = true, verifyTls = true) {
    loading.value = true;
    streamError.value = "";
    stopStream();
    try {
      const out = await startRecorderSession({
        target_url: targetUrl,
        mode,
        headed,
        verify_tls: verifyTls,
      });
      sessionId.value = out.session_id;
      session.value = out;
      if (mode === "record" || mode === "both") {
        startStream();
      }
      return out;
    } finally {
      loading.value = false;
    }
  }

  async function stop() {
    if (!sessionId.value) return null;
    loading.value = true;
    try {
      stopStream();
      const out = await stopRecorderSession(sessionId.value);
      session.value = out;
      return out;
    } finally {
      loading.value = false;
    }
  }

  async function addManualStep(description: string, code: string) {
    if (!sessionId.value) return null;
    loading.value = true;
    try {
      const out = await appendRecorderStep(sessionId.value, {
        action_description: description,
        playwright_code: code,
        kind: "web_ui",
      });
      session.value = out;
      return out;
    } finally {
      loading.value = false;
    }
  }

  async function screenshot() {
    if (!sessionId.value) return null;
    return takeRecorderScreenshot(sessionId.value);
  }

  async function autoRun(headed = false) {
    if (!sessionId.value) return null;
    loading.value = true;
    try {
      return await autoRunRecorderSession(sessionId.value, { headed, verify_tls: true });
    } finally {
      loading.value = false;
      await refresh();
    }
  }

  function reset() {
    stopStream();
    sessionId.value = "";
    session.value = null;
    lastTick.value = null;
    streamError.value = "";
  }

  onUnmounted(() => {
    stopStream();
  });

  return {
    sessionId,
    session,
    streamError,
    loading,
    lastTick,
    start,
    stop,
    refresh,
    addManualStep,
    screenshot,
    autoRun,
    reset,
    startStream,
    stopStream,
  };
}
