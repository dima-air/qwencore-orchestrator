<template>
  <v-dialog :model-value="modelValue" max-width="640" @update:model-value="onDialogCloseRequest">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between pa-4">
        <span>Переменные сценария</span>
        <v-btn icon variant="text" size="small" @click="closeWithoutApply">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-divider />
      <v-card-text class="pa-4">
        <v-alert type="info" density="compact" variant="tonal" class="text-caption mb-3">
          Типовые поля (логин, пароль, URL) можно добавить одной кнопкой — имена совпадают с ключами в kwargs при
          запуске из «Отладка».
        </v-alert>
        <div class="d-flex flex-wrap align-center gap-1 mb-3">
          <span class="text-caption text-medium-emphasis mr-1">Типовые поля:</span>
          <v-chip
            v-for="p in authPresets"
            :key="p.id"
            size="small"
            variant="tonal"
            color="primary"
            @click="addPreset(p)"
          >
            {{ presetChipTitle(p) }}
          </v-chip>
        </div>
        <v-row v-for="(v, i) in localVars" :key="i" class="mb-2" dense>
          <v-col cols="3">
            <v-text-field v-model="v.name" label="Имя" variant="outlined" density="compact" hide-details />
          </v-col>
          <v-col cols="2">
            <v-select v-model="v.type" :items="types" label="Тип" variant="outlined" density="compact" hide-details />
          </v-col>
          <v-col cols="3">
            <v-text-field v-model="v.default_value" label="Значение" variant="outlined" density="compact" hide-details />
          </v-col>
          <v-col cols="3">
            <v-text-field v-model="v.description" label="Описание" variant="outlined" density="compact" hide-details />
          </v-col>
          <v-col cols="1" class="d-flex align-center">
            <v-btn icon size="x-small" variant="text" color="error" @click="remove(i)">
              <v-icon>mdi-delete</v-icon>
            </v-btn>
          </v-col>
        </v-row>
        <v-btn size="small" variant="tonal" prepend-icon="mdi-plus" @click="addVar">Добавить</v-btn>
      </v-card-text>
      <v-card-actions class="px-4 pb-4">
        <v-spacer />
        <v-btn variant="text" @click="closeWithoutApply">Отмена</v-btn>
        <v-btn color="primary" variant="flat" prepend-icon="mdi-check" @click="applyAndClose">Применить</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";

import {
  AUTH_VARIABLE_PRESETS,
  type ScenarioVariablePreset,
  presetToVariableRow,
} from "@/constants/scenarioVariablePresets";

interface Var {
  name: string;
  type: string;
  default_value: unknown;
  description: string;
}

const authPresets = AUTH_VARIABLE_PRESETS;

function presetChipTitle(p: ScenarioVariablePreset): string {
  if (p.id === "username") return "Логин (username)";
  if (p.id === "password") return "Пароль (password)";
  if (p.id === "start_url") return "URL (start_url)";
  return p.name;
}

function addPreset(p: ScenarioVariablePreset) {
  const row = presetToVariableRow(p);
  const exists = localVars.value.some((x) => x.name.trim() === row.name);
  if (exists) return;
  localVars.value.push({ ...row });
}

const props = defineProps<{ modelValue: boolean; variables: Var[] }>();
const emit = defineEmits<{
  "update:modelValue": [v: boolean];
  "update:variables": [v: Var[]];
}>();

const types = ["string", "number", "boolean", "list", "dict"];
const localVars = ref<Var[]>([...props.variables]);

function syncFromProps() {
  localVars.value = props.variables.map((x) => ({ ...x }));
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) syncFromProps();
  },
);

watch(
  () => props.variables,
  () => {
    if (props.modelValue) syncFromProps();
  },
  { deep: true },
);

function onDialogCloseRequest(v: boolean) {
  if (!v) closeWithoutApply();
}

function closeWithoutApply() {
  syncFromProps();
  emit("update:modelValue", false);
}

function applyAndClose() {
  emit("update:variables", [...localVars.value]);
  emit("update:modelValue", false);
}

function addVar() {
  localVars.value.push({
    name: `var${localVars.value.length + 1}`,
    type: "string",
    default_value: "",
    description: "",
  });
}

function remove(i: number) {
  localVars.value.splice(i, 1);
}
</script>
