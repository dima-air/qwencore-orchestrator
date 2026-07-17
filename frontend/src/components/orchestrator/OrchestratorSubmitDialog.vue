<!--
  Диалог постановки сценария в очередь оркестратора без ввода JSON.
-->
<template>
  <v-dialog :model-value="modelValue" max-width="720" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="text-h6">{{ dialogTitle }}</v-card-title>
      <v-card-text>
        <v-progress-linear v-if="loadingCatalog" indeterminate class="mb-4" />
        <template v-else>
          <v-switch
            v-model="batchMode"
            :disabled="submitting"
            label="Пакетный запуск (несколько сценариев)"
            density="compact"
            hide-details
            class="mb-4"
            color="primary"
          />

          <template v-if="!batchMode">
            <v-autocomplete
              v-model="selectedSlug"
              :items="catalogItems"
              item-title="title"
              item-value="slug"
              label="Сценарий"
              density="compact"
              variant="outlined"
              hide-details="auto"
              clearable
              class="mb-3"
              :loading="loadingScenario"
              @update:model-value="onSingleSlugChange"
            />

            <template v-if="singleScenario">
              <v-select
                v-if="sdoUsage !== 'none'"
                v-model="singleConnId"
                :items="connections"
                item-title="name"
                item-value="id"
                label="Подключение СДО"
                density="compact"
                variant="outlined"
                hide-details="auto"
                class="mb-2"
                :disabled="!connections.length"
              />
              <p v-if="sdoUsage === 'optional'" class="text-caption text-medium-emphasis mb-3">
                Подключение может быть необязательным — см. инструкцию к сценарию.
              </p>
              <p v-else-if="sdoUsage === 'required'" class="text-caption text-medium-emphasis mb-3">
                Учётные данные берутся из подключения.
              </p>

              <ScenarioFormRenderer
                v-if="hasSchemaFields"
                :schema="singleScenario.parameters_schema"
                :model-value="singleFormModel"
                @update:model-value="setSingleForm"
              />
              <v-alert v-else type="info" variant="tonal" density="compact" class="mb-3">
                В схеме сценария нет полей — в запрос уйдут только подключение и служебные флаги.
              </v-alert>

              <v-expansion-panels v-if="showCredOverrides" variant="accordion" class="mb-3">
                <v-expansion-panel>
                  <v-expansion-panel-title>Другие учётные данные СДО (необязательно)</v-expansion-panel-title>
                  <v-expansion-panel-text>
                    <v-row dense>
                      <v-col cols="12" sm="6">
                        <v-text-field
                          :model-value="String(singleFormModel.appid_override ?? '')"
                          label="App ID"
                          density="compact"
                          hide-details="auto"
                          @update:model-value="patchSingle({ appid_override: $event })"
                        />
                      </v-col>
                      <v-col cols="12" sm="6">
                        <v-text-field
                          :model-value="String(singleFormModel.secretkey_override ?? '')"
                          label="Secret key"
                          type="password"
                          density="compact"
                          hide-details="auto"
                          @update:model-value="patchSingle({ secretkey_override: $event })"
                        />
                      </v-col>
                      <v-col cols="12" sm="6">
                        <v-text-field
                          :model-value="String(singleFormModel.web_login_override ?? '')"
                          label="Веб-логин"
                          density="compact"
                          hide-details="auto"
                          @update:model-value="patchSingle({ web_login_override: $event })"
                        />
                      </v-col>
                      <v-col cols="12" sm="6">
                        <v-text-field
                          :model-value="String(singleFormModel.web_password_override ?? '')"
                          label="Веб-пароль"
                          type="password"
                          density="compact"
                          hide-details="auto"
                          @update:model-value="patchSingle({ web_password_override: $event })"
                        />
                      </v-col>
                    </v-row>
                  </v-expansion-panel-text>
                </v-expansion-panel>
              </v-expansion-panels>

              <v-select
                v-model="singleExecMode"
                :items="execModeItems"
                item-title="title"
                item-value="value"
                label="Режим окна (для браузерных сценариев)"
                density="compact"
                variant="outlined"
                hide-details="auto"
                class="mb-2"
                @update:model-value="syncSingleExecToForm"
              />
              <v-slider
                v-model="singlePriority"
                :min="1"
                :max="10"
                :step="1"
                :label="`Приоритет: ${singlePriority} (${priorityHint(singlePriority)})`"
                thumb-label
                hide-details
                class="mb-2"
              />
            </template>
          </template>

          <template v-else>
            <v-select
              v-model="batchStrategy"
              :items="batchStrategyItems"
              item-title="title"
              item-value="value"
              label="Стратегия пакета"
              density="compact"
              variant="outlined"
              hide-details="auto"
              class="mb-2"
            />
            <v-alert
              v-if="batchStrategy === 'parallel_then'"
              type="info"
              variant="tonal"
              density="compact"
              class="mb-4 text-body-2"
            >
              Сначала параллельно выполняются все строки, кроме последней; затем запускается последний сценарий с
              результатами предыдущих (<code>orchestrator_chord_header_results</code>). Нужны минимум две строки;
              последний slug должен быть динамическим (не фиксированным сценарием каталога). На сервере должно быть
              включено <code>ORCHESTRATOR_PARALLEL_BATCH_CHORD</code>.
            </v-alert>
            <v-btn size="small" variant="tonal" class="mb-3" @click="addBatchRow">Добавить сценарий в пакет</v-btn>

            <v-expansion-panels v-if="batchRows.length" variant="accordion" multiple class="mb-2">
              <v-expansion-panel v-for="row in batchRows" :key="row.id">
                <v-expansion-panel-title class="text-body-2">
                  {{ row.scenario?.title ?? row.slug ?? "Выберите сценарий" }}
                </v-expansion-panel-title>
                <v-expansion-panel-text>
                  <div class="d-flex justify-end mb-2">
                    <v-btn size="x-small" variant="text" color="error" @click="removeBatchRow(row.id)">Удалить</v-btn>
                  </div>
                  <v-autocomplete
                    :model-value="row.slug"
                    :items="catalogItems"
                    item-title="title"
                    item-value="slug"
                    label="Сценарий"
                    density="compact"
                    variant="outlined"
                    hide-details="auto"
                    class="mb-3"
                    @update:model-value="(v) => onBatchSlugChange(row.id, v as string | null)"
                  />
                  <template v-if="row.scenario">
                    <v-select
                      v-if="batchSdoUsage(row) !== 'none'"
                      v-model="row.connId"
                      :items="connections"
                      item-title="name"
                      item-value="id"
                      label="Подключение СДО"
                      density="compact"
                      variant="outlined"
                      hide-details="auto"
                      class="mb-2"
                      :disabled="!connections.length"
                    />
                    <ScenarioFormRenderer
                      v-if="batchHasSchema(row)"
                      :schema="row.scenario.parameters_schema"
                      :model-value="row.formModel"
                      @update:model-value="patchBatchForm(row.id, $event)"
                    />
                    <v-select
                      v-model="row.executionMode"
                      :items="execModeItems"
                      item-title="title"
                      item-value="value"
                      label="Режим окна"
                      density="compact"
                      variant="outlined"
                      hide-details="auto"
                      class="mb-2"
                      @update:model-value="syncBatchExec(row.id)"
                    />
                    <v-slider
                      v-model="row.priority"
                      :min="1"
                      :max="10"
                      :step="1"
                      :label="`Приоритет: ${row.priority}`"
                      thumb-label
                      hide-details
                    />
                  </template>
                </v-expansion-panel-text>
              </v-expansion-panel>
            </v-expansion-panels>
            <p v-else class="text-body-2 text-medium-emphasis">Добавьте хотя бы один сценарий.</p>
          </template>

          <v-alert v-if="formError" type="error" density="compact" class="mt-4">{{ formError }}</v-alert>
        </template>
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" :disabled="submitting" @click="$emit('update:modelValue', false)">Отмена</v-btn>
        <SlmsBtn color="primary" :loading="submitting" :disabled="loadingCatalog" @click="submit">
          Поставить в очередь
        </SlmsBtn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { apiFetch } from "@/api/client";
