<template>
  <div>
    <v-alert v-if="err" type="error" class="mb-4" density="compact" closable @click:close="err = ''">
      {{ err }}
    </v-alert>
    <v-alert v-if="msg" type="success" class="mb-4" density="compact" closable @click:close="msg = ''">
      {{ msg }}
    </v-alert>

    <v-row dense>
      <v-col cols="12" md="6" lg="4">
        <v-card variant="outlined" class="pa-4 h-100" rounded="lg">
          <div class="text-subtitle-1 mb-3" style="font-family: var(--slms-font-display)">Проверка АИХ ИТ</div>
          <div class="d-flex flex-column ga-2">
            <SlmsBtn
              color="primary"
              variant="tonal"
              :loading="testingMain"
              @click="runTestMain"
            >
              Тест основного отчёта (CSV)
            </SlmsBtn>
            <SlmsBtn variant="tonal" :loading="testingQuality" @click="runTestQuality">
              Тест отчётов качества
            </SlmsBtn>
          </div>
          <v-expand-transition>
            <pre
              v-if="testDump"
              class="text-caption mt-3 pa-2 rounded"
              style="background: rgb(var(--v-theme-surface-variant), 0.25); max-height: 200px; overflow: auto"
>{{ testDump }}</pre>
          </v-expand-transition>
        </v-card>
      </v-col>

      <v-col cols="12" md="6" lg="4">
        <v-card variant="outlined" class="pa-4 h-100" rounded="lg">
          <div class="text-subtitle-1 mb-3" style="font-family: var(--slms-font-display)">Выгрузка CSV (количество)</div>
          <v-text-field
            v-model="syncStart"
            type="date"
            label="С даты"
            density="compact"
            hide-details
            prepend-inner-icon="mdi-calendar"
            class="mb-2"
          />
          <v-text-field
            v-model="syncEnd"
            type="date"
            label="По дату"
            density="compact"
            hide-details
            prepend-inner-icon="mdi-calendar"
            :min="syncStart || undefined"
            class="mb-3"
          />
          <div class="d-flex flex-wrap ga-2">
            <SlmsBtn color="primary" :loading="startingSync" @click="startSync">Запустить синхронизацию</SlmsBtn>
            <SlmsBtn variant="tonal" :loading="startingRetry" @click="startRetry">Дозагрузить сбои</SlmsBtn>
          </div>
          <v-text-field
            v-model.number="interruptJobId"
            type="number"
            label="ID задачи для прерывания"
            density="compact"
            hide-details
            class="mt-3"
          />
          <SlmsBtn class="mt-2" variant="text" color="error" :disabled="!interruptJobId" @click="doInterrupt">
            Прервать задачу
          </SlmsBtn>
        </v-card>
      </v-col>

      <v-col cols="12" md="6" lg="4">
        <v-card variant="outlined" class="pa-4 h-100" rounded="lg">
          <div class="text-subtitle-1 mb-3" style="font-family: var(--slms-font-display)">Долгие режимы</div>
          <v-text-field
            v-model.number="durationHours"
            type="number"
            label="Длительность, ч"
            density="compact"
            hide-details
            class="mb-2"
          />
          <v-text-field
            v-model.number="intervalMinutes"
            type="number"
            label="Интервал повтора, мин"
            density="compact"
            hide-details
            class="mb-3"
          />
          <div class="d-flex flex-column ga-2">
            <SlmsBtn variant="tonal" :loading="startingAuto" @click="startAuto24">Авто 24 ч (retry)</SlmsBtn>
            <SlmsBtn variant="tonal" color="secondary" :loading="startingNight" @click="startOvernight">
              Ночная выгрузка
            </SlmsBtn>
          </div>
        </v-card>
      </v-col>

      <v-col cols="12" md="6">
        <v-card variant="outlined" class="pa-4" rounded="lg">
          <div class="text-subtitle-1 mb-3" style="font-family: var(--slms-font-display)">Качество (отчёты SSRS)</div>
          <v-text-field
            v-model="qualStart"
            type="date"
            label="С даты"
            density="compact"
            hide-details
            prepend-inner-icon="mdi-calendar"
            class="mb-2"
          />
          <v-text-field
            v-model="qualEnd"
            type="date"
            label="По дату"
            density="compact"
            hide-details
            prepend-inner-icon="mdi-calendar"
            :min="qualStart || undefined"
            class="mb-3"
          />
          <div class="d-flex flex-wrap ga-2 mb-3">
            <SlmsBtn color="primary" variant="tonal" :loading="startingQual" @click="startQualitySync">
              Синхронизация качества
            </SlmsBtn>
            <SlmsBtn variant="text" :loading="clearingCache" @click="clearQualityCache">Сбросить кэш CSV</SlmsBtn>
          </div>
          <div class="text-caption text-medium-emphasis">Статус последней задачи качества см. ниже (тип quality в БД).</div>
        </v-card>
      </v-col>

      <v-col cols="12" md="6">
        <v-card variant="outlined" class="pa-4" rounded="lg">
          <div class="text-subtitle-1 mb-3" style="font-family: var(--slms-font-display)">Excel → БД</div>
          <v-file-input
            v-model="fileModel"
            label="Файл .xlsx / .xls"
            density="compact"
            accept=".xlsx,.xls"
            show-size
            prepend-icon="mdi-file-excel"
            hide-details
            class="mb-3"
          />
          <div class="d-flex flex-wrap ga-2 mb-3">
            <SlmsBtn :loading="uploading" :disabled="!pickedFile" @click="doUpload">Загрузить в каталог In</SlmsBtn>
            <SlmsBtn variant="tonal" :loading="importing" @click="doImport">Импорт в БД</SlmsBtn>
          </div>
          <v-switch v-model="skipItogo" color="primary" density="compact" hide-details label="Пропускать строку «Итого»" />
        </v-card>
      </v-col>
    </v-row>

    <v-card variant="outlined" class="pa-4 mt-4" rounded="lg">
      <div class="slms-toolbar slms-toolbar--spread">
        <div class="text-subtitle-1" style="font-family: var(--slms-font-display)">Статус и пробелы</div>
        <div class="d-flex flex-wrap align-center ga-2">
          <SlmsBtn size="small" variant="tonal" :loading="loadingStatus" @click="refreshAll">Обновить</SlmsBtn>
          <v-switch v-model="autoRefresh" hide-details density="compact" color="primary" label="Авто 5 с" />
        </div>
      </div>
      <v-row dense>
        <v-col cols="12" md="6">
          <div class="text-caption text-medium-emphasis mb-1">Синхронизация CSV (последняя задача)</div>
          <v-progress-linear :model-value="csvStatus.progress_pct" color="primary" class="mb-2 rounded" height="8" />
          <ul class="text-body-2 pl-4">
            <li>job_id: {{ csvStatus.job_id ?? "—" }}</li>
            <li>phase: {{ csvStatus.phase }}</li>
            <li>processed: {{ csvStatus.processed_days }} / {{ csvStatus.total_days }}</li>
            <li>loaded: {{ csvStatus.days_loaded }}, skipped: {{ csvStatus.days_skipped }}</li>
            <li>success: {{ csvStatus.success }}</li>
            <li v-if="csvStatus.failed_dates?.length">failed_dates: {{ csvStatus.failed_dates.slice(0, 8).join(", ") }}…</li>
          </ul>
        </v-col>
        <v-col cols="12" md="6">
          <div class="text-caption text-medium-emphasis mb-1">Синхронизация качества</div>
          <v-progress-linear :model-value="qualStatus.progress_pct" color="secondary" class="mb-2 rounded" height="8" />
          <ul class="text-body-2 pl-4">
            <li>job_id: {{ qualStatus.job_id ?? "—" }}</li>
            <li>phase: {{ qualStatus.phase }}</li>
            <li>processed: {{ qualStatus.processed_days }} / {{ qualStatus.total_days }}</li>
            <li>success: {{ qualStatus.success }}</li>
          </ul>
        </v-col>
        <v-col cols="12">
          <div class="text-caption text-medium-emphasis mb-1">Пропуски дней (с эталонной даты по вчера)</div>
          <p class="text-body-2">
            Всего без данных: <strong>{{ gaps.total }}</strong>
            <span v-if="gaps.first_missing">, с {{ gaps.first_missing }} по {{ gaps.last_missing }}</span>
          </p>
          <p v-if="gaps.gaps.length" class="text-caption text-medium-emphasis text-truncate" :title="gaps.gaps.join(', ')">
            {{ gaps.gaps.slice(0, 12).join(", ") }}{{ gaps.gaps.length > 12 ? "…" : "" }}
          </p>
        </v-col>
      </v-row>
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import {
  scoDeleteQualityCache,
  scoGetSyncGaps,
  scoGetSyncQualityStatus,
  scoGetSyncQualityTestConnection,
  scoGetSyncStatus,
  scoGetSyncTestConnection,
  scoPostImport,
  scoPostSync,
  scoPostSyncAuto24h,
  scoPostSyncInterrupt,
  scoPostSyncOvernight,
  scoPostSyncQuality,
  scoPostSyncRetry,
  scoUploadExcel,
  type ScoSyncStatus,
} from "@/api/sco";

