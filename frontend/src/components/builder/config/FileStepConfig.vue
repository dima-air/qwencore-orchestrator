<template>
  <div>
    <v-text-field v-model="path" label="Путь к файлу" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-model="variable" label="В переменную (датафрейм)" variant="outlined" density="compact" class="mb-2" />
  </div>
</template>
<script setup lang="ts">
import { useBuilderConfigModel } from "@/composables/useBuilderConfigModel";

const props = defineProps<{ modelValue: Record<string, unknown>; variables?: unknown[] }>();
const emit = defineEmits<{ "update:modelValue": [v: Record<string, unknown>] }>();

const { configStringField } = useBuilderConfigModel(props, emit);

const path = configStringField("path");
const variable = configStringField("variable");
</script>
