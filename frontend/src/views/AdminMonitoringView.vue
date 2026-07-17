<template>
  <SlmsAppLayout title="Мониторинг" @logout="logout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader
        title="Мониторинг"
        subtitle="Пользователи онлайн, история посещений и активные задачи Celery."
      />

      <v-btn-toggle v-model="tab" mandatory divided density="compact" class="mb-6">
        <v-btn value="online" prepend-icon="mdi-chart-timeline-variant">Online</v-btn>
        <v-btn value="visits" prepend-icon="mdi-calendar">Посещения</v-btn>
        <v-btn value="tasks" prepend-icon="mdi-playlist-check">Задачи</v-btn>
        <v-btn value="schedules" prepend-icon="mdi-calendar-clock">Расписания</v-btn>
      </v-btn-toggle>

      <v-alert v-if="error" type="error" class="mb-4" density="compact" closable @click:close="error = ''">
        {{ error }}
      </v-alert>

      <div v-show="tab === 'online'">
        <v-card class="pa-4 mb-4 rounded-lg" variant="outlined">
          <div class="text-subtitle-2 mb-2">В системе по ролям</div>
          <div class="d-flex flex-wrap gap-3">
            <div
              v-for="s in onlineSummary"
              :key="s.role"
              class="px-4 py-2 rounded slms-monitoring-chip"
            >
              <span class="text-caption text-medium-emphasis">{{ s.label }}</span>
              <span class="ml-2 font-weight-medium">{{ s.count }}</span>
            </div>
          </div>
        </v-card>
        <v-row dense class="mb-3">
          <v-col cols="12" md="4">
            <v-text-field
              v-model="onlineSearch"
              label="Поиск"
              density="compact"
              variant="outlined"
              hide-details
              @keyup.enter="loadOnline"
            />
          </v-col>
          <v-col cols="12" md="3">
            <v-select
              v-model="onlineRole"
              :items="onlineRoleItems"
              label="Роль"
              density="compact"
              variant="outlined"
              hide-details
              clearable
            />
          </v-col>
          <v-col cols="12" md="2" class="d-flex align-center">
            <SlmsBtn :loading="onlineLoading" @click="loadOnline">Обновить</SlmsBtn>
          </v-col>
        </v-row>
        <v-table density="compact" class="rounded-lg border">
          <thead>
            <tr>
              <th>Пользователь</th>
              <th>Роль</th>
              <th>Вход</th>
              <th>Последняя активность</th>
              <th>IP</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in onlineItems" :key="row.id">
              <td>{{ row.displayName || row.email || row.userId }}</td>
              <td>{{ row.role }}</td>
              <td>{{ fmt(row.loginAt) }}</td>
              <td>{{ fmt(row.lastActivityAt) }}</td>
              <td>{{ row.ipAddress ?? "—" }}</td>
            </tr>
            <tr v-if="!onlineLoading && onlineItems.length === 0">
              <td colspan="5" class="text-center text-medium-emphasis py-8">
                Нет активных сессий за последние {{ onlineTimeoutMin }} мин.
              </td>
            </tr>
          </tbody>
        </v-table>
      </div>

      <div v-show="tab === 'visits'">
        <v-row dense class="mb-3">
          <v-col cols="12" md="3">
            <v-text-field v-model="visitsSearch" label="Поиск" density="compact" variant="outlined" hide-details />
          </v-col>
          <v-col cols="12" md="2" class="d-flex align-center">
            <SlmsBtn @click="loadVisits">Обновить</SlmsBtn>
          </v-col>
        </v-row>
        <v-table density="compact" class="rounded-lg border mb-6">
          <thead>
            <tr>
              <th>Пользователь</th>
              <th>Email</th>
              <th>Сессий</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in visitsItems" :key="row.userId">
              <td>{{ row.displayName }}</td>
              <td>{{ row.email }}</td>
              <td>{{ row.visitsCount }}</td>
            </tr>
          </tbody>
        </v-table>
        <div class="text-subtitle-2 mb-2">Уникальные посетители по дням</div>
        <v-row dense class="mb-2">
          <v-col cols="6" md="2">
            <v-select v-model="chartYear" :items="yearItems" label="Год" density="compact" variant="outlined" hide-details />
          </v-col>
          <v-col cols="6" md="2">
            <v-select v-model="chartMonth" :items="monthItems" label="Месяц" density="compact" variant="outlined" hide-details />
          </v-col>
          <v-col cols="12" md="2" class="d-flex align-center">
            <SlmsBtn @click="loadChart">График</SlmsBtn>
          </v-col>
        </v-row>
        <div class="d-flex align-end gap-1 flex-wrap slms-chart-area pa-4 rounded-lg border">
          <div
            v-for="bar in chartBars"
            :key="bar.day"
            class="slms-chart-bar-wrap text-center"
            :title="`День ${bar.day}: ${bar.uniqueVisitors}`"
          >
            <div class="slms-chart-bar" :style="{ height: `${bar.pct}px` }" />
            <div class="text-caption mt-1">{{ bar.day }}</div>
          </div>
        </div>
        <div class="mt-4">
          <SlmsBtn variant="outlined" color="error" @click="clearVisits">Очистить лог посещений</SlmsBtn>
        </div>
      </div>

      <div v-show="tab === 'tasks'">
        <p class="text-body-2 text-medium-emphasis mb-3">
          Незавершённые запуски сценариев (таблица <code class="text-caption">scenario_runs</code>) и активные задачи
          Celery. Пока открыта эта вкладка, списки обновляются каждые 5 секунд.
        </p>
        <div class="d-flex flex-wrap align-center ga-3 mb-4">
          <SlmsBtn :loading="scenarioActiveLoading" @click="loadScenarioRunsActive">Обновить сценарии</SlmsBtn>
          <SlmsBtn :loading="tasksLoading" @click="loadTasks">Обновить Celery</SlmsBtn>
          <SlmsBtn
            v-if="scenarioActiveItems.length > 0"
            color="error"
            variant="outlined"
            :loading="cancelAllLoading"
            @click="cancelAllRuns"
          >
            Отменить все
          </SlmsBtn>
        </div>

        <div class="text-subtitle-2 mb-2">Сценарии: в очереди / выполняются</div>
        <p class="text-caption text-medium-emphasis mb-2">
          Фоновые сценарии (например удаление файлов через Celery) создают запись со статусом «В очереди», затем «Выполняется»,
          пока worker не завершит работу. Для задач с отчётом прогресса в Celery показываются процент и краткое сообщение
          (обновление раз в несколько секунд).
        </p>
        <v-table density="compact" class="rounded-lg border mb-8">
          <thead>
            <tr>
              <th>Сценарий</th>
              <th>Статус</th>
              <th>Прогресс</th>
              <th>Длительность</th>
              <th>Пользователь</th>
              <th>СДО</th>
              <th>Celery task</th>
              <th>Старт</th>
              <th style="width: 120px">Действия</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in scenarioActiveItems" :key="row.id">
              <td>
                <span class="font-weight-medium">{{ row.scenario_slug }}</span>
                <span class="text-caption text-medium-emphasis d-block">{{ row.scenario_type }} · {{ row.trigger }}</span>
              </td>
              <td>{{ scenarioStatusLabel(row.status) }}</td>
              <td class="slms-monitoring-progress-cell">
                <template v-if="row.celery_progress_pct != null">
                  <div class="text-body-2 font-weight-medium">{{ row.celery_progress_pct }}%</div>
                  <v-progress-linear
                    :model-value="row.celery_progress_pct"
                    color="primary"
                    height="6"
                    rounded
                    class="mt-1 mb-1"
                  />
                </template>
                <div
                  v-if="row.celery_progress_message"
                  class="text-caption text-medium-emphasis text-break"
                >
                  {{ row.celery_progress_message }}
                </div>
                <span
                  v-if="row.celery_progress_pct == null && !row.celery_progress_message"
                  class="text-medium-emphasis"
                >
                  —
                </span>
              </td>
              <td>{{ formatElapsed(row.elapsed_seconds) }}</td>
              <td>{{ row.user_login ?? "—" }}</td>
              <td>{{ row.sdo_connection_name ?? "—" }}</td>
              <td class="text-caption text-break">{{ row.celery_task_id ?? "—" }}</td>
              <td class="text-caption">{{ fmt(row.created_at) }}</td>
              <td class="text-no-wrap">
                <v-btn
                  size="x-small"
                  variant="text"
                  color="warning"
                  icon="mdi-stop-circle-outline"
                  title="Отменить"
                  @click="cancelRun(row.id)"
                />
                <v-btn
                  size="x-small"
                  variant="text"
                  color="error"
                  icon="mdi-delete-outline"
                  title="Удалить"
                  @click="deleteRun(row.id)"
                />
              </td>
            </tr>
            <tr v-if="!scenarioActiveLoading && scenarioActiveItems.length === 0">
              <td colspan="9" class="text-center text-medium-emphasis py-8">
                Нет незавершённых запусков сценариев
              </td>
            </tr>
          </tbody>
        </v-table>

        <div class="text-subtitle-2 mb-2">Celery (inspect active)</div>
        <p class="text-body-2 text-medium-emphasis mb-2">
          Снимок с воркеров; если worker недоступен, таблица будет пустой.
        </p>
        <v-table density="compact" class="rounded-lg border">
          <thead>
            <tr>
              <th>ID</th>
              <th>Имя</th>
              <th>Worker</th>
              <th>Детали</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, i) in taskItems" :key="i">
              <td>{{ row.id ?? "—" }}</td>
              <td>{{ row.name ?? "—" }}</td>
              <td>{{ row.worker }}</td>
              <td class="text-caption">{{ row.detail ?? "—" }}</td>
            </tr>
            <tr v-if="!tasksLoading && taskItems.length === 0">
              <td colspan="4" class="text-center text-medium-emphasis py-8">Нет активных задач или broker недоступен</td>
            </tr>
          </tbody>
        </v-table>
      </div>

      <div v-show="tab === 'schedules'">
        <p class="text-body-2 text-medium-emphasis mb-3">
          Плановые запуски сценариев (cron / interval / one-time). Управление:
          <code class="text-caption">/api/admin/scenario-schedules</code>
        </p>
        <div class="d-flex flex-wrap align-center ga-3 mb-4">
          <SlmsBtn :loading="schedulesLoading" @click="loadSchedules">Обновить</SlmsBtn>
          <SlmsBtn color="primary" @click="openCreateSchedule">Создать расписание</SlmsBtn>
        </div>
        <ScenarioScheduleDialog
          v-model="scheduleDialogOpen"
          :edit-schedule-id="scheduleEditId"
          allow-slug-edit
          scenario-slug=""
          :payload-template="{}"
          :scenario-slug-options="scenarioSlugList"
          @created="onScheduleMutated"
          @updated="onScheduleMutated"
        />
        <v-table density="compact" class="rounded-lg border">
          <thead>
            <tr>
              <th>Сценарий</th>
              <th>Тип</th>
              <th>Включено</th>
              <th>Следующий запуск (UTC)</th>
              <th>Последний запуск</th>
              <th>Ошибка</th>
              <th class="text-end">Действия</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in scheduleItems" :key="row.id">
              <td>
                <span class="font-weight-medium">{{ row.scenario_slug }}</span>
                <span class="text-caption text-medium-emphasis d-block">{{ row.title || "—" }}</span>
              </td>
              <td>{{ row.schedule_type }}</td>
              <td>{{ row.enabled ? "да" : "нет" }}</td>
              <td class="text-caption">{{ row.next_run_at ? fmt(row.next_run_at) : "—" }}</td>
              <td class="text-caption">{{ row.last_run_at ? fmt(row.last_run_at) : "—" }}</td>
              <td class="text-caption text-error">{{ row.last_error || "—" }}</td>
              <td class="text-end text-no-wrap">
                <v-btn size="x-small" variant="text" @click="openEditSchedule(row.id)">Изменить</v-btn>
                <v-btn size="x-small" variant="text" color="primary" :loading="scheduleRunLoading === row.id" @click="runScheduleNow(row.id)">
                  Сейчас
                </v-btn>
                <v-btn size="x-small" variant="text" color="error" @click="deleteSchedule(row.id)">Удалить</v-btn>
              </td>
            </tr>
            <tr v-if="!schedulesLoading && scheduleItems.length === 0">
              <td colspan="7" class="text-center text-medium-emphasis py-8">Нет расписаний</td>
            </tr>
          </tbody>
        </v-table>
      </div>

      <v-snackbar v-model="scheduleSnack.open" :color="scheduleSnack.color" timeout="4000">
        {{ scheduleSnack.text }}
      </v-snackbar>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { apiFetch } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import ScenarioScheduleDialog from "@/components/scenarios/ScenarioScheduleDialog.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";