import ScenarioFormRenderer from "@/components/ScenarioFormRenderer.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import type { Scenario } from "@/types/scenario";
import {
  buildPayloadTemplateForSchedule,
  ensureBrowserScheduleDefaults,
  initScheduleFormState,
} from "@/utils/scheduleScenarioPayload";
import { orderedPropertyKeys, type ParametersSchema } from "@/utils/scenarioSchema";

const props = withDefaults(
  defineProps<{
    modelValue: boolean;
    /** Открыть форму с параметрами из журнала (новый запуск с теми же настройками). */
    editTicketId?: string | null;
  }>(),
  { editTicketId: null },
);

const emit = defineEmits<{
  (e: "update:modelValue", v: boolean): void;
  (e: "success"): void;
}>();

type Conn = { id: string; name: string; is_default?: boolean };

type BatchRow = {
  id: string;
  slug: string | null;
  scenario: Scenario | null;
  formModel: Record<string, unknown>;
  connId: string | null;
  executionMode: "auto" | "headless" | "headed";
  priority: number;
};

const catalog = ref<Scenario[]>([]);
const connections = ref<Conn[]>([]);
const loadingCatalog = ref(false);
const loadingScenario = ref(false);
const submitting = ref(false);
const formError = ref("");

const batchMode = ref(false);
const batchStrategy = ref<"parallel" | "sequential" | "parallel_then">("parallel");
const batchStrategyItems = [
  { title: "Параллельно (все сразу в очереди)", value: "parallel" },
  { title: "Последовательно (по порядку)", value: "sequential" },
  {
    title: "Параллельно, затем финальный (Celery chord)",
    value: "parallel_then",
  },
];
const batchRows = ref<BatchRow[]>([]);

