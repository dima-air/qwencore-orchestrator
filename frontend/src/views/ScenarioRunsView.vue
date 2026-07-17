<template>
  <SlmsAppLayout title="Журнал сценариев" @logout="authLogout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader
        title="Журнал запусков сценариев"
        subtitle="История выполнений (scenario_runs): статус, параметры, ошибки. Фильтр по типу; slug может передаваться в URL."
      />
      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4 rounded" />
      <v-alert v-if="err" type="error" class="mb-4">
        {{ err }}
      </v-alert>
      <SlmsPageFilters v-if="!loading && !err">
        <v-row dense>
          <v-col cols="12" md="4">
            <v-select
              v-model="typeFilter"
              :items="typeItems"
              label="Тип сценария"
              density="compact"
              hide-details
              clearable
            />
          </v-col>
        </v-row>
      </SlmsPageFilters>
      <p v-if="!loading && !err" class="text-body-2 text-medium-emphasis mb-4">
        Записей: {{ total }} (показано {{ items.length }}, лимит {{ limit }})
        <span v-if="slugFilter"> · slug: <code>{{ slugFilter }}</code></span>
        <span v-if="typeFilter"> · тип: <code>{{ typeFilter }}</code></span>
      </p>
      <SlmsCard v-if="!loading && !err">
        <SlmsDataTable :headers="headers" :items="items" :items-per-page="25" no-data-text="Нет записей">
          <template #[`item.created_at`]="{ item }">
            {{ formatDt(item.created_at) }}
          </template>
          <template #[`item.finished_at`]="{ item }">
            {{ item.finished_at ? formatDt(item.finished_at) : "—" }}
          </template>
          <template #[`item.status`]="{ item }">
            <v-chip size="small" :color="statusColor(item.status)" variant="tonal">
              {{ item.status }}
            </v-chip>
          </template>
          <template #[`item.parameters_summary`]="{ item }">
            <span class="text-truncate d-inline-block" style="max-width: 220px" :title="jsonStr(item.parameters_summary)">
              {{ jsonStr(item.parameters_summary) }}
            </span>
          </template>
          <template #[`item.result_summary`]="{ item }">
            <span class="text-truncate d-inline-block" style="max-width: 180px" :title="jsonStr(item.result_summary)">
              {{ jsonStr(item.result_summary) }}
            </span>
          </template>
          <template #[`item.error_message`]="{ item }">
            <span
              v-if="item.error_message"
              class="text-error text-truncate d-inline-block"
              style="max-width: 200px"
              :title="item.error_message"
            >
              {{ item.error_message }}
            </span>
            <span v-else>—</span>
          </template>
          <template #[`item.actions`]="{ item }">
            <SlmsBtn
              icon="mdi-text-box-outline"
              variant="text"
              size="small"
              aria-label="Подробности записи"
              @click="openDetail(item)"
            />
          </template>
        </SlmsDataTable>
      </SlmsCard>
    </v-container>

    <v-navigation-drawer v-model="drawer" location="end" temporary width="440">
      <v-toolbar density="compact" title="Детали записи" />
      <v-card-text v-if="selected">
        <div class="text-caption text-medium-emphasis mb-2">
          {{ selected.scenario_slug }} · {{ formatDt(selected.created_at) }}
        </div>
        <div class="text-subtitle-2 mb-1">
          Параметры (сводка)
        </div>
        <pre class="slms-json-block mb-4">{{ prettyJson(selected.parameters_summary) }}</pre>
        <div class="text-subtitle-2 mb-1">
          Результат (сводка)
        </div>
        <pre class="slms-json-block mb-4">{{ prettyJson(selected.result_summary) }}</pre>
        <div class="text-subtitle-2 mb-1">
          Ошибка
        </div>
        <pre class="slms-json-block">{{ selected.error_message || "—" }}</pre>
      </v-card-text>
    </v-navigation-drawer>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { apiFetch } from "@/api/client";