const err = ref("");
const msg = ref("");
const testDump = ref("");

const syncStart = ref("");
const syncEnd = ref("");
const qualStart = ref("");
const qualEnd = ref("");
const durationHours = ref(24);
const intervalMinutes = ref(30);
const interruptJobId = ref<number | null>(null);

const testingMain = ref(false);
const testingQuality = ref(false);
const startingSync = ref(false);
const startingRetry = ref(false);
const startingAuto = ref(false);
const startingNight = ref(false);
const startingQual = ref(false);
const clearingCache = ref(false);
const uploading = ref(false);
const importing = ref(false);
const loadingStatus = ref(false);

function emptySyncStatus(): ScoSyncStatus {
  return {
    job_id: null,
    started_at: null,
    finished_at: null,
    updated_at: null,
    total_days: 0,
    processed_days: 0,
    days_loaded: 0,
    days_skipped: 0,
    progress_pct: 0,
    errors: [],
    success: false,
    failed_dates: [],
    phase: "idle",
    retry_of_job_id: null,
    start_date: null,
    end_date: null,
  };
}

const csvStatus = ref(emptySyncStatus());
const qualStatus = ref(emptySyncStatus());
const gaps = ref({
  gaps: [] as string[],
  total: 0,
  from: "",
  to: "",
  first_missing: null as string | null,
  last_missing: null as string | null,
});

