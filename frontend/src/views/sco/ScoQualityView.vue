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
        @click="fetchAll"
      >
        Обновить
      </SlmsBtn>
    </div>

    <v-alert v-if="periodsErr" type="warning" density="compact" class="mb-3 rounded" closable @click:close="periodsErr = ''">{{ periodsErr }}</v-alert>
    <v-alert v-if="err" type="error" density="compact" class="mb-3 rounded" closable @click:close="err = ''">{{ err }}</v-alert>
    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3 rounded" />

    <!-- Summary KPIs -->
    <v-row v-if="hasData" dense class="mb-2">
      <v-col v-for="t in summaryTiles" :key="t.label" cols="6" sm="3">
        <v-card flat class="sco-summary-tile" rounded="lg">
          <div class="sco-summary-tile__label">{{ t.label }}</div>
          <div class="sco-summary-tile__value" :class="t.cls">{{ t.display }}</div>
        </v-card>
      </v-col>
    </v-row>

    <!-- Plan vs fact (как в старом SCO) -->
    <v-card v-if="hasPlanFact" variant="outlined" class="sco-dash-card mb-4" rounded="lg">
      <div class="sco-dash-card__header">
        <span class="sco-dash-card__title">План и факт по группам</span>
      </div>
      <apexchart type="bar" :height="planFactHeight" :options="planFactOptions" :series="planFactSeries" />
    </v-card>

    <!-- Main: Grouped bar — quality + timeliness + operativity -->
    <v-card v-if="hasData" variant="outlined" class="sco-dash-card mb-4" rounded="lg">
      <div class="sco-dash-card__header">
        <span class="sco-dash-card__title">Качество · Своевременность · Оперативность по рабочим группам</span>
      </div>
      <apexchart
        type="bar"
        :height="Math.max(260, categories.length * 44 + 50)"
        :options="mainBarOptions"
        :series="mainBarSeries"
      />
    </v-card>

    <v-alert v-else-if="!loading" type="info" variant="tonal" density="compact" class="rounded mb-4">
      Нет данных качества за период.
    </v-alert>

    <!-- Extended: Ratings + Complaints -->
    <template v-if="hasExt">
      <v-row dense>
        <v-col cols="12" md="6">
          <v-card variant="outlined" class="sco-dash-card" rounded="lg">
            <div class="sco-dash-card__header">
              <span class="sco-dash-card__title">Оценки клиентов</span>
            </div>
            <apexchart
              type="bar"
              :height="Math.max(220, extCategories.length * 36 + 40)"
              :options="ratingsOptions"
              :series="ratingsSeries"
            />
          </v-card>
        </v-col>
        <v-col cols="12" md="6">
          <v-card variant="outlined" class="sco-dash-card" rounded="lg">
            <div class="sco-dash-card__header">
              <span class="sco-dash-card__title">Жалобы и возвраты</span>
            </div>
            <apexchart
              type="bar"
              :height="Math.max(220, extCategories.length * 36 + 40)"
              :options="complaintsOptions"
              :series="complaintsSeries"
            />
          </v-card>
        </v-col>
      </v-row>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import ScoPeriodGranularityToggle from "@/components/sco/ScoPeriodGranularityToggle.vue";
import {
  scoGetQualityExtended,
  scoGetQualityTyped,
  type ScoQualityExtendedGroup,
  type ScoQualityGroup,
} from "@/api/sco";
import { useScoWeekPeriods } from "@/composables/useScoWeekPeriods";
import { getSlmsChartTheme } from "@/utils/slmsChartTheme";

const { periodsLoading, periodItems, periodId, periodsErr, includePeriodsWithoutData, loadPeriods } =
  useScoWeekPeriods();

const loading = ref(false);
const err = ref("");
const groups = ref<ScoQualityGroup[]>([]);
const extGroups = ref<ScoQualityExtendedGroup[]>([]);

const hasData = computed(() => groups.value.length > 0);
const hasExt = computed(() => extGroups.value.length > 0);

function pct01(x: number | null | undefined): number {
  if (x == null || Number.isNaN(Number(x))) return 0;
  return Math.round(Number(x) * 1000) / 10;
}

function n(v: number | null | undefined): number {
  return v != null && Number.isFinite(Number(v)) ? Number(v) : 0;
}

function cat(name: string): string {
  return name.length > 22 ? `${name.slice(0, 22)}…` : name;
}

function numMetric(v: number | null | undefined): number {
  if (v == null || Number.isNaN(Number(v))) return 0;
  return Number(v);
}

const hasPlanFact = computed(() =>
  groups.value.some((g) => numMetric(g.total_plan) > 0 || numMetric(g.total_fact) > 0),
);

const planFactHeight = computed(() => Math.max(260, groups.value.length * 40 + 56));

const planFactCategories = computed(() => groups.value.map((g) => cat(g.group)));

const planFactOptions = computed(() => {
  const t = getSlmsChartTheme();
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily },
    plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: "70%", dataLabels: { position: "top" as const } } },
    dataLabels: {
      enabled: true,
      formatter: (v: number) => (v ? String(Math.round(v)) : ""),
      style: { fontSize: "10px", colors: ["#333"] },
      offsetX: 8,
    },
    xaxis: { categories: planFactCategories.value },
    colors: [t.secondary, t.primary],
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    legend: { position: "top" as const, horizontalAlign: "left" as const },
    tooltip: { theme: "light" },
  };
});