const { logout } = useLogout();
const route = useRoute();

const tab = ref<"online" | "visits" | "tasks" | "schedules">("online");
const error = ref("");
const onlineTimeoutMin = 15;

const onlineSummary = ref<{ role: string; label: string; count: number }[]>([]);
const onlineItems = ref<
  {
    id: string;
    userId: string;
    displayName: string | null;
    email: string | null;
    role: string;
    loginAt: string;
    lastActivityAt: string;
    ipAddress?: string | null;
  }[]
>([]);
const onlineLoading = ref(false);
const onlineSearch = ref("");
const onlineRole = ref<string | null>(null);
const onlineRoleItems = computed(() => {
  const roles = new Set<string>();
  for (const s of onlineSummary.value) roles.add(s.role);
  return [...roles].sort();
});

const visitsItems = ref<{ userId: string; displayName: string; email: string; visitsCount: number }[]>([]);
const visitsSearch = ref("");

const chartYear = ref(new Date().getFullYear());
const chartMonth = ref(new Date().getMonth() + 1);
const chartBars = ref<{ day: number; uniqueVisitors: number; pct: number }[]>([]);
const yearItems = computed(() => {
  const y = new Date().getFullYear();
  return [y - 1, y, y + 1];
});
const monthItems = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

const taskItems = ref<{ id?: string; name?: string; worker: string; detail?: string | null }[]>([]);
const tasksLoading = ref(false);

