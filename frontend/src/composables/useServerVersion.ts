import { onMounted, ref, type Ref } from "vue";

import { apiFetch } from "@/api/client";

let shared: Promise<string | null> | null = null;

function loadServerVersion(): Promise<string | null> {
  if (!shared) {
    shared = apiFetch<{ version?: string }>("/api/health")
      .then((r) => (typeof r.version === "string" ? r.version : null))
      .catch(() => null);
  }
  return shared;
}

/** Версия API из GET /api/health (кэш на сессию; без JWT). */
export function useServerVersion(): {
  serverVersion: Ref<string | null>;
  versionReady: Ref<boolean>;
} {
  const serverVersion = ref<string | null>(null);
  const versionReady = ref(false);
  onMounted(() => {
    void loadServerVersion().then((v) => {
      serverVersion.value = v;
      versionReady.value = true;
    });
  });
  return { serverVersion, versionReady };
}
