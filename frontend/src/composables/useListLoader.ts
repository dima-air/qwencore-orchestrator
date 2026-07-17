import { ref } from "vue";

/**
 * Триада loading / err / data для однотипной загрузки списков и каталогов.
 */
export function useListLoader<T>() {
  const data = ref<T | null>(null);
  const loading = ref(false);
  const err = ref("");

  function resetError() {
    err.value = "";
  }

  return { data, loading, err, resetError };
}
