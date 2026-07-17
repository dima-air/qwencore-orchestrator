/**
 * Writable поля для v-model поверх props.modelValue без мутации вложенного объекта
 * (иначе emit('update:modelValue') не вызывается — см. builder *StepConfig).
 */
import { computed, type ComputedRef } from "vue";

export function useBuilderConfigModel(
  props: { modelValue: Record<string, unknown> },
  emit: (e: "update:modelValue", v: Record<string, unknown>) => void,
) {
  function patch(next: Record<string, unknown>) {
    emit("update:modelValue", next);
  }

  function configStringField(key: string): ComputedRef<string> {
    return computed({
      get: () => {
        const v = props.modelValue[key];
        if (v === null || v === undefined) return "";
        return String(v);
      },
      set: (val: string) => {
        patch({ ...props.modelValue, [key]: val });
      },
    });
  }

  function configNumberField(key: string): ComputedRef<number | undefined> {
    return computed({
      get: () => {
        const v = props.modelValue[key];
        if (v === null || v === undefined || v === "") return undefined;
        const n = typeof v === "number" ? v : Number(v);
        return Number.isFinite(n) ? n : undefined;
      },
      set: (val: number | string | null | undefined) => {
        if (val === "" || val === null || val === undefined) {
          const next = { ...props.modelValue };
          delete next[key];
          patch(next);
          return;
        }
        const n = typeof val === "number" ? val : Number(val);
        if (!Number.isFinite(n) || Number.isNaN(n)) {
          const next = { ...props.modelValue };
          delete next[key];
          patch(next);
          return;
        }
        patch({ ...props.modelValue, [key]: n });
      },
    });
  }

  function configBoolField(key: string): ComputedRef<boolean> {
    return computed({
      get: () => props.modelValue[key] === true,
      set: (val: boolean) => {
        patch({ ...props.modelValue, [key]: val });
      },
    });
  }

  return { configStringField, configNumberField, configBoolField, patch };
}
