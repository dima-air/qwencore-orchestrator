import { ref } from "vue";

/**
 * Состояние последнего успешного сценария (для ссылки в журнал из snackbar).
 */
export function useScenarioRunJournalHint() {
  const lastSuccessSlug = ref<string | null>(null);

  function setLastSuccessSlug(slug: string | null) {
    lastSuccessSlug.value = slug;
  }

  return { lastSuccessSlug, setLastSuccessSlug };
}