type ActiveScenarioRow = {
  id: string;
  created_at: string;
  scenario_slug: string;
  scenario_type: string;
  trigger: string;
  status: string;
  celery_task_id: string | null;
  celery_progress_pct: number | null;
  celery_progress_message: string | null;
  user_login: string | null;
  sdo_connection_name: string | null;
  elapsed_seconds: number;
};

const scenarioActiveItems = ref<ActiveScenarioRow[]>([]);
const scenarioActiveLoading = ref(false);

type ScheduleRow = {
  id: string;
  scenario_slug: string;
  title: string;
  schedule_type: string;
  enabled: boolean;
  next_run_at: string | null;
  last_run_at: string | null;
  last_error: string | null;
};
const scheduleItems = ref<ScheduleRow[]>([]);
const schedulesLoading = ref(false);
const scheduleDialogOpen = ref(false);
const scheduleEditId = ref<string | null>(null);
const scenarioSlugList = ref<string[]>([]);
const scheduleRunLoading = ref<string | null>(null);
const scheduleSnack = ref({ open: false, text: "", color: "info" });

let tasksPollTimer: ReturnType<typeof setInterval> | null = null;

function stopTasksPolling() {
  if (tasksPollTimer) {
    clearInterval(tasksPollTimer);
    tasksPollTimer = null;
  }
}

