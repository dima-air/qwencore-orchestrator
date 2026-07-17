<template>
  <SlmsAppLayout title="Журнал нарядов" @logout="logout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader
        title="Журнал нарядов"
        subtitle="Обработка пакетов трудозатрат (batch_id), статусы и повтор постановки в очередь Celery."
      />
      <SlmsPageFilters>
        <v-text-field
          v-model="batchFilter"
          label="Фильтр batch_id (UUID)"
          density="compact"
          clearable
          class="mb-2"
          style="max-width: 420px"
          @keyup.enter="load"
        />
        <div class="slms-toolbar slms-toolbar--flush">
        <SlmsBtn color="primary" @click="load">Обновить</SlmsBtn>
        <SlmsBtn
          color="secondary"
          variant="tonal"
          :disabled="!canRetryBatch"
          :loading="retrying"
          title="Снова поставить в очередь process_labor_batch (нужны Redis и воркер -Q default,celery)"
          @click="retryBatch"
        >
          Повторить batch (Celery)
        </SlmsBtn>
        </div>
      </SlmsPageFilters>
      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4 rounded" />
      <v-alert v-if="err" type="error" class="mb-4">{{ err }}</v-alert>
      <SlmsCard>
        <SlmsDataTable :headers="headers" :items="items" :items-per-page="25" no-data-text="Нет нарядов">
          <template #[`item.status`]="{ item }">
            <v-chip size="small" :color="chipColor(item.status)" variant="tonal">{{ item.status }}</v-chip>
          </template>
          <template #[`item.result_log`]="{ item }">
            <span class="text-truncate d-inline-block" style="max-width: 200px" :title="item.result_log ?? ''">
              {{ item.result_log || "—" }}
            </span>
          </template>
        </SlmsDataTable>
      </SlmsCard>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiFetch } from "@/api/client";
import SlmsPageFilters from "@/components/layout/SlmsPageFilters.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsDataTable from "@/components/SlmsDataTable.vue";
import type { SlmsTableHeader } from "@/components/SlmsDataTable.vue";
import { useLogout } from "@/composables/useLogout";

type Row = {
  id: string;
  batch_id: string;
  status: string;
  change_recordid: string;
  subprocess_name: string;
  work_kind: string;
  result_log: string | null;
  error_message: string | null;
  external_order_id: string | null;
};

const { logout } = useLogout();
const loading = ref(false);
const err = ref("");
const items = ref<Row[]>([]);
const batchFilter = ref("");
const retrying = ref(false);

const uuidRe =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

const canRetryBatch = computed(() => {
  const s = batchFilter.value.trim();
  if (!uuidRe.test(s)) return false;
  return items.value.some((r) => r.batch_id === s && r.status === "pending");
});

const headers: readonly SlmsTableHeader[] = [
  { title: "Статус", key: "status", width: "110px" },
  { title: "Batch", key: "batch_id" },
  { title: "Изменение", key: "change_recordid" },
  { title: "Подпроцесс", key: "subprocess_name" },
  { title: "Вид работ", key: "work_kind" },
  { title: "Наряд", key: "external_order_id" },
  { title: "Лог", key: "result_log" },
  { title: "Ошибка", key: "error_message" },
];

function chipColor(s: string): string {
  if (s === "success") return "success";
  if (s === "failed") return "error";
  if (s === "pending") return "warning";
  return "default";
}

async function load() {
  loading.value = true;
  err.value = "";
  try {
    const q = batchFilter.value.trim()
      ? `?batch_id=${encodeURIComponent(batchFilter.value.trim())}`
      : "";
    const res = await apiFetch<{ items: Row[]; total: number }>(`/api/labor/orders${q}`);
    items.value = res.items;
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    loading.value = false;
  }
}

async function retryBatch() {
  const id = batchFilter.value.trim();
  if (!uuidRe.test(id) || !canRetryBatch.value) return;
  retrying.value = true;
  err.value = "";
  try {
    await apiFetch<{ task_id: string; pending_orders: number }>(
      `/api/labor/batches/${encodeURIComponent(id)}/retry`,
      { method: "POST" },
    );
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    retrying.value = false;
  }
}

onMounted(() => void load());
</script>
