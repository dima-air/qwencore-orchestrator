<template>
  <div>
    <v-text-field v-model="url" label="URL" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-model="variable" label="В переменную" variant="outlined" density="compact" class="mb-2" />
    <v-textarea v-if="stepType === 'api.post'" v-model="bodyStr" label="Body (JSON)" variant="outlined" rows="3" density="compact" class="mb-2 font-mono text-caption" />
  </div>
</template>
<script setup lang="ts">
import { computed } from "vue";

import { useBuilderConfigModel } from "@/composables/useBuilderConfigModel";

const props = defineProps<{ modelValue: Record<string, unknown>; variables?: unknown[] }>();
const emit = defineEmits<{ "update:modelValue": [v: Record<string, unknown>] }>();

const { configStringField, patch } = useBuilderConfigModel(props, emit);

const url = configStringField("url");
const variable = configStringField("variable");

const stepType = computed(() => String(props.modelValue._stepType || ""));

const bodyStr = computed({
  get: () => JSON.stringify(props.modelValue.body ?? {}, null, 2),
  set: (v: string) => {
    try {
      patch({ ...props.modelValue, body: JSON.parse(v) });
    } catch {
      /* invalid JSON, keep */
    }
  },
});
</script>
