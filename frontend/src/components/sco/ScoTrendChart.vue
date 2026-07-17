<template>
  <div>
    <v-progress-linear v-if="loading" indeterminate color="primary" class="mx-2 mb-2 rounded" />
    <v-alert v-else-if="err" type="error" density="compact" class="ma-2" closable @click:close="err = ''">{{ err }}</v-alert>
    <apexchart
      v-else-if="hasPlottablePoints"
      type="line"
      height="240"
      :options="chartOptions"
      :series="chartSeries"
    />
    <div v-else class="sco-dash-card__empty">Нет данных для графика</div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { scoGetTrends, type ScoTrendMetric, type ScoTrendPoint } from "@/api/sco";
import { scoTrendAxisLabel } from "@/utils/scoFormat";
import { getSlmsChartTheme } from "@/utils/slmsChartTheme";

const props = withDefaults(
  defineProps<{
    period?: string | null;
    metric: ScoTrendMetric;
    weeks?: number;
    title: string;
  }>(),
  { period: null, weeks: 12 },
);

const loading = ref(false);
const err = ref("");
const points = ref<ScoTrendPoint[]>([]);

const hasPlottablePoints = computed(() =>
  points.value.some((p) => p.value != null && Number.isFinite(Number(p.value))),
);

const categories = computed(() => points.value.map((p) => scoTrendAxisLabel(p.label, p.start_date)));

function formatYValue(val: number): string {
  const m = props.metric;
  if (m.endsWith("_pct")) return `${val.toFixed(1)}%`;
  if (m === "avg_resolution_time_hours") return `${val.toFixed(2)} ч`;
  if (Number.isInteger(val)) return String(val);
  return val.toFixed(1);
}

const chartOptions = computed(() => {
  const t = getSlmsChartTheme();
  const n = categories.value.length;
  return {
    theme: { mode: "light" as const },
    chart: { toolbar: { show: false }, fontFamily: t.fontFamily, zoom: { enabled: false } },
    stroke: { curve: "smooth" as const, width: 2 },
    markers: { size: 3, strokeWidth: 0, hover: { size: 5 } },
    dataLabels: {
      enabled: true,
      formatter: (val: number | string) => {
        const v = typeof val === "number" ? val : parseFloat(String(val));
        if (!Number.isFinite(v)) return "";
        return formatYValue(v);
      },
      style: { fontSize: "9px", fontWeight: 500 },
      offsetY: -6,
    },
    xaxis: {
      categories: categories.value,
      labels: { rotate: n > 6 ? -45 : 0, rotateAlways: n > 6, style: { fontSize: "9px" } },
    },
    yaxis: {
      title: {
        text: props.metric.endsWith("_pct") ? "%" : props.metric === "avg_resolution_time_hours" ? "часы" : "",
      },
      labels: {
        formatter: (val: number) => formatYValue(val),
        style: { fontSize: "10px" },
      },
    },
    colors: [t.primary],
    grid: { borderColor: "#eee", strokeDashArray: 0 },
    tooltip: {
      theme: "light",
      y: { formatter: (val: number | undefined) => (val != null && Number.isFinite(val) ? formatYValue(val) : "—") },
    },
  };
});

const chartSeries = computed(() => [
  {
    name: props.title,
    data: points.value.map((p) => {
      if (p.value == null || !Number.isFinite(Number(p.value))) return null;
      return Number(p.value);
    }),
  },
]);

async function loadTrends() {
  err.value = "";
  loading.value = true;
  try {
    const r = await scoGetTrends({
      metric: props.metric,
      weeks: props.weeks,
      period: props.period ?? null,
    });
    points.value = r.data ?? [];
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки тренда";
    points.value = [];
  } finally {
    loading.value = false;
  }
}

watch(
  () => [props.period, props.metric, props.weeks] as const,
  () => void loadTrends(),
  { immediate: true },
);
</script>
