<!--
  Диалог создания / редактирования расписания: расписание + параметры через форму (без JSON).
-->
<template>
  <v-dialog :model-value="modelValue" max-width="720" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="text-h6">{{ editScheduleId ? "Изменить расписание" : "Запуск по расписанию" }}</v-card-title>
      <v-card-text>
        <v-progress-linear v-if="loadingEdit || loadingScenario" indeterminate class="mb-4" />
        <template v-else>
          <p class="text-body-2 text-medium-emphasis mb-4">
            Сценарий: <strong>{{ effectiveSlug }}</strong>
            <span v-if="scenario?.title" class="text-medium-emphasis"> — {{ scenario.title }}</span>
          </p>
          <v-alert v-if="scenarioErr" type="error" density="compact" class="mb-4" variant="tonal">
            {{ scenarioErr }}
          </v-alert>

          <v-combobox
            v-if="allowSlugEdit"
            :model-value="slugEdit"
            :items="scenarioSlugOptions"
            label="Slug сценария"
            density="compact"
            class="mb-4"
            hide-details="auto"
            @update:model-value="onSlugPicked"
          />

          <section class="mb-4">
            <h3 class="text-subtitle-2 font-weight-medium mb-3">Когда запускать</h3>
            <v-text-field v-model="title" label="Название расписания (необязательно)" density="compact" class="mb-3" hide-details="auto" />
            <v-radio-group v-model="scheduleType" inline density="compact" class="mb-2">
              <v-radio label="Один раз" value="once" />
              <v-radio label="Интервал" value="interval" />
              <v-radio label="По cron" value="cron" />
            </v-radio-group>
            <v-text-field
              v-if="scheduleType === 'once'"
              v-model="runAtLocal"
              type="datetime-local"
              label="Дата и время"
              density="compact"
              class="mb-3"
              hide-details="auto"
            />
            <template v-if="scheduleType === 'interval'">
              <div class="d-flex flex-wrap ga-2 mb-2">
                <span class="text-caption text-medium-emphasis align-self-center me-2">Быстрый выбор:</span>
                <v-chip size="small" variant="tonal" @click="intervalSeconds = 300">5 мин</v-chip>
                <v-chip size="small" variant="tonal" @click="intervalSeconds = 900">15 мин</v-chip>
                <v-chip size="small" variant="tonal" @click="intervalSeconds = 3600">1 ч</v-chip>
                <v-chip size="small" variant="tonal" @click="intervalSeconds = 86400">Сутки</v-chip>
              </div>
              <v-text-field
                v-model.number="intervalSeconds"
                type="number"
                label="Интервал (секунд)"
                hint="Не меньше 60 секунд"
                persistent-hint
                density="compact"
                class="mb-1"
                min="60"
              />
            </template>
            <template v-if="scheduleType === 'cron'">
              <v-text-field
                v-model="cronExpr"
                label="Cron (минуты часы день месяц день недели)"
                placeholder="0 9 * * *"
                density="compact"
                class="mb-2"
                hide-details="auto"
              />
              <v-text-field v-model="timezone" label="Часовой пояс" density="compact" class="mb-2" hide-details="auto" />
              <SlmsBtn size="small" variant="tonal" :loading="previewLoading" class="mb-2" @click="loadCronPreview">
                Показать ближайшие запуски
              </SlmsBtn>
              <div v-if="cronPreview.length" class="text-caption text-medium-emphasis mb-3">
                <div v-for="(t, i) in cronPreview" :key="i">{{ t }}</div>
              </div>
            </template>
            <v-text-field
              v-model.number="maxParallel"
              type="number"
              label="Максимум параллельных запусков"
              min="1"
              max="50"
              density="compact"
              class="mb-3"
              hide-details="auto"
            />
            <v-switch v-model="enabled" label="Расписание включено" density="compact" hide-details />
          </section>

          <v-divider class="my-4" />

          <section v-if="scenario && !scenarioErr">
            <h3 class="text-subtitle-2 font-weight-medium mb-1">Параметры запуска</h3>
            <p class="text-body-2 text-medium-emphasis mb-4">
              Те же поля, что на странице сценария: подключение и данные для API. JSON вручную не нужен.
            </p>

            <template v-if="sdoUsage !== 'none'">
              <v-select
                v-model="connId"
                :items="connections"
                item-title="name"
                item-value="id"
                label="Подключение СДО"
                density="compact"
                class="mb-2"
                :disabled="!connections.length"
                hide-details="auto"
              />
              <p v-if="sdoUsage === 'optional'" class="text-caption text-medium-emphasis mb-4">
                Подключение может быть необязательным для части шагов — см. инструкцию к сценарию.
              </p>
              <p v-else class="text-caption text-medium-emphasis mb-4">
                Учётные данные берутся из выбранного подключения, если не задано переопределение ниже.
              </p>
            </template>
            <p v-else class="text-caption text-medium-emphasis mb-4">
              Этот сценарий не использует подключение Mirapolis.
            </p>

            <ScenarioFormRenderer
              v-if="hasSchemaFields"
              :schema="scenario.parameters_schema"
              :model-value="formModel"
              @update:model-value="setFormModel"
            />
            <v-alert
              v-else
              type="info"
              variant="tonal"
              density="compact"
              class="mb-0"
            >
              В схеме сценария пока нет полей ввода — в запрос уйдут только подключение СДО и служебные флаги (для браузерных сценариев).
            </v-alert>

            <v-expansion-panels v-if="showCredOverrides" variant="accordion" class="mt-4">
              <v-expansion-panel>
                <v-expansion-panel-title>Другие учётные данные СДО (необязательно)</v-expansion-panel-title>
                <v-expansion-panel-text>
                  <v-row dense>
                    <v-col cols="12" sm="6">
                      <v-text-field
                        :model-value="String(formModel.appid_override ?? '')"
                        label="App ID"
                        density="compact"
                        hide-details="auto"
                        @update:model-value="patchForm({ appid_override: $event })"
                      />
                    </v-col>
                    <v-col cols="12" sm="6">
                      <v-text-field
                        :model-value="String(formModel.secretkey_override ?? '')"
                        label="Secret key"
                        type="password"
                        density="compact"
                        hide-details="auto"
                        @update:model-value="patchForm({ secretkey_override: $event })"
                      />
                    </v-col>
                    <v-col cols="12" sm="6">
                      <v-text-field
                        :model-value="String(formModel.web_login_override ?? '')"
                        label="Веб-логин"
                        density="compact"
                        hide-details="auto"
                        @update:model-value="patchForm({ web_login_override: $event })"
                      />
                    </v-col>
                    <v-col cols="12" sm="6">
                      <v-text-field
                        :model-value="String(formModel.web_password_override ?? '')"
                        label="Веб-пароль"
                        type="password"
                        density="compact"
                        hide-details="auto"
                        @update:model-value="patchForm({ web_password_override: $event })"
                      />
                    </v-col>
                  </v-row>
                  <p class="text-caption text-medium-emphasis mt-2 mb-0">
                    Если заполнены — используются вместо значений из подключения.
                  </p>
                </v-expansion-panel-text>
              </v-expansion-panel>
            </v-expansion-panels>
          </section>
        </template>

        <v-alert v-if="err" type="error" density="compact" class="mt-4 mb-0">{{ err }}</v-alert>
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="$emit('update:modelValue', false)">Отмена</v-btn>
        <SlmsBtn
          color="primary"
          :loading="saving"
          :disabled="loadingEdit || loadingScenario || !!scenarioErr || !scenario"
          @click="save"
        >
          {{ editScheduleId ? "Сохранить" : "Создать" }}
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