function startTasksPolling() {
  stopTasksPolling();
  void loadScenarioRunsActive(false);
  void loadTasks(false);
  tasksPollTimer = setInterval(() => {
    void loadScenarioRunsActive(true);
    void loadTasks(true);
  }, 5000);
}

function applyTabFromRouteQuery() {
  const t = route.query.tab;
  if (t === "tasks" || t === "visits" || t === "online" || t === "schedules") {
    tab.value = t;
  }
}

function scenarioStatusLabel(status: string) {
  if (status === "queued") return "В очереди";
  if (status === "running") return "Выполняется";
  return status;
}

function formatElapsed(sec: number) {
  if (sec < 60) return `${sec} с`;
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m} мин ${s} с`;
}

function fmt(iso: string) {
  try {
    return new Date(iso).toLocaleString("ru-RU");
  } catch {
    return iso;
  }
}

async function loadOnline() {
  onlineLoading.value = true;
  error.value = "";
  try {
    const params = new URLSearchParams();
    if (onlineSearch.value.trim()) params.set("search", onlineSearch.value.trim());
    if (onlineRole.value) params.set("role", onlineRole.value);
    params.set("page", "1");
    params.set("limit", "50");
    const data = await apiFetch<{
      summary: { role: string; label: string; count: number }[];
      items: typeof onlineItems.value;
    }>(`/api/admin/monitoring/online?${params}`);
    onlineSummary.value = data.summary ?? [];
    onlineItems.value = data.items ?? [];
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    onlineLoading.value = false;
  }
}

async function loadVisits() {
  error.value = "";
  try {
    const params = new URLSearchParams();
    if (visitsSearch.value.trim()) params.set("search", visitsSearch.value.trim());
    params.set("page", "1");
    params.set("limit", "100");
    const data = await apiFetch<{ items: typeof visitsItems.value }>(`/api/admin/monitoring/visits?${params}`);
    visitsItems.value = data.items ?? [];
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  }
}

async function loadChart() {
  error.value = "";
  try {
    const params = new URLSearchParams();
    params.set("year", String(chartYear.value));
    params.set("month", String(chartMonth.value));
    const data = await apiFetch<{ data: { day: number; uniqueVisitors: number }[] }>(
      `/api/admin/monitoring/visits/chart?${params}`,
    );
    const rows = data.data ?? [];
    const maxV = Math.max(1, ...rows.map((d) => d.uniqueVisitors));
    chartBars.value = rows.map((d) => ({
      ...d,
      pct: Math.round((d.uniqueVisitors / maxV) * 80) + 4,
    }));
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  }
}

async function clearVisits() {
  if (!window.confirm("Удалить все записи посещений?")) return;
  error.value = "";
  try {
    await apiFetch<{ deleted: number }>("/api/admin/monitoring/visits/clear", {
      method: "POST",
      json: {},
    });
    await loadVisits();
    await loadChart();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  }
}

const cancelAllLoading = ref(false);

async function cancelRun(runId: string) {
  if (!window.confirm("Отменить этот запуск?")) return;
  try {
    await apiFetch(`/api/admin/monitoring/scenario-runs/${runId}/cancel`, { method: "POST" });
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка отмены";
  }
  void loadScenarioRunsActive(true);
}

async function deleteRun(runId: string) {
  if (!window.confirm("Удалить запись запуска? Celery-задача также будет отменена.")) return;
  try {
    await apiFetch(`/api/admin/monitoring/scenario-runs/${runId}`, { method: "DELETE" });
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка удаления";
  }
  void loadScenarioRunsActive(true);
}

async function cancelAllRuns() {
  if (!window.confirm(`Отменить все ${scenarioActiveItems.value.length} незавершённых запусков?`)) return;
  cancelAllLoading.value = true;
  try {
    await apiFetch<{ cancelled: number }>("/api/admin/monitoring/scenario-runs/cancel-all", { method: "POST" });
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка массовой отмены";
  } finally {
    cancelAllLoading.value = false;
  }
  void loadScenarioRunsActive(true);
}

async function loadTasks(silent = false) {
  if (!silent) tasksLoading.value = true;
  error.value = "";
  try {
    const data = await apiFetch<{ items: typeof taskItems.value }>("/api/admin/monitoring/tasks");
    taskItems.value = data.items ?? [];
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    if (!silent) tasksLoading.value = false;
  }
}

async function loadSchedules() {
  schedulesLoading.value = true;
  error.value = "";
  try {
    const data = await apiFetch<ScheduleRow[]>("/api/admin/scenario-schedules");
    scheduleItems.value = data ?? [];
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    schedulesLoading.value = false;
  }
}

async function loadScenarioSlugs() {
  try {
    const all = await apiFetch<{ slug: string }[]>("/api/scenarios/");
    scenarioSlugList.value = all.map((s) => s.slug);
  } catch {
    scenarioSlugList.value = [];
  }
}

function openCreateSchedule() {
  scheduleEditId.value = null;
  scheduleDialogOpen.value = true;
}

function openEditSchedule(id: string) {
  scheduleEditId.value = id;
  scheduleDialogOpen.value = true;
}

function onScheduleMutated() {
  scheduleSnack.value = { open: true, text: "Расписание сохранено", color: "success" };
  void loadSchedules();
}

async function runScheduleNow(id: string) {
  scheduleRunLoading.value = id;
  error.value = "";
  try {
    await apiFetch(`/api/admin/scenario-schedules/${encodeURIComponent(id)}/run-now`, { method: "POST" });
    scheduleSnack.value = { open: true, text: "Запуск поставлен в очередь (оркестратор)", color: "success" };
    void loadSchedules();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    scheduleRunLoading.value = null;
  }
}

async function deleteSchedule(id: string) {
  if (!window.confirm("Удалить это расписание?")) return;
  error.value = "";
  try {
    await apiFetch(`/api/admin/scenario-schedules/${encodeURIComponent(id)}`, { method: "DELETE" });
    scheduleSnack.value = { open: true, text: "Расписание удалено", color: "success" };
    void loadSchedules();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  }
}

async function loadScenarioRunsActive(silent = false) {
  if (!silent) scenarioActiveLoading.value = true;
  error.value = "";
  try {
    const data = await apiFetch<{ items: ActiveScenarioRow[] }>("/api/admin/monitoring/scenario-runs/active");
    scenarioActiveItems.value = data.items ?? [];
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    if (!silent) scenarioActiveLoading.value = false;
  }
}

onMounted(() => {
  applyTabFromRouteQuery();
  void loadOnline();
  void loadVisits();
  void loadChart();
  void loadTasks();
  void loadSchedules();
  void loadScenarioSlugs();
  if (tab.value === "tasks") {
    startTasksPolling();
  }
});

onBeforeUnmount(() => {
  stopTasksPolling();
});

watch(tab, (t) => {
  stopTasksPolling();
  if (t === "online") void loadOnline();
  if (t === "visits") {
    void loadVisits();
    void loadChart();
  }
  if (t === "tasks") startTasksPolling();
  if (t === "schedules") void loadSchedules();
});

watch(
  () => route.query.tab,
  () => {
    applyTabFromRouteQuery();
    if (tab.value === "tasks") startTasksPolling();
  },
);
</script>

<style scoped>
.slms-monitoring-chip {
  background: rgb(var(--v-theme-surface));
  border: 1px solid rgb(var(--v-theme-outline-variant));
}

.slms-chart-area {
  min-height: 120px;
  align-items: flex-end;
  background: rgb(var(--v-theme-surface));
}

.slms-chart-bar-wrap {
  min-width: 14px;
}

.slms-chart-bar {
  width: 10px;
  margin: 0 auto;
  min-height: 4px;
  border-radius: 4px 4px 0 0;
  background: rgb(var(--v-theme-primary));
}

.slms-monitoring-progress-cell {
  min-width: 130px;
  max-width: 260px;
  vertical-align: top;
}
</style>
