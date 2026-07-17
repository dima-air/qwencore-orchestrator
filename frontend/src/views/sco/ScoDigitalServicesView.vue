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
        @click="fetchDigital"
      >
        Обновить
      </SlmsBtn>
    </div>
    <v-alert v-if="periodsErr" type="warning" density="compact" class="mb-3" closable @click:close="periodsErr = ''">{{ periodsErr }}</v-alert>
    <v-alert v-if="err" type="error" density="compact" class="mb-3" closable @click:close="err = ''">{{ err }}</v-alert>
    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3 rounded" />

    <!-- KPI tiles + Donut -->
    <v-row v-if="hasData" dense class="mb-2">
      <!-- Donut -->
      <v-col cols="12" md="5">
        <v-card variant="outlined" class="sco-dash-card" rounded="lg">
          <div class="sco-dash-card__header">
            <span class="sco-dash-card__title">Структура цифровых сервисов</span>
          </div>
          <div class="d-flex align-center justify-center pa-2 flex-wrap">
            <apexchart type="donut" width="220" :options="donutOptions" :series="donutValues" />
            <div class="sco-donut-legend ml-3">
              <div v-for="(item, i) in donutLegend" :key="i" class="sco-donut-legend__row">
                <span class="sco-donut-legend__dot" :style="{ background: item.color }" />
                <span class="text-body-2">{{ item.label }}</span>
                <span class="text-body-2 font-weight-bold ml-auto pl-4">{{ item.display }}</span>
              </div>
            </div>
          </div>
        </v-card>
      </v-col>

      <!-- KPI cards -->
      <v-col cols="12" md="7">
        <v-row dense>
          <v-col v-for="t in kpiCards" :key="t.label" cols="6" sm="4">
            <v-card flat class="sco-summary-tile h-100" rounded="lg">
              <div class="sco-summary-tile__label">{{ t.label }}</div>
              <div class="sco-summary-tile__value">{{ t.display }}</div>
            </v-card>
          </v-col>
        </v-row>
      </v-col>
    </v-row>

    <v-alert v-else-if="!hasDailyLine && !loading" type="info" variant="tonal" density="compact" class="mb-4">
      Нет данных по цифровым сервисам за период.
    </v-alert>

    <!-- Daily dynamics line chart -->
    <v-card v-if="hasDailyLine" variant="outlined" class="sco-dash-card" rounded="lg">
      <div class="sco-dash-card__header">
        <span class="sco-dash-card__title">Динамика долей по дням, %</span>
      </div>
      <apexchart type="line" height="280" :options="dailyLineOptions" :series="dailyLineSeries" />
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import ScoPeriodGranularityToggle from "@/components/sco/ScoPeriodGranularityToggle.vue";
import { scoGetDigitalServicesTyped } from "@/api/sco";
import { useScoWeekPeriods } from "@/composables/useScoWeekPeriods";
import { getSlmsChartTheme } from "@/utils/slmsChartTheme";

const { periodsLoading, periodItems, periodId, periodsErr, includePeriodsWithoutData, loadPeriods } =
  useScoWeekPeriods();
const loading = ref(false);
const err = ref("");
/** Снимок периода: доли 0–1 (как в weekly summary). */
const snap = ref<{
  digital_pct?: number | null;
  robots_pct?: number | null;
  chatbots_pct?: number | null;
  independence_pct?: number | null;
  asoz_pct?: number | null;
  not_asoz_pct?: number | null;
}>({});
const dailyRows = ref<Record<string, unknown>[]>([]);

const hasData = computed(() => {
  const s = snap.value;
  return [s.digital_pct, s.robots_pct, s.chatbots_pct].some((v) => v != null && Number(v) > 0);
});

/** Доли из API снимка периода (0–1) → проценты 0–100. */
function snapFractionToPercent(x: number | null | undefined): number {
  if (x == null || Number.isNaN(Number(x))) return 0;
  return Number(x) * 100;
}

/** Дневные поля уже в процентах 0–100 (см. get_digital_services_data). */
function dailyPctToPercent(x: number | null | undefined): number {
  if (x == null || Number.isNaN(Number(x))) return 0;
  return Number(x);
}

function fmtPct(x: number | null | undefined): string {
  const p = snapFractionToPercent(x);
  return `${(Math.round(p * 10) / 10).toFixed(1)}%`;
}

function numOrNull(v: unknown): number | null {
  if (v == null) return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}

// KPI cards
const kpiCards = computed(() => {
  const s = snap.value;
  return [
    { label: "Цифровые сервисы", display: fmtPct(s.digital_pct) },
    { label: "Роботы", display: fmtPct(s.robots_pct) },
    { label: "Чат-боты", display: fmtPct(s.chatbots_pct) },
    { label: "Самостоятельность", display: fmtPct(s.independence_pct) },
    { label: "АС ОЗ", display: fmtPct(s.asoz_pct) },
    { label: "не АС ОЗ", display: fmtPct(s.not_asoz_pct) },
  ];
});