const fileModel = ref<File[] | File | null>(null);
const skipItogo = ref(true);
const autoRefresh = ref(true);
let pollTimer: ReturnType<typeof setInterval> | null = null;

const pickedFile = ref<File | null>(null);

watch(fileModel, (v) => {
  if (Array.isArray(v) && v[0]) pickedFile.value = v[0];
  else if (v && typeof v === "object" && "name" in v) pickedFile.value = v as File;
  else pickedFile.value = null;
});

function flashError(e: unknown) {
  err.value = e instanceof Error ? e.message : "Ошибка";
}

function flashOk(text: string) {
  msg.value = text;
}

async function refreshAll() {
  loadingStatus.value = true;
  err.value = "";
  try {
    const [c, q, g] = await Promise.all([scoGetSyncStatus(), scoGetSyncQualityStatus(), scoGetSyncGaps()]);
    csvStatus.value = c;
    qualStatus.value = q;
    gaps.value = g;
    if (c.job_id != null) interruptJobId.value = c.job_id;
  } catch (e) {
    flashError(e);
  } finally {
    loadingStatus.value = false;
  }
}

async function runTestMain() {
  testingMain.value = true;
  testDump.value = "";
  try {
    const r = await scoGetSyncTestConnection();
    testDump.value = JSON.stringify(r, null, 2);
    flashOk(r.ok ? "Основной отчёт: OK" : "Проверьте ответ");
  } catch (e) {
    flashError(e);
  } finally {
    testingMain.value = false;
  }
}