type ScheduleRead = {
  id: string;
  scenario_slug: string;
  title: string;
  schedule_type: string;
  cron_expr: string | null;
  interval_seconds: number | null;
  run_at: string | null;
  timezone: string;
  payload_template: Record<string, unknown>;
  max_parallel_runs: number;
  enabled: boolean;
};

type Conn = { id: string; name: string; is_default?: boolean };

const props = withDefaults(
  defineProps<{
    modelValue: boolean;
    scenarioSlug: string;
    payloadTemplate: Record<string, unknown>;
    allowSlugEdit?: boolean;
    scenarioSlugOptions?: string[];
    editScheduleId?: string | null;
  }>(),
  { allowSlugEdit: false, scenarioSlugOptions: () => [], editScheduleId: null },
);

const emit = defineEmits<{
  (e: "update:modelValue", v: boolean): void;
  (e: "created"): void;
  (e: "updated"): void;
}>();

const title = ref("");
const scheduleType = ref<"once" | "interval" | "cron">("once");
const runAtLocal = ref("");
const intervalSeconds = ref(3600);
const cronExpr = ref("0 9 * * *");
const timezone = ref("UTC");
const maxParallel = ref(1);
const enabled = ref(true);
const slugEdit = ref("");
const err = ref("");
const saving = ref(false);
const loadingEdit = ref(false);
const loadingScenario = ref(false);
const scenarioErr = ref("");
const previewLoading = ref(false);
const cronPreview = ref<string[]>([]);

const scenario = ref<Scenario | null>(null);
const connections = ref<Conn[]>([]);
const formModel = ref<Record<string, unknown>>({});
const connId = ref<string | null>(null);

