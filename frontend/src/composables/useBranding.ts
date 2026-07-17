import { ref, type Ref } from "vue";

import { buildApiUrl } from "@/api/client";

const appName = ref("SmartLMS");
const appSubtitle = ref("Оркестратор СДО");
const brandingLoaded = ref(false);

let inflight: Promise<void> | null = null;

/** Запуск загрузки брендинга при старте приложения (без await). */
export function preloadBranding(): void {
  void loadBranding();
}

export async function loadBranding(): Promise<void> {
  if (inflight) return inflight;
  inflight = (async () => {
    try {
      const res = await fetch(buildApiUrl("/api/branding"), { headers: { Accept: "application/json" } });
      if (!res.ok) return;
      const data = (await res.json()) as { app_name?: string; app_subtitle?: string };
      if (typeof data.app_name === "string" && data.app_name.trim()) {
        appName.value = data.app_name.trim();
      }
      if (typeof data.app_subtitle === "string" && data.app_subtitle.trim()) {
        appSubtitle.value = data.app_subtitle.trim();
      }
    } catch {
      /* API недоступен — дефолты */
    } finally {
      brandingLoaded.value = true;
    }
  })();
  return inflight;
}

/** Имя и подзаголовок из GET /api/branding (кэш на сессию). */
export function useBranding(): {
  appName: Ref<string>;
  appSubtitle: Ref<string>;
  brandingLoaded: Ref<boolean>;
  loadBranding: () => Promise<void>;
} {
  return { appName, appSubtitle, brandingLoaded, loadBranding };
}