async function runTestQuality() {
  testingQuality.value = true;
  testDump.value = "";
  try {
    const r = await scoGetSyncQualityTestConnection();
    testDump.value = JSON.stringify(r, null, 2);
    flashOk((r as { ok?: boolean }).ok ? "Качество: OK" : "Проверьте ответ");
  } catch (e) {
    flashError(e);
  } finally {
    testingQuality.value = false;
  }
}

async function startSync() {
  startingSync.value = true;
  try {
    await scoPostSync({
      start_date: syncStart.value.trim() || undefined,
      end_date: syncEnd.value.trim() || undefined,
    });
    flashOk("Синхронизация CSV поставлена в очередь");
    await refreshAll();
  } catch (e) {
    flashError(e);
  } finally {
    startingSync.value = false;
  }
}

async function startRetry() {
  startingRetry.value = true;
  try {
    await scoPostSyncRetry(null);
    flashOk("Дозагрузка поставлена в очередь");
    await refreshAll();
  } catch (e) {
    flashError(e);
  } finally {
    startingRetry.value = false;
  }
}

async function doInterrupt() {
  const id = interruptJobId.value;
  if (id == null) return;
  try {
    const r = await scoPostSyncInterrupt(id);
    flashOk(r.message);
    await refreshAll();
  } catch (e) {
    flashError(e);
  }
}

async function startAuto24() {
  startingAuto.value = true;
  try {
    await scoPostSyncAuto24h({
      start_date: syncStart.value.trim() || undefined,
      end_date: syncEnd.value.trim() || undefined,
      duration_hours: durationHours.value,
      interval_minutes: intervalMinutes.value,
    });
    flashOk("Авто-режим 24 ч запущен");
  } catch (e) {
    flashError(e);
  } finally {
    startingAuto.value = false;
  }
}

async function startOvernight() {
  startingNight.value = true;
  try {
    await scoPostSyncOvernight({
      duration_hours: durationHours.value,
      interval_minutes: intervalMinutes.value,
    });
    flashOk("Ночная выгрузка запущена");
  } catch (e) {
    flashError(e);
  } finally {
    startingNight.value = false;
  }
}

async function startQualitySync() {
  startingQual.value = true;
  try {
    await scoPostSyncQuality({
      start_date: qualStart.value.trim() || undefined,
      end_date: qualEnd.value.trim() || undefined,
    });
    flashOk("Синхронизация качества поставлена в очередь");
    await refreshAll();
  } catch (e) {
    flashError(e);
  } finally {
    startingQual.value = false;
  }
}

async function clearQualityCache() {
  clearingCache.value = true;
  try {
    const r = await scoDeleteQualityCache(null);
    flashOk(r.message);
  } catch (e) {
    flashError(e);
  } finally {
    clearingCache.value = false;
  }
}

async function doUpload() {
  const f = pickedFile.value;
  if (!f) return;
  uploading.value = true;
  try {
    const r = await scoUploadExcel(f);
    flashOk(`Файл «${r.filename}» загружен (${r.type})`);
    fileModel.value = null;
    pickedFile.value = null;
  } catch (e) {
    flashError(e);
  } finally {
    uploading.value = false;
  }
}

async function doImport() {
  importing.value = true;
  try {
    const r = await scoPostImport(skipItogo.value);
    flashOk(`Импорт завершён, недель: ${r.count}`);
    await refreshAll();
  } catch (e) {
    flashError(e);
  } finally {
    importing.value = false;
  }
}

onMounted(async () => {
  document.title = "СЦО — синхронизация — SmartLMS";
  await refreshAll();
  pollTimer = setInterval(() => {
    if (autoRefresh.value) void refreshAll();
  }, 5000);
});

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer);
});
</script>
