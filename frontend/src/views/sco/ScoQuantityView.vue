<template>
  <div>
    <div class="slms-toolbar slms-toolbar--spread mb-2">
      <div class="d-flex align-center ga-2 flex-wrap">
        <ScoPeriodGranularityToggle class="flex-shrink-0" />
        <v-select
          v-model="periodId"
          class="sco-toolbar-period flex-grow-0"
          :items="periodItems"
          item-title="label"
          item-value="id"
          label="Период"
          density="compact"
          hide-details
          :loading="periodsLoading"
          clearable
        />
        <v-switch
          v-model="includePeriodsWithoutData"
          label="Пустые периоды"
          hide-details
          density="compact"
          color="primary"
        />
      </div>
      <SlmsBtn
        color="primary"
        density="compact"
        size="small"
        prepend-icon="mdi-refresh"
        :loading="loading"
        @click="fetchQuantity"
      >
        Обновить
      </SlmsBtn>
    </div>
    <v-alert v-if="periodsErr" type="warning" density="compact" class="mb-3" closable @click:close="periodsErr = ''">{{ periodsErr }}</v-alert>
    <v-alert v-if="err" type="error" density="compact" class="mb-3" closable @click:close="err = ''">{{ err }}</v-alert>
    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3 rounded" />
    <p v-if="periodLabel" class="text-caption text-medium-emphasis mb-2">{{ periodLabel }}</p>

    <!-- Summary tiles -->
    <v-row v-if="Object.keys(weekly).length" dense class="mb-2">
      <v-col v-for="t in summaryTiles" :key="t.label" cols="6" sm="3">
        <v-card flat class="sco-summary-tile" rounded="lg">
          <div class="sco-summary-tile__label">{{ t.label }}</div>
          <div class="sco-summary-tile__value">{{ t.display }}</div>
        </v-card>
      </v-col>
    </v-row>

    <!-- Stacked area chart -->
    <v-card v-if="dates.length" variant="outlined" class="sco-dash-card mb-4" rounded="lg">
      <div class="sco-dash-card__header">
        <span class="sco-dash-card__title">Динамика объёмов по дням</span>
        <div class="d-flex ga-1 flex-wrap">
          <v-chip
            v-for="def in METRIC_DEFS"
            :key="def.key"
            :variant="selectedKeys.includes(def.key) ? 'flat' : 'outlined'"
            :color="selectedKeys.includes(def.key) ? 'primary' : undefined"
            size="x-small"
            @click="toggleMetric(def.key)"
          >
            {{ def.label }}
          </v-chip>
        </div>
      </div>
      <apexchart type="area" height="300" :options="areaOptions" :series="areaSeries" />
    </v-card>

    <v-alert v-else-if="!loading" type="info" variant="tonal" density="compact">
      Нет дневных данных за период.
    </v-alert>

    <!-- Detail table -->
    <v-card v-if="tableRows.length" variant="outlined" class="sco-dash-card" rounded="lg">
      <div class="sco-dash-card__header">
        <span class="sco-dash-card__title">Сводка за период</span>
      </div>
      <v-table density="compact" class="sco-tabular-table">
        <thead>
          <tr>
            <th>Показатель</th>
            <th class="text-right">Значение</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in tableRows" :key="row.key">
            <td>{{ row.key }}</td>
            <td class="text-right font-weight-medium">{{ row.display }}</td>
          </tr>
        </tbody>
      </v-table>
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import ScoPeriodGranularityToggle from "@/components/sco/ScoPeriodGranularityToggle.vue";
import { scoGetQuantity } from "@/api/sco";
import { useScoWeekPeriods } from "@/composables/useScoWeekPeriods";
import { getSlmsChartTheme } from "@/utils/slmsChartTheme";

const METRIC_DEFS = [
  { key: "Входной поток (всего)", label: "Входной поток", on: true },
  { key: "Цифровые сервисы (всего)", label: "Цифр. сервисы", on: true },
  { key: "Роботы", label: "Роботы", on: true },
  { key: "Чат-боты", label: "Чат-боты", on: true },
  { key: "АС ОЗ", label: "АС ОЗ", on: false },
  { key: "не АС ОЗ", label: "не АС ОЗ", on: false },
  { key: "Самостоятельность", label: "Самост-ть", on: false },
] as const;

const { periodsLoading, periodItems, periodId, periodsErr, includePeriodsWithoutData, loadPeriods } =
  useScoWeekPeriods();