const selectedSlug = ref<string | null>(null);
const singleScenario = ref<Scenario | null>(null);
const singleFormModel = ref<Record<string, unknown>>({});
const singleConnId = ref<string | null>(null);
const singleExecMode = ref<"auto" | "headless" | "headed">("auto");
const singlePriority = ref(5);

const catalogItems = computed(() =>
  catalog.value.map((s) => ({
    title: s.title,
    slug: s.slug,
    raw: s,
  })),
);

const execModeItems = [
  { title: "Авто (как на сервере)", value: "auto" },
  { title: "Без окна браузера", value: "headless" },
  { title: "С окном браузера", value: "headed" },
];

const dialogTitle = computed(() =>
  props.editTicketId ? "Параметры запуска (новый запуск)" : "Новый фоновый запуск",
);

function priorityHint(p: number): string {
  if (p <= 3) return "низкий";
  if (p <= 7) return "обычный";
  return "высокий";
}

const schemaPs = computed(() => (singleScenario.value?.parameters_schema ?? {}) as ParametersSchema);

const hasSchemaFields = computed(() => orderedPropertyKeys(schemaPs.value).length > 0);

const sdoUsage = computed(() => singleScenario.value?.sdo_usage ?? "required");

const showCredOverrides = computed(() => {
  if (sdoUsage.value !== "required") return false;
  const propsKeys = schemaPs.value.properties ?? {};
  return !["appid_override", "secretkey_override", "web_login_override", "web_password_override"].some(
    (k) => k in propsKeys,
  );
});

function pickDefaultConnection(): string | null {
  const def = connections.value.find((c) => c.is_default);
  return def?.id ?? connections.value[0]?.id ?? null;
}

function setSingleForm(v: Record<string, unknown>) {
  singleFormModel.value = v;
}

function patchSingle(p: Record<string, unknown>) {
  singleFormModel.value = { ...singleFormModel.value, ...p };
}

function syncSingleExecToForm() {
  if (singleScenario.value?.scenario_type === "browser") {
    singleFormModel.value = { ...singleFormModel.value, execution_mode: singleExecMode.value };
  }
}

function makeRowId(): string {
  return crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
}

function batchSdoUsage(row: BatchRow): string {
  return row.scenario?.sdo_usage ?? "required";
}

function batchHasSchema(row: BatchRow): boolean {
  if (!row.scenario) return false;
  return orderedPropertyKeys((row.scenario.parameters_schema ?? {}) as ParametersSchema).length > 0;
}

function patchBatchForm(rowId: string, v: Record<string, unknown>) {
  const row = batchRows.value.find((r) => r.id === rowId);
  if (row) row.formModel = v;
}