import SlmsPageFilters from "@/components/layout/SlmsPageFilters.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsDataTable from "@/components/SlmsDataTable.vue";
import type { SlmsTableHeader } from "@/components/SlmsDataTable.vue";
import { useLogout } from "@/composables/useLogout";

type ScenarioRunRow = {
  id: string;
  created_at: string;
  finished_at: string | null;
  scenario_slug: string;
  scenario_type: string;
  trigger: string;
  celery_task_id: string | null;
  status: string;
  duration_ms: number | null;
  parameters_summary: Record<string, unknown> | null;
  result_summary: Record<string, unknown> | null;
  error_message: string | null;
  user_login: string | null;
  sdo_connection_name: string | null;
};

const route = useRoute();
const { logout: authLogout } = useLogout();
const loading = ref(true);
const err = ref("");
const items = ref<ScenarioRunRow[]>([]);
const total = ref(0);
const limit = 100;
const slugFilter = ref("");
const typeFilter = ref<string | null>(null);
const typeItems = [
  { title: "API", value: "api" },
  { title: "Browser", value: "browser" },
];
const drawer = ref(false);
const selected = ref<ScenarioRunRow | null>(null);

const headers: readonly SlmsTableHeader[] = [
  { title: "", key: "actions", sortable: false, width: "52px" },
  { title: "Время", key: "created_at", sortable: true, width: "160px" },
  { title: "Сценарий", key: "scenario_slug", sortable: true },
  { title: "Тип", key: "scenario_type", sortable: true, width: "90px" },
  { title: "СДО", key: "sdo_connection_name", sortable: true },
  { title: "Кто", key: "user_login", sortable: true, width: "100px" },
  { title: "Триггер", key: "trigger", sortable: true, width: "90px" },
  { title: "Статус", key: "status", sortable: true, width: "110px" },
  { title: "мс", key: "duration_ms", sortable: true, width: "72px" },
  { title: "Параметры (сводка)", key: "parameters_summary", sortable: false },
  { title: "Результат", key: "result_summary", sortable: false },
  { title: "Ошибка", key: "error_message", sortable: false },
  { title: "Завершено", key: "finished_at", sortable: true, width: "160px" },
];

function formatDt(iso: string): string {
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function jsonStr(v: unknown): string {
  if (v == null) return "—";
  try {
    return JSON.stringify(v);
  } catch {
    return String(v);
  }
}

function prettyJson(v: unknown): string {
  if (v == null) return "—";
  try {
    return JSON.stringify(v, null, 2);
  } catch {
    return String(v);
  }
}

function statusColor(s: string): string {
  if (s === "success") return "success";
  if (s === "failure") return "error";
  if (s === "queued") return "warning";
  return "default";
}

function openDetail(row: ScenarioRunRow) {
  selected.value = row;
  drawer.value = true;
}

async function load() {
  loading.value = true;
  err.value = "";
  const slug = typeof route.query.slug === "string" ? route.query.slug.trim() : "";
  slugFilter.value = slug;
  const slugQ = slug ? `&slug=${encodeURIComponent(slug)}` : "";
  const typeQ = typeFilter.value ? `&scenario_type=${encodeURIComponent(typeFilter.value)}` : "";
  try {
    const res = await apiFetch<{ items: ScenarioRunRow[]; total: number }>(
      `/api/scenario-runs?limit=${limit}&offset=0${slugQ}${typeQ}`,
    );
    items.value = res.items;
    total.value = res.total;
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    loading.value = false;
  }
}

watch(
  () => route.query.slug,
  () => {
    void load();
  },
);

watch(typeFilter, () => {
  void load();
});

onMounted(() => {
  void load();
});
</script>

<style scoped>
.slms-json-block {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
  font-size: 0.8rem;
  line-height: 1.45;
  white-space: pre-wrap;
  word-break: break-word;
  margin: 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgb(var(--v-theme-surface-variant));
  color: rgb(var(--v-theme-on-surface-variant));
}
</style>
