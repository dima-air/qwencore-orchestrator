<template>
  <div>
    <!-- Toolbar -->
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
        @click="loadAll"
      >
        Обновить
      </SlmsBtn>
    </div>

    <v-alert v-if="periodsErr" type="warning" density="compact" class="mb-3" closable @click:close="periodsErr = ''">{{ periodsErr }}</v-alert>
    <v-alert v-if="err" type="error" density="compact" class="mb-3" closable @click:close="err = ''">{{ err }}</v-alert>
    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3 rounded" />

    <p v-if="overview?.period" class="text-caption text-medium-emphasis mb-2">{{ overview.period }}</p>

    <!-- KPI tiles -->
    <v-row dense class="mb-1">
      <v-col v-for="t in kpiTiles" :key="t.key" cols="6" sm="3" md="3" lg="3">
        <v-card flat class="sco-kpi-tile" :class="t.colorClass" rounded="lg">
          <div class="sco-kpi-tile__label">{{ t.label }}</div>
          <div class="sco-kpi-tile__value">{{ t.display }}</div>
          <v-icon v-if="t.icon" class="sco-kpi-tile__icon" :icon="t.icon" size="18" />
        </v-card>
      </v-col>
    </v-row>

    <v-alert
      v-if="!loading && !err && !overview?.period"
      type="info"
      variant="tonal"
      density="compact"
      class="mb-4"
    >
      Нет данных за выбранный период. Запустите синхронизацию или импортируйте Excel.
    </v-alert>

    <!-- Charts 2×2 grid -->
    <v-row dense class="mb-1">
      <!-- Top-left: Input flow trend -->
      <v-col cols="12" md="6">
        <v-card variant="outlined" class="sco-dash-card" rounded="lg">
          <div class="sco-dash-card__header">
            <span class="sco-dash-card__title">Входной поток (тренд)</span>
          </div>
          <apexchart
            v-if="flowTrendCategories.length"
            type="bar"
            height="240"
            :options="flowTrendOptions"
            :series="flowTrendSeries"
          />
          <div v-else class="sco-dash-card__empty">Нет данных</div>
        </v-card>
      </v-col>

      <!-- Top-right: Automation donut -->
      <v-col cols="12" md="6">
        <v-card variant="outlined" class="sco-dash-card" rounded="lg">
          <div class="sco-dash-card__header">
            <span class="sco-dash-card__title">Структура входного потока</span>
          </div>
          <div v-if="donutValues.some(v => v > 0)" class="d-flex align-center justify-center pa-2">
            <apexchart type="donut" width="260" :options="donutOptions" :series="donutValues" />
            <div class="sco-donut-legend ml-4">
              <div v-for="(item, i) in donutLegend" :key="i" class="sco-donut-legend__row">
                <span class="sco-donut-legend__dot" :style="{ background: item.color }" />
                <span class="text-body-2">{{ item.label }}</span>
                <span class="text-body-2 font-weight-bold ml-auto pl-3">{{ item.display }}</span>
              </div>
            </div>
          </div>
          <div v-else class="sco-dash-card__empty">Нет данных</div>
        </v-card>
      </v-col>
    </v-row>

    <v-row dense class="mb-1">
      <!-- Bottom-left: Quality by work groups -->
      <v-col cols="12" md="6">
        <v-card variant="outlined" class="sco-dash-card" rounded="lg">
          <div class="sco-dash-card__header">
            <span class="sco-dash-card__title">Качество и своевременность по РГ</span>
          </div>
          <apexchart
            v-if="qualityCategories.length"
            type="bar"
            :height="Math.max(200, qualityCategories.length * 40 + 40)"
            :options="qualityBarOptions"
            :series="qualityBarSeries"
          />
          <div v-else class="sco-dash-card__empty">Нет данных качества</div>
        </v-card>
      </v-col>

      <!-- Bottom-right: Selectable trend -->
      <v-col cols="12" md="6">
        <v-card variant="outlined" class="sco-dash-card" rounded="lg">
          <div class="sco-dash-card__header">
            <span class="sco-dash-card__title">Тренд показателя</span>
            <v-select
              v-model="trendMetric"
              class="flex-grow-0"
              :items="trendMetricItems"
              item-title="title"
              item-value="value"
              density="compact"
              hide-details
              variant="underlined"
              style="max-width: 220px"
            />
          </div>
          <ScoTrendChart
            :period="periodId"
            :metric="trendMetric"
            :weeks="12"
            :title="trendChartTitle"
          />
        </v-card>
      </v-col>
    </v-row>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import ScoPeriodGranularityToggle from "@/components/sco/ScoPeriodGranularityToggle.vue";