const planFactSeries = computed(() => [
  { name: "План", data: groups.value.map((g) => numMetric(g.total_plan)) },
  { name: "Факт", data: groups.value.map((g) => numMetric(g.total_fact)) },
]);

// Summary tiles
const summaryTiles = computed(() => {
  const gs = groups.value;
  if (!gs.length) return [];
  const avgQ = gs.reduce((s, g) => s + pct01(g.quality_fact), 0) / gs.length;
  const avgT = gs.reduce((s, g) => s + pct01(g.timeliness_fact), 0) / gs.length;
  const avgO = gs.reduce((s, g) => s + pct01(g.operativity_fact), 0) / gs.length;
  const totalComplaints = extGroups.value.reduce((s, g) => s + n(g.complaint), 0);
  return [
    { label: "Качество (среднее)", display: `${avgQ.toFixed(1)}%`, cls: avgQ >= 90 ? "text-success" : avgQ >= 80 ? "text-warning" : "text-error" },
    { label: "Своевременность (ср.)", display: `${avgT.toFixed(1)}%`, cls: avgT >= 90 ? "text-success" : "text-warning" },
    { label: "Оперативность (ср.)", display: `${avgO.toFixed(1)}%`, cls: avgO >= 90 ? "text-success" : "text-warning" },
    { label: "Жалобы (всего)", display: String(totalComplaints), cls: totalComplaints === 0 ? "text-success" : "text-error" },
  ];
});

// Main bar
const categories = computed(() => groups.value.map((g) => cat(g.group)));

const mainBarOptions = computed(() => {
  const t = getSlmsChartTheme();
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily },
    plotOptions: { bar: { horizontal: true, borderRadius: 2, barHeight: "65%", dataLabels: { position: "top" as const } } },
    dataLabels: { enabled: true, formatter: (v: number) => `${v}%`, offsetX: 22, style: { fontSize: "10px", colors: ["#333"] } },
    xaxis: { categories: categories.value, max: 100, labels: { formatter: (v: string) => `${v}%` } },
    colors: [t.primary, t.secondary, t.success],
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    legend: { position: "top" as const, horizontalAlign: "left" as const },
    tooltip: { theme: "light", y: { formatter: (v: number) => `${v}%` } },
  };
});

const mainBarSeries = computed(() => [
  { name: "Качество", data: groups.value.map((g) => pct01(g.quality_fact)) },
  { name: "Своевременность", data: groups.value.map((g) => pct01(g.timeliness_fact)) },
  { name: "Оперативность", data: groups.value.map((g) => pct01(g.operativity_fact)) },
]);

// Extended
const extCategories = computed(() => extGroups.value.map((g) => cat(g.group)));

const baseExt = (t: ReturnType<typeof getSlmsChartTheme>) => ({
  theme: { mode: "light" as const },
  chart: { toolbar: { show: false }, fontFamily: t.fontFamily },
  plotOptions: { bar: { horizontal: true, borderRadius: 2, barHeight: "55%" } },
  grid: { borderColor: "#eee", strokeDashArray: 0 },
  xaxis: { categories: extCategories.value },
  legend: { position: "top" as const, horizontalAlign: "left" as const },
  tooltip: { theme: "light" },
});

const ratingsOptions = computed(() => {
  const t = getSlmsChartTheme();
  return {
    ...baseExt(t),
    chart: { type: "bar" as const, stacked: true, toolbar: { show: false }, fontFamily: t.fontFamily },
    dataLabels: { enabled: false },
    colors: [t.success, t.primary, t.error],
  };
});
const ratingsSeries = computed(() => [
  { name: "Отлично", data: extGroups.value.map((g) => n(g.excellent)) },
  { name: "Хорошо", data: extGroups.value.map((g) => n(g.good)) },
  { name: "Плохо", data: extGroups.value.map((g) => n(g.bad)) },
]);

const complaintsOptions = computed(() => {
  const t = getSlmsChartTheme();
  return {
    ...baseExt(t),
    dataLabels: { enabled: true, formatter: (v: number) => (v ? String(v) : ""), style: { fontSize: "10px" } },
    colors: [t.warning, t.error],
  };
});
const complaintsSeries = computed(() => [
  { name: "Жалобы", data: extGroups.value.map((g) => n(g.complaint)) },
  { name: "Возвраты", data: extGroups.value.map((g) => n(g.returned)) },
]);

async function fetchAll() {
  err.value = "";
  loading.value = true;
  const p = periodId.value || undefined;
  try {
    const [q, ext] = await Promise.all([
      scoGetQualityTyped(p ?? null),
      scoGetQualityExtended(p ?? null),
    ]);
    groups.value = q.groups ?? [];
    extGroups.value = ext.groups ?? [];
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
    groups.value = [];
    extGroups.value = [];
  } finally {
    loading.value = false;
  }
}

watch(periodId, () => void fetchAll());

onMounted(async () => {
  document.title = "СЦО — качество — SmartLMS";
  await loadPeriods();
  await fetchAll();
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
}
</style>