const effectiveSlug = computed(
  () => (props.allowSlugEdit ? String(slugEdit.value).trim() : props.scenarioSlug) || props.scenarioSlug,
);

const sdoUsage = computed(() => scenario.value?.sdo_usage ?? "required");

const schemaComputed = computed(() => (scenario.value?.parameters_schema ?? {}) as ParametersSchema);

const hasSchemaFields = computed(() => orderedPropertyKeys(schemaComputed.value).length > 0);

const showCredOverrides = computed(() => {
  if (sdoUsage.value !== "required") return false;
  const propsKeys = schemaComputed.value.properties ?? {};
  const inSchema = ["appid_override", "secretkey_override", "web_login_override", "web_password_override"].some(
    (k) => k in propsKeys,
  );
  return !inSchema;
});

function pickDefaultConnection(): string | null {
  const def = connections.value.find((c) => c.is_default);
  return def?.id ?? connections.value[0]?.id ?? null;
}

async function fetchConnections() {
  try {
    connections.value = await apiFetch<Conn[]>("/api/sdo-connections");
  } catch {
    connections.value = [];
  }
}

async function fetchScenarioBySlug(slug: string) {
  if (!slug.trim()) {
    scenario.value = null;
    scenarioErr.value = "Не указан slug сценария";
    return;
  }
  loadingScenario.value = true;
  scenarioErr.value = "";
  try {
    scenario.value = await apiFetch<Scenario>(`/api/scenarios/${encodeURIComponent(slug.trim())}`);
  } catch (e) {
    scenario.value = null;
    scenarioErr.value = e instanceof Error ? e.message : "Не удалось загрузить сценарий";
  } finally {
    loadingScenario.value = false;
  }
}

function setFormModel(v: Record<string, unknown>) {
  formModel.value = v;
}

function patchForm(p: Record<string, unknown>) {
  formModel.value = { ...formModel.value, ...p };
}

function resetScheduleFields() {
  cronPreview.value = [];
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  runAtLocal.value = d.toISOString().slice(0, 16);
  scheduleType.value = "once";
  intervalSeconds.value = 3600;
  cronExpr.value = "0 9 * * *";
  timezone.value = "UTC";
  maxParallel.value = 1;
}

async function applyPayloadFromProps() {
  const slug = props.allowSlugEdit ? String(slugEdit.value).trim() || props.scenarioSlug : props.scenarioSlug;
  await fetchScenarioBySlug(slug);
  if (!scenario.value) {
    formModel.value = {};
    connId.value = null;
    return;
  }
  const schema = scenario.value.parameters_schema as ParametersSchema;
  const { flat, connId: c } = initScheduleFormState(props.payloadTemplate ?? {}, schema, scenario.value);
  if (scenario.value.scenario_type === "browser") ensureBrowserScheduleDefaults(flat);
  formModel.value = flat;
  connId.value = c ?? pickDefaultConnection();
}

async function resetFormFromProps() {
  err.value = "";
  title.value = "";
  enabled.value = true;
  slugEdit.value = props.scenarioSlug || "";
  resetScheduleFields();
  await fetchConnections();
  await applyPayloadFromProps();
}

async function loadEdit() {
  if (!props.editScheduleId) return;
  loadingEdit.value = true;
  err.value = "";
  scenarioErr.value = "";
  try {
    const row = await apiFetch<ScheduleRead>(`/api/admin/scenario-schedules/${props.editScheduleId}`);
    slugEdit.value = row.scenario_slug;
    title.value = row.title || "";
    enabled.value = row.enabled;
    maxParallel.value = row.max_parallel_runs;
    timezone.value = row.timezone || "UTC";
    const st = (row.schedule_type || "once").toLowerCase();
    if (st === "interval") {
      scheduleType.value = "interval";
      intervalSeconds.value = row.interval_seconds ?? 3600;
    } else if (st === "cron") {
      scheduleType.value = "cron";
      cronExpr.value = row.cron_expr || "0 9 * * *";
    } else {
      scheduleType.value = "once";
      if (row.run_at) {
        const dt = new Date(row.run_at);
        if (!Number.isNaN(dt.getTime())) {
          const local = new Date(dt.getTime() - dt.getTimezoneOffset() * 60000);
          runAtLocal.value = local.toISOString().slice(0, 16);
        }
      }
    }
    await fetchConnections();
    await fetchScenarioBySlug(row.scenario_slug);
    if (scenario.value) {
      const schema = scenario.value.parameters_schema as ParametersSchema;
      const { flat, connId: c } = initScheduleFormState(row.payload_template ?? {}, schema, scenario.value);
      if (scenario.value.scenario_type === "browser") ensureBrowserScheduleDefaults(flat);
      formModel.value = flat;
      connId.value = c ?? pickDefaultConnection();
    } else {
      formModel.value = {};
      connId.value = pickDefaultConnection();
    }
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки";
  } finally {
    loadingEdit.value = false;
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      if (props.editScheduleId) void loadEdit();
      else void resetFormFromProps();
    }
  },
);

