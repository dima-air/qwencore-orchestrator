<template>
  <div>
    <v-textarea v-if="stepType !== 'ai.browser_agent'" v-model="system" label="System-промпт" variant="outlined" rows="2" density="compact" class="mb-2" />
    <v-textarea v-model="promptOrTask" :label="stepType === 'ai.browser_agent' ? 'Задача на естественном языке' : 'User-промпт'" variant="outlined" rows="3" density="compact" class="mb-2" />
    <v-text-field v-model="variable" label="В переменную" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-if="stepType === 'ai.browser_agent'" v-model="url" label="Целевой URL" variant="outlined" density="compact" class="mb-2" />
  </div>
</template>
<script setup lang="ts">
import { computed } from "vue";

import { useBuilderConfigModel } from "@/composables/useBuilderConfigModel";

const props = defineProps<{ modelValue: Record<string, unknown>; variables?: unknown[] }>();
const emit = defineEmits<{ "update:modelValue": [v: Record<string, unknown>] }>();

const { configStringField } = useBuilderConfigModel(props, emit);

const system = configStringField("system");
const variable = configStringField("variable");
const url = configStringField("url");

const stepType = computed(() => String(props.modelValue._stepType || ""));

/** v-model требует member expression; prompt vs task для browser_agent — через writable computed */
const promptOrTask = computed({
  get() {
    if (stepType.value === "ai.browser_agent") return String(props.modelValue.task ?? "");
    return String(props.modelValue.prompt ?? "");
  },
  set(val: string) {
    const next = { ...props.modelValue };
    if (stepType.value === "ai.browser_agent") next.task = val;
    else next.prompt = val;
    emit("update:modelValue", next);
  },
});
</script>
