<template>
  <SlmsAppLayout title="Оркестратор">
    <v-container fluid class="slms-page slms-page--wide">
      <SlmsPageHeader
        title="Оркестратор сценариев"
        subtitle="Фоновые запуски сценариев, очередь, контроль нагрузки на браузер и отмена задач"
      >
        <template #actions>
          <v-tooltip location="bottom">
            <template #activator="{ props: tip }">
              <v-chip v-bind="tip" :color="queueDepth.available_slots > 0 ? 'success' : 'warning'" variant="tonal" size="small">
                Свободно: {{ queueDepth.available_slots }} из {{ queueDepth.max_concurrent }} слотов
              </v-chip>
            </template>
            <span>Сколько параллельных браузерных сценариев ещё можно запустить при текущем лимите</span>
          </v-tooltip>
          <v-chip color="info" variant="tonal" size="small">В очереди: {{ queueDepth.queued }}</v-chip>
          <v-tooltip location="bottom">
            <template #activator="{ props: tip }">
              <v-chip v-bind="tip" :color="redisOk ? 'success' : 'error'" variant="tonal" size="small">
                <v-icon start size="16" :icon="redisOk ? 'mdi-database-check' : 'mdi-database-off'" />
                Хранилище тикетов
              </v-chip>
            </template>
            <span>{{ redisOk ? "Данные очереди доступны — доска ниже актуальна." : "Нет связи с хранилищем очереди — список задач может быть пуст." }}</span>
          </v-tooltip>
          <v-chip
            v-if="healthQueuedOverSla > 0"
            color="warning"
            variant="tonal"
            size="small"
          >
            Зависших в очереди &gt; {{ slaQueueMinutes }} мин: {{ healthQueuedOverSla }}
          </v-chip>
          <v-select
            v-model="triggerFilter"
            :items="triggerFilterItems"
            item-title="title"
            item-value="value"
            label="Источник"
            density="compact"
            hide-details
            variant="outlined"
            style="max-width: 220px"
            class="mr-2"
          />
          <v-btn size="small" variant="tonal" :loading="loading" @click="refresh">Обновить</v-btn>
          <v-btn color="primary" size="small" variant="flat" @click="openNewLaunch">Новый запуск</v-btn>
        </template>
      </SlmsPageHeader>

      <OrchestratorSubmitDialog v-model="submitDialogOpen" :edit-ticket-id="submitEditTicketId" @success="onSubmitSuccess" />

      <v-row class="mb-2">
        <v-col cols="12">
          <h2 class="text-subtitle-1 font-weight-medium mb-1">Текущие задачи</h2>
          <p class="text-caption text-medium-emphasis mb-2">
            Статусы обновляются автоматически. Антенна — поток прогресса; карандаш — скопировать параметры в новый запуск.
          </p>
          <v-alert
            v-if="!redisOk"
            type="warning"
            variant="tonal"
            density="compact"
            class="mb-3"
            border="start"
          >
            Хранилище очереди (Redis) недоступно: список ниже строится из базы и Celery. Очередь и слоты в шапке могут быть
            неточными.
          </v-alert>
          <div class="d-flex flex-wrap gap-2 mb-3">
            <v-chip
              v-for="col in kanbanColumns"
              :key="col.key"
              size="small"
              :color="col.chipColor"
              variant="tonal"
            >
              {{ col.title }}: {{ bucketed[col.key].length }}
            </v-chip>
          </div>
          <v-data-table
            :headers="activeRunsHeaders"
            :items="filteredRuns"
            :loading="loading"
            density="compact"
            class="slms-data-table elevation-0 rounded-lg border orchestrator-active-table"
            hide-default-footer
            :items-per-page="-1"
          >
            <template #[`item.scenario_slug`]="{ item }">
              <div class="d-flex flex-column py-1">
                <span class="font-weight-medium">{{ scenarioTitle(item.scenario_slug) }}</span>
                <span class="text-caption text-medium-emphasis">{{ item.scenario_slug }}</span>
              </div>
            </template>
            <template #[`item.trigger`]="{ item }">
              <div class="d-flex align-center flex-wrap gap-1">
                <v-chip size="x-small" variant="flat" :color="triggerChipColor(item.trigger)">
                  {{ triggerLabel(item.trigger) }}
                </v-chip>
                <router-link
                  v-if="item.schedule_id"
                  :to="scheduleLink(item.schedule_id)"
                  class="text-caption"
                >
                  <v-icon size="14" icon="mdi-calendar-clock" />
                </router-link>
              </div>
            </template>
            <template #[`item.status`]="{ item }">
              <div class="d-flex flex-column">
                <span>{{ statusLabelRu(item.status) }}</span>
                <v-chip size="x-small" variant="outlined" class="mt-1 align-self-start">
                  {{ runTypeLabel(item) }} · {{ executionModeLabel(item.execution_mode) }}
                </v-chip>
              </div>
            </template>
            <template #[`item.progress`]="{ item }">
              <div style="min-width: 120px">
                <v-progress-linear
                  v-if="item.status === 'running' || item.status === 'queued'"
                  :model-value="displayPct(item)"
                  height="6"
                  rounded
                  color="primary"
                  class="mb-1"
                />
                <p v-if="displayMsg(item)" class="text-caption text-truncate mb-0" :title="displayMsg(item)">
                  {{ displayMsg(item) }}
                </p>
                <span v-else-if="item.status !== 'running' && item.status !== 'queued'" class="text-caption text-medium-emphasis">—</span>
              </div>
            </template>
            <template #[`item.started_at`]="{ item }">
              {{ item.started_at ? formatShortTime(item.started_at) : "—" }}
            </template>
            <template #[`item.actions`]="{ item }">
              <div class="d-flex justify-end gap-0 flex-wrap">
                <v-tooltip location="top">
                  <template #activator="{ props: tip }">
                    <v-btn
                      v-bind="tip"
                      icon="mdi-pencil-outline"
                      size="x-small"
                      variant="text"
                      @click="openEditLaunchParams(item.ticket_id)"
                    />
                  </template>
                  <span>Параметры → новый запуск</span>
                </v-tooltip>
                <v-tooltip location="top">
                  <template #activator="{ props: tip }">
                    <v-btn
                      v-if="item.status === 'running' || item.status === 'queued'"
                      v-bind="tip"
                      :icon="streamingTicketId === item.ticket_id ? 'mdi-antenna' : 'mdi-antenna-off'"
                      size="x-small"
                      variant="text"
                      :color="streamingTicketId === item.ticket_id ? 'primary' : undefined"
                      @click="toggleLive(item.ticket_id)"
                    />
                  </template>
                  <span>{{
                    streamingTicketId === item.ticket_id ? "Отключить поток" : "Поток прогресса"
                  }}</span>
                </v-tooltip>
                <v-tooltip location="top">
                  <template #activator="{ props: tip }">
                    <v-btn
                      v-if="item.status === 'running' || item.status === 'queued'"
                      v-bind="tip"
                      icon="mdi-close-circle-outline"
                      size="x-small"
                      variant="text"
                      @click="cancelRun(item.ticket_id)"
                    />
                  </template>
                  <span>Отменить</span>
                </v-tooltip>
              </div>
            </template>
          </v-data-table>
          <p v-if="!filteredRuns.length" class="text-caption text-medium-emphasis mt-2">
            Нет активных задач по выбранному источнику или все завершены — см. журнал ниже.
          </p>
        </v-col>
      </v-row>

      <v-row class="mb-2">
        <v-col cols="12">
          <h2 class="text-subtitle-1 font-weight-medium mb-1">Журнал</h2>
          <p class="text-caption text-medium-emphasis mb-3">
            История запусков сохраняется в базе и доступна после очистки очереди.
          </p>
          <v-data-table
            :headers="historyHeaders"
            :items="filteredHistoryRows"
            :loading="loading"
            density="compact"
            class="slms-data-table elevation-0 rounded-lg border"
            :items-per-page="50"
            hide-default-footer
          >
            <template #[`item.scenario_slug`]="{ item }">
              <div class="d-flex align-start gap-1">
                <div class="d-flex flex-column">
                  <span class="font-weight-medium">{{ scenarioTitle(item.scenario_slug) }}</span>
                  <span class="text-caption text-medium-emphasis">{{ item.scenario_slug }}</span>
                </div>
                <v-tooltip v-if="item.ticket_id" location="top">
                  <template #activator="{ props: tip }">
                    <v-icon v-bind="tip" size="14" icon="mdi-information-outline" />
                  </template>
                  <span class="font-mono text-caption">Идентификатор: {{ item.ticket_id }}</span>
                </v-tooltip>
              </div>
            </template>
            <template #[`item.is_browser`]="{ item }">
              <v-chip size="x-small" :color="item.is_browser ? 'primary' : 'default'" variant="tonal">
                {{ item.is_browser ? "Браузер" : "API" }}
              </v-chip>
            </template>
            <template #[`item.trigger`]="{ item }">
              <v-chip size="x-small" variant="flat" :color="triggerChipColor(item.trigger)">
                {{ triggerLabel(item.trigger) }}
              </v-chip>
              <router-link
                v-if="item.schedule_id"
                :to="scheduleLink(item.schedule_id)"
                class="text-caption ml-1"
              >
                <v-icon size="16" icon="mdi-calendar-clock" />
              </router-link>
            </template>
            <template #[`item.status`]="{ item }">
              {{ statusLabelRu(item.status) }}
            </template>
            <template #[`item.execution_mode`]="{ item }">
              {{ executionModeLabel(item.execution_mode) }}
            </template>
            <template #[`item.created_at`]="{ item }">
              {{ formatDateTime(item.created_at) }}
            </template>
            <template #[`item.finished_at`]="{ item }">
              {{ item.finished_at ? formatDateTime(item.finished_at) : "—" }}
            </template>
            <template #[`item.actions`]="{ item }">
              <v-btn size="x-small" variant="text" @click="openEditLaunchParams(item.ticket_id)">
                Параметры
              </v-btn>
            </template>
          </v-data-table>
        </v-col>
      </v-row>

      <v-snackbar v-model="snack.open" :color="snack.color" timeout="6000">
        {{ snack.text }}
      </v-snackbar>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from "vue";