function syncBatchExec(rowId: string) {
  const row = batchRows.value.find((r) => r.id === rowId);
  if (row?.scenario?.scenario_type === "browser") {
    row.formModel = { ...row.formModel, execution_mode: row.executionMode };
  }
}

function addBatchRow() {
  batchRows.value.push({
    id: makeRowId(),
    slug: null,
    scenario: null,
    formModel: {},
    connId: pickDefaultConnection(),
    executionMode: "auto",
    priority: 5,
  });
}

function removeBatchRow(id: string) {
  batchRows.value = batchRows.value.filter((r) => r.id !== id);
}

async function loadCatalogAndConnections() {
  loadingCatalog.value = true;
  formError.value = "";
  try {
    const [sc, cn] = await Promise.all([
      apiFetch<Scenario[]>("/api/scenarios/"),
      apiFetch<Conn[]>("/api/sdo-connections"),
    ]);
    catalog.value = sc;
    connections.value = cn;
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Ошибка загрузки";
  } finally {
    loadingCatalog.value = false;
  }
}

type LaunchParamsPayload = {
  scenario_slug: string;
  execution_mode: "auto" | "headed" | "headless";
  priority: number;
  params: Record<string, unknown>;
};

async function applyPrefillFromTicket(ticketId: string) {
  formError.value = "";
  loadingScenario.value = true;
  try {
    const data = await apiFetch<LaunchParamsPayload>(
      `/api/orchestrator/tickets/${encodeURIComponent(ticketId)}/launch-params`,
    );
    selectedSlug.value = data.scenario_slug;
    singlePriority.value = data.priority;
    const s = await apiFetch<Scenario>(`/api/scenarios/${encodeURIComponent(data.scenario_slug)}`);
    singleScenario.value = s;
    const schema = s.parameters_schema as ParametersSchema;
    const { flat, connId } = initScheduleFormState(data.params || {}, schema, s);
    if (s.scenario_type === "browser") ensureBrowserScheduleDefaults(flat);
    singleFormModel.value = flat;
    singleConnId.value = connId ?? pickDefaultConnection();
    const em = data.execution_mode;
    singleExecMode.value = em === "headless" || em === "headed" || em === "auto" ? em : "auto";
    if (s.scenario_type === "browser") {
      singleFormModel.value = { ...singleFormModel.value, execution_mode: singleExecMode.value };
    }
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Не удалось загрузить параметры запуска";
  } finally {
    loadingScenario.value = false;
  }
}

async function loadSingleScenario(slug: string | null) {
  singleScenario.value = null;
  singleFormModel.value = {};
  singleConnId.value = null;
  if (!slug?.trim()) return;
  loadingScenario.value = true;
  try {
    const s = await apiFetch<Scenario>(`/api/scenarios/${encodeURIComponent(slug.trim())}`);
    singleScenario.value = s;
    const schema = s.parameters_schema as ParametersSchema;
    const { flat, connId: c } = initScheduleFormState({}, schema, s);
    if (s.scenario_type === "browser") ensureBrowserScheduleDefaults(flat);
    singleFormModel.value = flat;
    singleConnId.value = c ?? pickDefaultConnection();
    const em = flat.execution_mode;
    singleExecMode.value =
      em === "headless" || em === "headed" || em === "auto" ? em : "auto";
    singleFormModel.value = { ...singleFormModel.value, execution_mode: singleExecMode.value };
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Не удалось загрузить сценарий";
  } finally {
    loadingScenario.value = false;
  }
}

function onSingleSlugChange(v: string | null) {
  void loadSingleScenario(v);
}

async function onBatchSlugChange(rowId: string, slug: string | null) {
  const row = batchRows.value.find((r) => r.id === rowId);
  if (!row) return;
  row.slug = slug;
  row.scenario = null;
  row.formModel = {};
  if (!slug?.trim()) return;
  try {
    const s = await apiFetch<Scenario>(`/api/scenarios/${encodeURIComponent(slug.trim())}`);
    row.scenario = s;
    const schema = s.parameters_schema as ParametersSchema;
    const { flat, connId: c } = initScheduleFormState({}, schema, s);
    if (s.scenario_type === "browser") ensureBrowserScheduleDefaults(flat);
    row.formModel = flat;
    row.connId = c ?? pickDefaultConnection();
    const em = flat.execution_mode;
    row.executionMode = em === "headless" || em === "headed" || em === "auto" ? em : "auto";
    row.formModel = { ...row.formModel, execution_mode: row.executionMode };
  } catch {
    formError.value = "Не удалось загрузить сценарий";
  }
}