import ScoTrendChart from "@/components/sco/ScoTrendChart.vue";
import {
  scoGetOverview,
  scoGetQualityTyped,
  scoGetTrends,
  type ScoQualityGroup,
  type ScoTrendMetric,
  type ScoTrendPoint,
} from "@/api/sco";
import { useScoWeekPeriods } from "@/composables/useScoWeekPeriods";
import { scoTrendAxisLabel } from "@/utils/scoFormat";
import { getSlmsChartTheme } from "@/utils/slmsChartTheme";

type OverviewMetrics = Record<string, number | string | null | undefined>;

const { periodsLoading, periodItems, periodId, periodsErr, includePeriodsWithoutData, loadPeriods } =
  useScoWeekPeriods();
const loading = ref(false);
const err = ref("");

const overview = ref<{ metrics: OverviewMetrics; period: string | null } | null>(null);
const qualityGroups = ref<ScoQualityGroup[]>([]);
const flowTrendPoints = ref<ScoTrendPoint[]>([]);

// ---- KPI Tiles ----
type KpiTile = { key: string; label: string; display: string; icon: string; colorClass: string };

function num(key: string): number | null {
  const v = overview.value?.metrics?.[key];
  if (v == null) return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}

function fmtPct(v: number | null): string {
  if (v == null) return "—";
  return `${(Math.round(v * 10) / 10).toFixed(1)}%`;
}

const kpiTiles = computed<KpiTile[]>(() => {
  const flow = num("total_flow");
  const auto = num("automation_pct");
  const qual = num("quality_level_pct");
  const rt = num("avg_resolution_time_hours");
  const digital = num("digital_pct");
  const robots = num("robots_pct");
  const chatbots = num("chatbots_pct");
  const selfPct = num("self_pct");

  return [
    {
      key: "total_flow",
      label: "Входной поток",
      display: flow != null ? String(Math.round(flow)) : "—",
      icon: "mdi-arrow-right-bold",
      colorClass: "sco-kpi-tile--blue",
    },
    {
      key: "automation_pct",
      label: "Цифровизация",
      display: fmtPct(auto),
      icon: auto != null && auto >= 50 ? "mdi-trending-up" : "mdi-trending-down",
      colorClass: auto != null && auto >= 50 ? "sco-kpi-tile--green" : "sco-kpi-tile--amber",
    },
    {
      key: "quality_level_pct",
      label: "Качество (ср.)",
      display: fmtPct(qual),
      icon: qual != null && qual >= 90 ? "mdi-check-circle-outline" : "mdi-alert-circle-outline",
      colorClass: qual != null && qual >= 90 ? "sco-kpi-tile--green" : qual != null && qual >= 80 ? "sco-kpi-tile--amber" : "sco-kpi-tile--red",
    },
    {
      key: "avg_resolution_time_hours",
      label: "Ср. время решения",
      display: rt != null ? `${rt.toFixed(1)} ч` : "—",
      icon: "mdi-clock-outline",
      colorClass: rt != null && rt <= 24 ? "sco-kpi-tile--green" : "sco-kpi-tile--amber",
    },
    {
      key: "digital_pct",
      label: "Цифр. сервисы",
      display: fmtPct(digital),
      icon: "mdi-monitor-dashboard",
      colorClass: "sco-kpi-tile--blue",
    },
    {
      key: "robots_pct",
      label: "Роботы",
      display: fmtPct(robots),
      icon: "mdi-robot",
      colorClass: "sco-kpi-tile--teal",
    },
    {
      key: "chatbots_pct",
      label: "Чат-боты",
      display: fmtPct(chatbots),
      icon: "mdi-chat-processing-outline",
      colorClass: "sco-kpi-tile--teal",
    },
    {
      key: "self_pct",
      label: "Самостоятельность",
      display: fmtPct(selfPct),
      icon: "mdi-account-check-outline",
      colorClass: "sco-kpi-tile--blue",
    },
  ];
});