import { apiFetch, openAuthorizedEventStream } from "@/api/client";
import OrchestratorSubmitDialog from "@/components/orchestrator/OrchestratorSubmitDialog.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import type { Scenario } from "@/types/scenario";
import { useNotifications } from "@/composables/useNotifications";

type TicketStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

interface OrchestratorRun {
  ticket_id: string;
  scenario_slug: string;
  status: TicketStatus | string;
  progress_pct: number;
  progress_message?: string;
  execution_mode?: "auto" | "headless" | "headed";
  started_at?: string;
  celery_task_id?: string;
  trigger?: string;
  schedule_id?: string | null;
  priority?: number;
}

interface QueueDepthState {
  active: number;
  queued: number;
  max_concurrent: number;
  available_slots: number;
}

interface OrchestratorHealth extends QueueDepthState {
  redis_ok: boolean;
  queue_sla_seconds?: number;
  queued_over_sla_count?: number;
}

interface OrchestratorHistoryRow {
  id: string;
  ticket_id: string;
  scenario_slug: string;
  scenario_run_id: string | null;
  celery_task_id: string;
  execution_mode: string;
  priority: number;
  is_browser: boolean;
  status: string;
  created_at: string;
  finished_at: string | null;
  trigger?: string;
  schedule_id?: string | null;
}