const loading = ref(false);
const err = ref("");
const daily = ref<Record<string, unknown>[]>([]);
const weekly = ref<Record<string, number>>({});
const periodLabel = ref("");
const selectedKeys = ref<string[]>(METRIC_DEFS.filter((d) => d.on).map((d) => d.key));

function toggleMetric(key: string) {
  const idx = selectedKeys.value.indexOf(key);
  if (idx >= 0) selectedKeys.value.splice(idx, 1);
  else selectedKeys.value.push(key);
}

const dates = computed(() => daily.value.map((d) => String(d.date ?? "")));

// Summary tiles
const summaryTiles = computed(() => {
  const w = weekly.value;
  const get = (k: string) => {
    const v = w[k];
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  };
  const flow = get("Входной поток (всего)");
  const digital = get("Цифровые сервисы (всего)");
  const robots = get("Роботы");
  const chatbots = get("Чат-боты");
  return [
    { label: "Входной поток", display: flow != null ? String(Math.round(flow)) : "—" },
    { label: "Цифр. сервисы", display: digital != null ? String(Math.round(digital)) : "—" },
    { label: "Роботы", display: robots != null ? String(Math.round(robots)) : "—" },
    { label: "Чат-боты", display: chatbots != null ? String(Math.round(chatbots)) : "—" },
  ];
});

// Area chart
const PALETTE = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#be185d"];

const areaSeries = computed(() => {
  const defs = METRIC_DEFS.filter((d) => selectedKeys.value.includes(d.key));
  return defs.map((def) => ({
    name: def.label,
    data: daily.value.map((row) => {
      const v = row[def.key];
      const n = typeof v === "number" ? v : parseFloat(String(v ?? ""));
      return Number.isFinite(n) ? n : 0;
    }),
  }));
});

const areaOptions = computed(() => {
  const t = getSlmsChartTheme();
  const nSeries = areaSeries.value.length;
  const colors = Array.from({ length: nSeries }, (_, i) => PALETTE[i % PALETTE.length]);
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily, zoom: { enabled: false }, stacked: false },
    stroke: { curve: "smooth" as const, width: 2 },
    fill: { type: "gradient", gradient: { opacityFrom: 0.25, opacityTo: 0.02 } },
    dataLabels: { enabled: false },
    legend: { position: "top" as const, horizontalAlign: "left" as const, fontSize: "11px" },
    xaxis: {
      categories: dates.value,
      labels: { rotate: dates.value.length > 10 ? -45 : 0, rotateAlways: dates.value.length > 10, style: { fontSize: "9px" } },
    },
    yaxis: { title: { text: "Обращений" }, labels: { style: { fontSize: "10px" } } },
    colors,
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    tooltip: { theme: "light" },
  };
});

// Table
const tableRows = computed(() => {
  const w = weekly.value;
  return Object.keys(w)
    .sort((a, b) => a.localeCompare(b, "ru"))
    .map((key) => {
      const val = w[key];
      const num = typeof val === "number" ? val : parseFloat(String(val));
      const isPct = key.startsWith("Процент");
      const display =
        Number.isFinite(num) && isPct
          ? `${(Math.round(num * 1000) / 10).toFixed(1)}%`
          : Number.isFinite(num)
            ? String(Math.round(num * 10) / 10)
            : "—";
      return { key, display };
    });
});

async function fetchQuantity() {
  err.value = "";
  loading.value = true;
  try {
    const p = periodId.value || undefined;
    const data = await scoGetQuantity(p ?? null);
    daily.value = (data.daily as Record<string, unknown>[]) ?? [];
    weekly.value = (data.weekly as Record<string, number>) ?? {};
    const pl = data.period_label ?? data.period;
    periodLabel.value = pl ? String(pl) : "";
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
    daily.value = [];
    weekly.value = {};
  } finally {
    loading.value = false;
  }
}

watch(periodId, () => void fetchQuantity());

onMounted(async () => {
  document.title = "СЦО — объёмы — SmartLMS";
  await loadPeriods();
  await fetchQuantity();
});
</script>

<style scoped>
.sco-summary-tile {
  padding: 10px 12px;
  border: 1px solid #e5e7eb;
}
.sco-summary-tile__label {
  font-size: 11px;
  font-weight: 500;
  color: #6b7280;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
.sco-summary-tile__value {
  font-size: 20px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  font-family: var(--slms-font-display);
  color: #1e40af;
}
.sco-tabular-table {
  font-variant-numeric: tabular-nums;
}
.sco-tabular-table td:last-child {
  font-family: var(--slms-font-display);
}
</style>