// ---- Flow trend (bar chart) ----
const flowTrendCategories = computed(() => flowTrendPoints.value.map((p) => scoTrendAxisLabel(p.label, p.start_date)));

const flowTrendOptions = computed(() => {
  const t = getSlmsChartTheme();
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily, zoom: { enabled: false } },
    plotOptions: { bar: { borderRadius: 3, columnWidth: "60%" } },
    dataLabels: { enabled: false },
    xaxis: {
      categories: flowTrendCategories.value,
      labels: { rotate: flowTrendCategories.value.length > 6 ? -45 : 0, rotateAlways: flowTrendCategories.value.length > 6, style: { fontSize: "10px" } },
    },
    yaxis: { title: { text: "Обращений" }, labels: { style: { fontSize: "10px" } } },
    colors: [t.primary],
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    tooltip: { theme: "light" },
  };
});

const flowTrendSeries = computed(() => [{
  name: "Входной поток",
  data: flowTrendPoints.value.map((p) => (p.value != null ? Math.round(p.value) : 0)),
}]);

// ---- Donut: Роботы, Чат-боты, Самостоятельность, Прочие (нецифровая) ----
const donutLabels = ["Роботы", "Чат-боты", "Самостоятельность", "Прочие"];

const donutValues = computed(() => {
  const m = overview.value?.metrics;
  if (!m) return [0, 0, 0, 0];
  const pct = (k: string) => {
    const v = m[k];
    if (v == null) return 0;
    const n = typeof v === "number" ? v : parseFloat(String(v));
    return Number.isFinite(n) ? n : 0;
  };
  const flow = pct("total_flow");
  if (flow <= 0) return [0, 0, 0, 0];
  const robotsAbs = (flow * pct("robots_pct")) / 100;
  const chatbotsAbs = (flow * pct("chatbots_pct")) / 100;
  const selfAbs = (flow * pct("self_pct")) / 100;
  const digitalAbs = robotsAbs + chatbotsAbs + selfAbs;
  const nonDigitalAbs = Math.max(0, flow - digitalAbs);
  return [robotsAbs, chatbotsAbs, selfAbs, nonDigitalAbs];
});

const donutColors = computed(() => {
  const t = getSlmsChartTheme();
  return [t.success, t.warning, "#7c3aed", t.primary];
});

const donutOptions = computed(() => {
  const flow = num("total_flow");
  return {
    chart: { type: "donut" as const },
    labels: donutLabels,
    colors: donutColors.value,
    legend: { show: false },
    dataLabels: {
      enabled: true,
      formatter: (_val: number, opts: { seriesIndex?: number }) => {
        const i = opts.seriesIndex ?? 0;
        const abs = donutValues.value[i] ?? 0;
        if (flow != null && flow > 0) return `${((abs / flow) * 100).toFixed(0)}%`;
        return "";
      },
    },
    plotOptions: { pie: { donut: { size: "60%", labels: { show: false } } } },
    tooltip: {
      y: {
        formatter: (val: number) => {
          const pctOfFlow = flow != null && flow > 0 ? (val / flow) * 100 : 0;
          return `${Math.round(val)} обр. (${pctOfFlow.toFixed(1)}% потока)`;
        },
      },
    },
    stroke: { width: 2 },
  };
});

const donutLegend = computed(() => {
  const flow = num("total_flow");
  return donutLabels.map((label, i) => {
    const abs = donutValues.value[i] ?? 0;
    const pctOfFlow = flow != null && flow > 0 ? (abs / flow) * 100 : 0;
    return {
      label,
      color: donutColors.value[i] ?? "#888",
      display: `${pctOfFlow.toFixed(1)}%`,
    };
  });
});

// ---- Quality by groups (horizontal grouped bar) ----
const qualityCategories = computed(() => qualityGroups.value.map((g) => g.group.length > 22 ? `${g.group.slice(0, 22)}…` : g.group));

function pct01(x: number | null | undefined): number {
  if (x == null || Number.isNaN(Number(x))) return 0;
  return Math.round(Number(x) * 1000) / 10;
}