const runs = ref<OrchestratorRun[]>([]);
const historyRows = ref<OrchestratorHistoryRow[]>([]);
const redisOk = ref(true);
const queueDepth = ref<QueueDepthState>({
  active: 0,
  queued: 0,
  max_concurrent: 3,
  available_slots: 3,
});
/** Порог SLA и число «зависших» queued из GET /api/orchestrator/health (БД). */
const healthQueueSlaSeconds = ref(600);
const healthQueuedOverSla = ref(0);
const loading = ref(false);
const snack = ref({ open: false, text: "", color: "info" });
const { addNotification } = useNotifications();
const scenarioCatalog = ref<Scenario[]>([]);
const submitDialogOpen = ref(false);
const submitEditTicketId = ref<string | null>(null);

const triggerFilter = ref<"all" | "manual" | "scheduled">("all");
const triggerFilterItems = [
  { title: "Все", value: "all" },
  { title: "Вручную", value: "manual" },
  { title: "По расписанию", value: "scheduled" },
];

const activeRunsHeaders = [
  { title: "Сценарий", key: "scenario_slug", sortable: false, minWidth: "200px" },
  { title: "Статус", key: "status", sortable: false, width: "160px" },
  { title: "Источник", key: "trigger", sortable: false, width: "120px" },
  { title: "Приор.", key: "priority", width: "72px" },
  { title: "Прогресс", key: "progress", sortable: false, minWidth: "140px" },
  { title: "Начало", key: "started_at", width: "120px" },
  { title: "", key: "actions", sortable: false, width: "132px", align: "end" as const },
];