function executionModeFromBuiltParams(
  params: Record<string, unknown>,
  scenario: Scenario,
  fallback: "auto" | "headless" | "headed",
): "auto" | "headless" | "headed" {
  if (scenario.scenario_type === "browser") {
    const em = params.execution_mode;
    if (em === "headless" || em === "headed" || em === "auto") return em;
  }
  return fallback === "headless" || fallback === "headed" || fallback === "auto" ? fallback : "auto";
}

async function submit() {
  formError.value = "";
  if (batchMode.value) {
    if (batchRows.value.length === 0) {
      formError.value = "Добавьте хотя бы один сценарий";
      return;
    }
    if (batchStrategy.value === "parallel_then" && batchRows.value.length < 2) {
      formError.value = "Для стратегии «параллельно, затем финальный» нужны минимум два сценария в пакете";
      return;
    }
    for (const row of batchRows.value) {
      if (!row.scenario || !row.slug) {
        formError.value = "Укажите сценарий для каждой строки пакета";
        return;
      }
    }
    submitting.value = true;
    try {
      const scenarios: Array<{
        scenario_slug: string;
        params: Record<string, unknown>;
        execution_mode: "auto" | "headless" | "headed";
        priority: number;
      }> = [];
      for (const row of batchRows.value) {
        if (!row.scenario) continue;
        if (row.scenario.scenario_type === "browser") {
          row.formModel = { ...row.formModel, execution_mode: row.executionMode };
        }
        const params = buildPayloadTemplateForSchedule(row.scenario, row.formModel, row.connId);
        if (!params) {
          formError.value = "Выберите подключение СДО или проверьте поля для всех сценариев с пакетом.";
          submitting.value = false;
          return;
        }
        const execution_mode = executionModeFromBuiltParams(params, row.scenario, row.executionMode);
        scenarios.push({
          scenario_slug: row.slug!,
          params,
          execution_mode,
          priority: row.priority,
        });
      }
      await apiFetch("/api/orchestrator/submit/batch", {
        method: "POST",
        json: { scenarios, strategy: batchStrategy.value },
      });
      emit("success");
      emit("update:modelValue", false);
    } catch (e) {
      formError.value = e instanceof Error ? e.message : "Ошибка";
    } finally {
      submitting.value = false;
    }
    return;
  }

  if (!singleScenario.value || !selectedSlug.value) {
    formError.value = "Выберите сценарий";
    return;
  }
  syncSingleExecToForm();
  const params = buildPayloadTemplateForSchedule(singleScenario.value, singleFormModel.value, singleConnId.value);
  if (!params) {
    formError.value = "Выберите подключение СДО или проверьте обязательные поля.";
    return;
  }
  const execution_mode = executionModeFromBuiltParams(params, singleScenario.value, singleExecMode.value);
  submitting.value = true;
  try {
    await apiFetch("/api/orchestrator/submit", {
      method: "POST",
      json: {
        scenario_slug: selectedSlug.value,
        params,
        execution_mode,
        priority: singlePriority.value,
      },
    });
    emit("success");
    emit("update:modelValue", false);
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Ошибка постановки в очередь";
  } finally {
    submitting.value = false;
  }
}

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return;
    await loadCatalogAndConnections();
    formError.value = "";
    batchMode.value = false;
    batchRows.value = [];
    if (props.editTicketId) {
      await applyPrefillFromTicket(props.editTicketId);
    } else {
      selectedSlug.value = null;
      singleScenario.value = null;
      singleFormModel.value = {};
      singleConnId.value = null;
      singleExecMode.value = "auto";
      singlePriority.value = 5;
    }
  },
);

watch(batchMode, (b) => {
  if (b && batchRows.value.length === 0) addBatchRow();
});
</script>