const qualityBarOptions = computed(() => {
  const t = getSlmsChartTheme();
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily },
    plotOptions: { bar: { horizontal: true, borderRadius: 2, barHeight: "60%", dataLabels: { position: "top" as const } } },
    dataLabels: { enabled: true, formatter: (v: number) => `${v}%`, offsetX: 24, style: { fontSize: "10px", colors: ["#333"] } },
    xaxis: { categories: qualityCategories.value, max: 100, labels: { formatter: (v: string) => `${v}%` } },
    colors: [t.primary, t.secondary],
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    legend: { position: "top" as const, horizontalAlign: "left" as const },
    tooltip: { theme: "light", y: { formatter: (v: number) => `${v}%` } },
  };
});

const qualityBarSeries = computed(() => [
  { name: "Качество", data: qualityGroups.value.map((g) => pct01(g.quality_fact)) },
  { name: "Своевременность", data: qualityGroups.value.map((g) => pct01(g.timeliness_fact)) },
]);

// ---- Selectable trend ----
const trendMetricItems: { title: string; value: ScoTrendMetric }[] = [
  { title: "Цифровизация, %", value: "automation_pct" },
  { title: "Качество, %", value: "quality_level_pct" },
  { title: "Ср. время реш., ч", value: "avg_resolution_time_hours" },
  { title: "Своевременность, %", value: "timeliness_pct" },
  { title: "Оперативность, %", value: "operativity_pct" },
  { title: "Жалобы", value: "complaints" },
  { title: "Возвраты", value: "returns" },
];

const trendMetric = ref<ScoTrendMetric>("automation_pct");
const trendChartTitle = computed(() => trendMetricItems.find((i) => i.value === trendMetric.value)?.title ?? "Тренд");

// ---- Data loading ----
async function loadAll() {
  err.value = "";
  loading.value = true;
  const p = periodId.value || undefined;
  try {
    const [ov, qual, flowT] = await Promise.all([
      scoGetOverview(p ?? null),
      scoGetQualityTyped(p ?? null),
      scoGetTrends({ metric: "total_flow", weeks: 12, period: p ?? null }),
    ]);
    overview.value = { metrics: (ov.metrics as OverviewMetrics) || {}, period: (ov.period as string) || null };
    qualityGroups.value = qual.groups ?? [];
    flowTrendPoints.value = flowT.data ?? [];
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки";
    overview.value = null;
    qualityGroups.value = [];
    flowTrendPoints.value = [];
  } finally {
    loading.value = false;
  }
}

watch(periodId, () => void loadAll());

onMounted(async () => {
  document.title = "СЦО — обзор — SmartLMS";
  await loadPeriods();
  await loadAll();
});
</script>

<style scoped>
.sco-kpi-tile {
  padding: 12px 14px;
  position: relative;
  overflow: hidden;
  border: 1px solid #e5e7eb;
}
.sco-kpi-tile__label {
  font-size: 11px;
  font-weight: 500;
  color: #6b7280;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.sco-kpi-tile__value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  font-family: var(--slms-font-display);
  margin-top: 2px;
}
.sco-kpi-tile__icon {
  position: absolute;
  top: 10px;
  right: 10px;
  opacity: 0.5;
}
.sco-kpi-tile--blue { border-left: 4px solid #2563eb; }
.sco-kpi-tile--blue .sco-kpi-tile__value { color: #1e40af; }
.sco-kpi-tile--green { border-left: 4px solid #16a34a; }
.sco-kpi-tile--green .sco-kpi-tile__value { color: #15803d; }
.sco-kpi-tile--amber { border-left: 4px solid #d97706; }
.sco-kpi-tile--amber .sco-kpi-tile__value { color: #b45309; }
.sco-kpi-tile--red { border-left: 4px solid #dc2626; }
.sco-kpi-tile--red .sco-kpi-tile__value { color: #b91c1c; }
.sco-kpi-tile--teal { border-left: 4px solid #0d9488; }
.sco-kpi-tile--teal .sco-kpi-tile__value { color: #0f766e; }

.sco-dash-card {
  padding: 10px 12px;
  min-height: 280px;
}
.sco-dash-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
  gap: 8px;
}
.sco-dash-card__title {
  font-size: 13px;
  font-weight: 600;
  color: #374151;
}
.sco-dash-card__empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 200px;
  color: #9ca3af;
  font-size: 13px;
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
