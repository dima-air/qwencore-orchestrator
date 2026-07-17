import { ref } from "vue";

export type SnackState = { open: boolean; text: string; color: string };

export function useSnackbar() {
  const snack = ref<SnackState>({ open: false, text: "", color: "info" });
  function showSnack(text: string, color = "info") {
    snack.value = { open: true, text, color };
  }
  return { snack, showSnack };
}