const historyHeaders = [
  { title: "Сценарий", key: "scenario_slug", sortable: false, width: "220px" },
  { title: "Источник", key: "trigger", sortable: false, width: "120px" },
  { title: "Статус", key: "status" },
  { title: "Приор.", key: "priority", width: "72px" },
  { title: "Режим окна", key: "execution_mode" },
  { title: "Тип", key: "is_browser", sortable: false },
  { title: "Начало", key: "created_at" },
  { title: "Завершение", key: "finished_at" },
  { title: "Действия", key: "actions", sortable: false, width: "120px", align: "end" as const },
];

const kanbanColumns: { key: TicketStatus; title: string; chipColor: string }[] = [
  { key: "queued", title: "В очереди", chipColor: "info" },
  { key: "running", title: "Выполняется", chipColor: "primary" },
  { key: "completed", title: "Завершено", chipColor: "success" },
  { key: "failed", title: "Ошибка", chipColor: "error" },
  { key: "cancelled", title: "Отменено", chipColor: "warning" },
];

const scenarioTitle = (slug: string) => scenarioCatalog.value.find((s) => s.slug === slug)?.title ?? slug;

function runTypeLabel(r: OrchestratorRun): string {
  const sc = scenarioCatalog.value.find((s) => s.slug === r.scenario_slug);
  if (sc?.scenario_type === "browser") return "Браузер";
  if (sc?.scenario_type === "api") return "API";
  return "—";
}

function executionModeLabel(mode?: string | null): string {
  const m = String(mode ?? "auto");
  if (m === "headless") return "Без окна";
  if (m === "headed") return "С окном";
  return "Авто";
}

function statusLabelRu(status: string): string {
  const s = String(status).toLowerCase();
  const map: Record<string, string> = {
    queued: "В очереди",
    running: "Выполняется",
    completed: "Завершено",
    failed: "Ошибка",
    cancelled: "Отменено",
  };
  return map[s] ?? status;
}

function formatDateTime(iso: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "medium" });
}

function formatShortTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString("ru-RU", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
}

const filteredRuns = computed(() => {
  const f = triggerFilter.value;
  if (f === "all") return runs.value;
  return runs.value.filter((r) => (r.trigger || "manual") === f);
});

const filteredHistoryRows = computed(() => {
  const f = triggerFilter.value;
  if (f === "all") return historyRows.value;
  return historyRows.value.filter((r) => (r.trigger || "manual") === f);
});

const bucketed = computed<Record<TicketStatus, OrchestratorRun[]>>(() => {
  const out: Record<TicketStatus, OrchestratorRun[]> = {
    queued: [],
    running: [],
    completed: [],
    failed: [],
    cancelled: [],
  };
  for (const run of filteredRuns.value) {
    const status = String(run.status) as TicketStatus;
    if (status in out) out[status].push(run);
  }
  return out;
});

function triggerLabel(t?: string | null): string {
  if (t === "scheduled") return "По расписанию";
  return "Вручную";
}

function triggerChipColor(t?: string | null): string {
  if (t === "scheduled") return "secondary";
  return "grey";
}

function scheduleLink(scheduleId: string) {
  return { path: "/admin/monitoring", query: { tab: "schedules", highlight: scheduleId } };
}

const slaQueueMinutes = computed(() => Math.max(1, Math.round(healthQueueSlaSeconds.value / 60)));

let poll: ReturnType<typeof setInterval> | null = null;

const liveProgress = reactive<Record<string, { pct: number; message: string }>>({});
let streamAbort: AbortController | null = null;
const streamingTicketId = ref<string | null>(null);

function displayPct(r: OrchestratorRun): number {
  const live = liveProgress[r.ticket_id];
  if (live) return live.pct;
  return r.progress_pct;
}