// Donut (доли канала цифровых сервисов: как legacy DigitalServices — Роботы, Чат-боты, Сотрудники)
const DONUT_LABELS = ["Роботы", "Чат-боты", "Сотрудники"];
const DONUT_COLORS = ["#059669", "#d97706", "#7c3aed"];

const donutValues = computed(() => {
  const s = snap.value;
  const digital = snapFractionToPercent(s.digital_pct);
  const robots = snapFractionToPercent(s.robots_pct);
  const chatbots = snapFractionToPercent(s.chatbots_pct);
  const self = snapFractionToPercent(s.independence_pct);
  if (digital <= 0) return [0, 0, 0];
  return [
    (robots / digital) * 100,
    (chatbots / digital) * 100,
    (self / digital) * 100,
  ];
});

const donutOptions = computed(() => ({
  chart: { type: "donut" as const },
  labels: DONUT_LABELS,
  colors: DONUT_COLORS,
  legend: { show: false },
  dataLabels: { enabled: true, formatter: (val: number) => `${val.toFixed(0)}%` },
  plotOptions: { pie: { donut: { size: "58%", labels: { show: false } } } },
  stroke: { width: 2 },
  tooltip: { y: { formatter: (val: number) => `${val.toFixed(1)}%` } },
}));

const donutLegend = computed(() =>
  DONUT_LABELS.map((label, i) => ({
    label,
    color: DONUT_COLORS[i],
    display: `${donutValues.value[i]?.toFixed(1) ?? "0.0"}%`,
  })),
);

// Daily line
const dailyCategories = computed(() => dailyRows.value.map((d) => String(d.date ?? "")));

const hasDailyLine = computed(() =>
  dailyRows.value.some((d) =>
    (["digital_pct", "robots_pct", "chatbots_pct", "independence_pct"] as const).some((k) => numOrNull(d[k]) != null),
  ),
);

function dailyPctCell(v: unknown): number | null {
  const n = numOrNull(v);
  return n != null ? dailyPctToPercent(n) : null;
}

const dailyLineSeries = computed(() => [
  { name: "Цифровые сервисы", data: dailyRows.value.map((d) => dailyPctCell(d.digital_pct)) },
  { name: "Роботы", data: dailyRows.value.map((d) => dailyPctCell(d.robots_pct)) },
  { name: "Чат-боты", data: dailyRows.value.map((d) => dailyPctCell(d.chatbots_pct)) },
  { name: "Самостоятельность", data: dailyRows.value.map((d) => dailyPctCell(d.independence_pct)) },
]);

const dailyLineOptions = computed(() => {
  const t = getSlmsChartTheme();
  const nc = dailyCategories.value.length;
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily, zoom: { enabled: false } },
    stroke: { curve: "smooth" as const, width: 2 },
    markers: { size: 2, strokeWidth: 0 },
    dataLabels: { enabled: false },
    legend: { position: "top" as const, horizontalAlign: "left" as const, fontSize: "11px" },
    xaxis: {
      categories: dailyCategories.value,
      labels: { rotate: nc > 10 ? -45 : 0, rotateAlways: nc > 10, style: { fontSize: "9px" } },
    },
    yaxis: {
      min: 0,
      max: 100,
      tickAmount: 5,
      decimalsInFloat: 0,
      title: { text: "%" },
      labels: {
        formatter(val: number) {
          return `${Math.round(val)}%`;
        },
        style: { fontSize: "10px" },
      },
    },
    colors: [t.primary, "#059669", "#d97706", "#7c3aed"],
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    tooltip: {
      theme: "light",
      y: { formatter: (val: number | undefined) => (val != null && Number.isFinite(val) ? `${val.toFixed(1)}%` : "—") },
    },
  };
});

async function fetchDigital() {
  err.value = "";
  loading.value = true;
  try {
    const p = periodId.value || undefined;
    const r = await scoGetDigitalServicesTyped(p ?? null);
    snap.value = r;
    dailyRows.value = (r.daily as Record<string, unknown>[]) ?? [];
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
    snap.value = {};
    dailyRows.value = [];
  } finally {
    loading.value = false;
  }
}

watch(periodId, () => void fetchDigital());

onMounted(async () => {
  document.title = "СЦО — цифровые сервисы — SmartLMS";
  await loadPeriods();
  await fetchDigital();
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
.sco-donut-legend {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.sco-donut-legend__row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.sco-donut-legend__dot {
  width: 10px;
  height: 10px;
  border-radius: 2px;
  flex-shrink: 0;
}
</style>