watch(
  () => props.editScheduleId,
  () => {
    if (props.modelValue && props.editScheduleId) void loadEdit();
  },
);

async function onSlugPicked(v: unknown) {
  const s = typeof v === "string" ? v.trim() : String(v ?? "").trim();
  slugEdit.value = s;
  if (!props.modelValue || !props.allowSlugEdit || !s) return;
  await fetchConnections();
  await fetchScenarioBySlug(s);
  if (scenario.value) {
    const schema = scenario.value.parameters_schema as ParametersSchema;
    const { flat, connId: c } = initScheduleFormState({}, schema, scenario.value);
    if (scenario.value.scenario_type === "browser") ensureBrowserScheduleDefaults(flat);
    formModel.value = flat;
    connId.value = c ?? pickDefaultConnection();
  }
}

async function loadCronPreview() {
  previewLoading.value = true;
  cronPreview.value = [];
  err.value = "";
  try {
    const params = new URLSearchParams();
    params.set("cron_expr", cronExpr.value.trim());
    params.set("timezone", timezone.value.trim() || "UTC");
    params.set("count", "5");
    const data = await apiFetch<{ next_runs_utc: string[] }>(
      `/api/admin/scenario-schedules/cron-preview?${params.toString()}`,
    );
    cronPreview.value = (data.next_runs_utc ?? []).map((iso) => {
      try {
        return new Date(iso).toLocaleString("ru-RU", { timeZone: "UTC" }) + " UTC";
      } catch {
        return iso;
      }
    });
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка предпросмотра";
  } finally {
    previewLoading.value = false;
  }
}

function runAtToIso(): string | null {
  if (!runAtLocal.value) return null;
  const d = new Date(runAtLocal.value);
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString();
}

async function save() {
  const slug = effectiveSlug.value.trim();
  if (!slug) {
    err.value = "Укажите slug сценария";
    return;
  }
  if (!scenario.value) {
    err.value = "Сценарий не загружен";
    return;
  }
  const payload_template = buildPayloadTemplateForSchedule(scenario.value, formModel.value, connId.value);
  if (!payload_template) {
    err.value =
      (scenario.value.sdo_usage ?? "required") !== "none"
        ? "Выберите подключение СДО или проверьте обязательные поля."
        : "Не удалось сформировать параметры запуска.";
    return;
  }
  err.value = "";
  saving.value = true;
  try {
    const body: Record<string, unknown> = {
      scenario_slug: slug,
      title: title.value.trim(),
      schedule_type: scheduleType.value,
      timezone: timezone.value.trim() || "UTC",
      payload_template,
      max_parallel_runs: Math.min(50, Math.max(1, maxParallel.value || 1)),
      enabled: enabled.value,
    };
    if (scheduleType.value === "once") {
      const iso = runAtToIso();
      if (!iso) {
        err.value = "Укажите дату и время";
        saving.value = false;
        return;
      }
      body.run_at = iso;
      body.cron_expr = null;
      body.interval_seconds = null;
    } else if (scheduleType.value === "interval") {
      const sec = Number(intervalSeconds.value);
      if (!Number.isFinite(sec) || sec < 60) {
        err.value = "Интервал не менее 60 секунд";
        saving.value = false;
        return;
      }
      body.interval_seconds = Math.floor(sec);
      body.cron_expr = null;
      body.run_at = null;
    } else {
      body.cron_expr = cronExpr.value.trim();
      body.interval_seconds = null;
      body.run_at = null;
    }
    if (props.editScheduleId) {
      const patch: Record<string, unknown> = {
        title: body.title,
        schedule_type: body.schedule_type,
        timezone: body.timezone,
        payload_template: body.payload_template,
        max_parallel_runs: body.max_parallel_runs,
        enabled: body.enabled,
        cron_expr: body.cron_expr,
        interval_seconds: body.interval_seconds,
        run_at: body.run_at,
      };
      await apiFetch(`/api/admin/scenario-schedules/${props.editScheduleId}`, { method: "PATCH", json: patch });
      emit("updated");
    } else {
      await apiFetch("/api/admin/scenario-schedules", { method: "POST", json: body });
      emit("created");
    }
    emit("update:modelValue", false);
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка сохранения";
  } finally {
    saving.value = false;
  }
}
</script>