function displayMsg(r: OrchestratorRun): string {
  const live = liveProgress[r.ticket_id];
  if (live?.message) return live.message;
  return r.progress_message || "";
}

async function toggleLive(ticketId: string) {
  if (streamingTicketId.value === ticketId) {
    streamAbort?.abort();
    streamAbort = null;
    streamingTicketId.value = null;
    return;
  }
  streamAbort?.abort();
  streamAbort = new AbortController();
  streamingTicketId.value = ticketId;
  if (!liveProgress[ticketId]) {
    liveProgress[ticketId] = { pct: 0, message: "" };
  }
  try {
    await openAuthorizedEventStream(
      `/api/orchestrator/runs/${encodeURIComponent(ticketId)}/stream`,
      (data) => {
        try {
          const j = JSON.parse(data) as {
            progress?: number;
            message?: string;
            done?: boolean;
            error?: boolean;
            cancelled?: boolean;
          };
          if (!liveProgress[ticketId]) {
            liveProgress[ticketId] = { pct: 0, message: "" };
          }
          if (typeof j.progress === "number") liveProgress[ticketId].pct = j.progress;
          if (j.message) liveProgress[ticketId].message = j.message;
          if (j.done || j.error || j.cancelled) {
            streamAbort?.abort();
            streamingTicketId.value = null;
            void refresh();
          }
        } catch {
          /* ignore */
        }
      },
      streamAbort.signal,
    );
  } catch {
    /* stream ended or aborted */
  }
  if (streamingTicketId.value === ticketId) {
    streamingTicketId.value = null;
  }
}

async function refresh() {
  loading.value = true;
  try {
    const [runsData, healthData, historyData] = await Promise.all([
      apiFetch<OrchestratorRun[]>("/api/orchestrator/runs"),
      apiFetch<OrchestratorHealth>("/api/orchestrator/health"),
      apiFetch<OrchestratorHistoryRow[]>("/api/orchestrator/history?limit=50"),
    ]);
    runs.value = runsData;
    queueDepth.value = {
      active: healthData.active,
      queued: healthData.queued,
      max_concurrent: healthData.max_concurrent,
      available_slots: healthData.available_slots,
    };
    redisOk.value = healthData.redis_ok;
    healthQueueSlaSeconds.value = healthData.queue_sla_seconds ?? 600;
    healthQueuedOverSla.value = healthData.queued_over_sla_count ?? 0;
    historyRows.value = historyData;
  } finally {
    loading.value = false;
  }
}

async function loadScenarioCatalog() {
  scenarioCatalog.value = await apiFetch<Scenario[]>("/api/scenarios/");
}

function onSubmitSuccess() {
  snack.value = { open: true, text: "Задача поставлена в очередь", color: "success" };
  void refresh();
}

function openNewLaunch() {
  submitEditTicketId.value = null;
  submitDialogOpen.value = true;
}

function openEditLaunchParams(ticketId: string) {
  submitEditTicketId.value = ticketId;
  submitDialogOpen.value = true;
}

watch(submitDialogOpen, (open) => {
  if (!open) submitEditTicketId.value = null;
});

async function cancelRun(ticketId: string) {
  try {
    await apiFetch(`/api/orchestrator/runs/${ticketId}/cancel`, { method: "POST" });
    snack.value = { open: true, text: "Запрос на отмену отправлен", color: "info" };
    addNotification({
      kind: "orchestrator",
      severity: "warning",
      title: "Отмена задачи",
      message: "Запрос обработан",
      to: "/orchestrator",
    });
    await refresh();
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Не удалось отменить";
    snack.value = {
      open: true,
      text: msg,
      color: "error",
    };
    addNotification({
      kind: "orchestrator",
      severity: "error",
      title: "Ошибка отмены",
      message: msg,
      to: "/orchestrator",
    });
  }
}

onMounted(async () => {
  await loadScenarioCatalog();
  await refresh();
  poll = setInterval(refresh, 3000);
});

onUnmounted(() => {
  if (poll) clearInterval(poll);
  streamAbort?.abort();
  streamAbort = null;
});
</script>

<style scoped>
.orchestrator-active-table :deep(tbody tr) {
  vertical-align: top;
}
</style>
