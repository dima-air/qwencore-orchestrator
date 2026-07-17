<template>
  <SlmsAppLayout title="Импорт Robin" @logout="logout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader title="Импорт робота Робин">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Загрузите один файл <strong>.itrobot</strong> или <strong>.rfs</strong> (экспорт из Robin Studio) — SmartLMS
          оценит совместимость и сгенерирует Python-сценарий. Режим <strong>«Из папки»</strong> помогает найти нужный
          файл в каталоге проекта; на сервер по-прежнему уходит <strong>один</strong> выбранный файл. Передача нескольких
          файлов за один запрос потребует отдельной доработки API.
        </p>
      </SlmsPageHeader>

      <v-row>
        <v-col cols="12" lg="10" xl="8">
          <SlmsCard rounded="lg">
            <v-card-title class="text-body-2 font-weight-medium pa-3 pb-2">Файл робота</v-card-title>
            <v-card-text>
              <div class="mb-4">
                <div class="text-caption text-medium-emphasis mb-2">Источник</div>
                <v-btn-toggle
                  v-model="sourceMode"
                  mandatory
                  divided
                  density="compact"
                  color="primary"
                  variant="outlined"
                  @update:model-value="onSourceModeChange"
                >
                  <v-btn value="file" size="small">Один файл</v-btn>
                  <v-btn value="folder" size="small">Из папки</v-btn>
                </v-btn-toggle>
              </div>

              <v-file-input
                v-if="sourceMode === 'file'"
                v-model="fileModel"
                label="Файл .itrobot или .rfs"
                accept=".itrobot,.rfs,.txt"
                variant="outlined"
                density="compact"
                prepend-icon="mdi-file-code-outline"
                show-size
                hide-details="auto"
                class="mb-3"
                @update:model-value="onFilePicked"
              />

              <div v-else class="mb-3">
                <input
                  ref="folderInputEl"
                  type="file"
                  class="d-none"
                  webkitdirectory
                  multiple
                  @change="onFolderPicked"
                >
                <div class="d-flex flex-wrap align-center ga-2 mb-3">
                  <v-btn color="primary" variant="tonal" prepend-icon="mdi-folder-open" @click="openFolderPicker">
                    Выбрать папку
                  </v-btn>
                  <span v-if="folderLabel" class="text-body-2 text-medium-emphasis text-truncate" style="max-width: 100%">
                    {{ folderLabel }}
                  </span>
                </div>
                <v-select
                  v-if="folderSelectItems.length"
                  v-model="selectedFolderIndex"
                  :items="folderSelectItems"
                  item-title="title"
                  item-value="value"
                  label="Файл для валидации и импорта"
                  variant="outlined"
                  density="compact"
                  hide-details="auto"
                  @update:model-value="syncSelectedFileFromFolder"
                />
                <v-alert
                  v-else-if="folderChosen && !folderSelectItems.length"
                  type="warning"
                  density="compact"
                  variant="tonal"
                  class="text-body-2"
                >
                  В выбранной папке нет файлов с расширениями .rfs, .itrobot или .txt (как поддерживает API).
                </v-alert>
                <v-alert v-else type="info" density="compact" variant="tonal" class="text-body-2">
                  Выберите папку проекта Robin — список отфильтруется до поддерживаемых типов.
                </v-alert>
              </div>

              <v-text-field
                v-model="slugOverride"
                label="Slug сценария (необязательно)"
                hint="Пусто — из имени файла"
                variant="outlined"
                density="compact"
                hide-details="auto"
                class="mb-3"
              />
              <v-text-field
                v-model="titleOverride"
                label="Заголовок (необязательно)"
                variant="outlined"
                density="compact"
                hide-details="auto"
                class="mb-4"
              />
              <v-alert v-if="errorMsg" type="error" density="compact" class="mb-4" closable @click:close="errorMsg = ''">
                {{ errorMsg }}
              </v-alert>
              <v-alert v-if="successMsg" type="success" density="compact" class="mb-4" closable @click:close="successMsg = ''">
                {{ successMsg }}
              </v-alert>
              <p v-if="lastCatalogSlug" class="text-body-2 mb-4">
                <span class="text-medium-emphasis">Дальше:</span>
                <RouterLink
                  class="text-primary text-decoration-none font-weight-medium ml-1"
                  :to="{ name: 'scenario-run', params: { slug: lastCatalogSlug } }"
                >
                  Запуск сценария
                </RouterLink>
                <span class="text-medium-emphasis mx-1">·</span>
                <RouterLink
                  class="text-primary text-decoration-none font-weight-medium"
                  :to="{ name: 'scenario-import' }"
                >
                  Библиотека .smartscenario
                </RouterLink>
                <span class="text-medium-emphasis mx-1">·</span>
                <RouterLink
                  class="text-primary text-decoration-none font-weight-medium"
                  :to="{ name: 'scenario-builder' }"
                >
                  Конструктор
                </RouterLink>
              </p>
              <div class="d-flex flex-wrap gap-2">
                <v-btn color="primary" variant="tonal" :disabled="!selectedFile" :loading="validating" @click="validate">
                  Валидация
                </v-btn>
                <v-btn
                  color="primary"
                  :disabled="!selectedFile || (!!lastValidation && lastValidation.validation.total_actions === 0) || importing"
                  :loading="importing"
                  @click="doImport"
                >
                  Импорт
                </v-btn>
              </div>

              <v-card v-if="lastValidation" variant="outlined" class="mt-4 pa-3">
                <div class="text-subtitle-2 mb-2">Результат проверки</div>
                <p class="text-body-2">
                  Совместимость: <strong>{{ lastValidation.validation.compatibility_score }}%</strong> · тип:
                  {{ lastValidation.validation.robot_type }} · действий: {{ lastValidation.validation.total_actions }}
                </p>
                <v-alert
                  v-if="lastValidation.validation.total_actions === 0"
                  type="warning"
                  density="compact"
                  variant="tonal"
                  class="mt-2 text-body-2"
                >
                  Файл не содержит действий. Вероятно, нужен другой файл (главный .itrobot или .rfs).
                </v-alert>
                <v-expansion-panels v-if="lastValidation.validation.issues.length" variant="accordion" class="mt-2">
                  <v-expansion-panel
                    v-for="(issue, idx) in lastValidation.validation.issues"
                    :key="idx"
                    :title="`${issue.level}: ${issue.action_type}`"
                  >
                    <v-expansion-panel-text>{{ issue.message }} (×{{ issue.count }})</v-expansion-panel-text>
                  </v-expansion-panel>
                </v-expansion-panels>
              </v-card>
            </v-card-text>
          </SlmsCard>
        </v-col>
      </v-row>

      <v-row class="mt-2">
        <v-col cols="12">
          <SlmsCard rounded="lg" class="robin-history-card">
            <v-card-title class="text-body-2 font-weight-medium pa-3 pb-2 d-flex align-center flex-wrap ga-2">
              <span>История импортов</span>
              <v-chip size="small" variant="tonal" color="primary" class="font-weight-regular">
                {{ history.length }} записей
              </v-chip>
            </v-card-title>
            <v-card-text class="pa-0 pt-2">
              <div class="robin-history-table-wrap">
                <v-data-table
                  :headers="historyHeaders"
                  :items="history"
                  :loading="historyLoading"
                  density="compact"
                  class="slms-data-table elevation-0 robin-import-table"
                  :items-per-page="15"
                  :items-per-page-options="[10, 15, 25, 50]"
                  fixed-header
                  height="480"
                >
                  <template #[`item.source_filename`]="{ item }">
                    <span class="robin-file-cell" :title="item.source_filename">{{ item.source_filename }}</span>
                  </template>
                  <template #[`item.compatibility_score`]="{ item }"> {{ item.compatibility_score }}% </template>
                  <template #[`item.created_at`]="{ item }">
                    {{ formatDateShort(item.created_at) }}
                  </template>
                  <template #[`item.actions`]="{ item }">
                    <div class="d-flex flex-wrap gap-1 justify-end">
                      <v-btn
                        size="small"
                        variant="tonal"
                        color="primary"
                        :loading="promotingId === item.import_id"
                        @click="promote(item.import_id)"
                      >
                        В каталог
                      </v-btn>
                      <v-btn size="small" variant="outlined" @click="openDebug(item)"> Отладка </v-btn>
                    </div>
                  </template>
                </v-data-table>
              </div>
            </v-card-text>
          </SlmsCard>
        </v-col>
      </v-row>

      <v-dialog v-model="debugOpen" max-width="720" scrollable>
        <SlmsCard rounded="lg" :elevation="8">
          <v-card-title class="text-body-1 font-weight-medium">Запуск сценария (отладка)</v-card-title>
          <v-card-text>
            <v-alert type="info" density="compact" variant="tonal" class="text-body-2 mb-3">
              При нажатии «Запустить» импорт при необходимости будет опубликован в каталог автоматически. Кнопка «В каталог»
              нужна, если хотите только добавить сценарий без запуска.
            </v-alert>
            <p class="text-body-2 text-medium-emphasis mb-3">
              Slug: <strong>{{ debugRow?.slug ?? "—" }}</strong>
            </p>
            <v-select
              v-model="debugConnId"
              :items="connections"
              item-title="name"
              item-value="id"
              label="Подключение СДО"
              variant="outlined"
              density="compact"
              hide-details="auto"
              class="mb-3"
              :disabled="!connections.length"
            />
            <v-checkbox v-model="debugDryRun" hide-details density="compact" label="Dry-run (без браузера, только лог шагов)" class="mb-1" />
            <v-checkbox
              v-model="debugScreenshots"
              hide-details
              density="compact"
              label="Скриншоты после каждого действия (реальный Chromium)"
              class="mb-3"
            />
            <v-select
              v-model="debugExecutionMode"
              :items="executionModeItems"
              item-title="title"
              item-value="value"
              label="Режим окна"
              variant="outlined"
              density="compact"
              hide-details="auto"
            />

            <v-alert
              v-if="debugCredentialFindings.length"
              type="warning"
              density="compact"
              variant="tonal"
              class="mt-3 text-body-2"
            >
              <div class="font-weight-medium mb-1">
                Обнаружены жёстко зашитые ключи / логины ({{ debugCredentialFindings.length }})
              </div>
              <div class="text-caption text-medium-emphasis mb-1">
                Замените их на параметры сценария перед запуском в рабочей среде:
              </div>
              <ul class="pl-4 robin-credential-list">
                <li v-for="(f, i) in debugCredentialFindings" :key="i">{{ f }}</li>
              </ul>
            </v-alert>

            <div v-if="debugPhase !== 'idle'" class="mt-4">
              <div class="d-flex align-center flex-wrap gap-2 mb-2">
                <span class="text-caption text-medium-emphasis">Статус</span>
                <v-chip v-if="debugPhase === 'starting'" size="small" color="primary" variant="tonal">Публикация…</v-chip>
                <v-chip v-else-if="debugPhase === 'streaming'" size="small" color="primary" variant="tonal">Выполнение</v-chip>
                <v-chip v-else-if="debugPhase === 'done'" size="small" color="success" variant="tonal">Завершено</v-chip>
                <v-chip v-else-if="debugPhase === 'error'" size="small" color="error" variant="tonal">Ошибка</v-chip>
              </div>
              <v-progress-linear
                :model-value="debugProgressPct"
                color="primary"
                height="8"
                rounded
                class="mb-2"
              />
              <p class="text-body-2 text-medium-emphasis mb-0">{{ debugProgressMsg || "—" }}</p>
            </div>

            <v-alert v-if="debugResult" type="info" density="compact" variant="tonal" class="mt-3 text-body-2">
              Задача Celery: <code>{{ debugResult.task_id }}</code>
              <br>
              Запись журнала:
              <code v-if="debugResult.scenario_run_id">{{ debugResult.scenario_run_id }}</code>
              <span v-else class="text-medium-emphasis">—</span>
            </v-alert>

            <v-alert v-if="debugStreamError" type="error" density="compact" variant="tonal" class="mt-3 text-body-2">
              {{ debugStreamError }}
            </v-alert>

            <div v-if="debugResultSummary" class="mt-3">
              <div class="text-subtitle-2 mb-1">Кратко</div>
              <p class="text-body-2">{{ debugResultSummary }}</p>
            </div>

            <div v-if="debugTimeline.length" class="mt-3">
              <div class="text-subtitle-2 mb-1">Что происходит</div>
              <v-list density="compact" class="py-0 bg-transparent">
                <v-list-item
                  v-for="(item, idx) in debugTimeline"
                  :key="`dbg-${idx}`"
                  class="px-0"
                >
                  <template #prepend>
                    <v-icon size="16" color="primary">mdi-circle-small</v-icon>
                  </template>
                  <v-list-item-title class="text-body-2">{{ item }}</v-list-item-title>
                </v-list-item>
              </v-list>
            </div>

            <v-expansion-panels v-if="debugPlannedStepsRu.length" variant="accordion" class="mt-3">
              <v-expansion-panel :title="`Журнал шагов (${debugPlannedStepsRu.length})`">
                <v-expansion-panel-text>
                  <v-table density="compact" class="slms-debug-table">
                    <thead>
                      <tr>
                        <th class="text-left">№</th>
                        <th class="text-left">Шаг</th>
                        <th class="text-left">Детали</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="step in debugPlannedStepsRu" :key="step.idx">
                        <td>{{ step.idx }}</td>
                        <td>{{ step.title }}</td>
                        <td class="text-body-2">{{ step.detail }}</td>
                      </tr>
                    </tbody>
                  </v-table>
                </v-expansion-panel-text>
              </v-expansion-panel>
            </v-expansion-panels>

            <div v-if="debugResultFacts.length" class="mt-3">
              <div class="text-subtitle-2 mb-1">Итог выполнения</div>
              <ul class="pl-4 text-body-2">
                <li v-for="(fact, idx) in debugResultFacts" :key="`fact-${idx}`">{{ fact }}</li>
              </ul>
            </div>

            <v-expansion-panels v-if="debugFinalResultJson" variant="accordion" class="mt-3">
              <v-expansion-panel title="Технические данные (JSON)">
                <v-expansion-panel-text>
                  <pre class="text-body-2 slms-json-pre">{{ debugFinalResultJson }}</pre>
                </v-expansion-panel-text>
              </v-expansion-panel>
            </v-expansion-panels>
            <div v-else class="mt-3 text-body-2 text-medium-emphasis">
              Результат в формате JSON отсутствует.
            </div>
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn variant="text" @click="debugOpen = false">Закрыть</v-btn>
            <v-btn
              color="primary"
              :loading="debugStarting"
              :disabled="!debugConnId || !debugRow || debugStarting || debugRunBlockedNoActions"
              @click="startDebugRun"
            >
              Запустить
            </v-btn>
          </v-card-actions>
        </SlmsCard>
      </v-dialog>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { apiFetch, openAuthorizedEventStream } from "@/api/client";
import {
  getRobinImport,
  importRobinFile,
  isRobinSourceFilename,
  listRobinImports,
  promoteRobinImport,
  type RobinImportListItem,
  type RobinImportResponse,
  type RobinValidateResponse,
  validateRobinFile,
} from "@/api/robin";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";

const { logout } = useLogout();

type ImportResponse = Awaited<ReturnType<typeof importRobinFile>>;

const sourceMode = ref<"file" | "folder">("file");
const fileModel = ref<File | File[] | null>(null);
const selectedFile = ref<File | null>(null);

const folderInputEl = ref<HTMLInputElement | null>(null);
const folderFiles = ref<File[]>([]);
const folderLabel = ref("");
const folderChosen = ref(false);
const selectedFolderIndex = ref<number | null>(null);

const slugOverride = ref("");
const titleOverride = ref("");
const validating = ref(false);
const importing = ref(false);
const historyLoading = ref(false);
const errorMsg = ref("");
const successMsg = ref("");
/** Slug последнего успешного импорта / публикации — ссылки «Дальше». */
const lastCatalogSlug = ref<string | null>(null);
const lastValidation = ref<RobinValidateResponse | null>(null);
const history = ref<RobinImportListItem[]>([]);

const folderSelectItems = computed(() =>
  folderFiles.value.map((f, i) => ({
    title: `${f.name} (${formatBytes(f.size)})`,
    value: i,
  })),
);

const historyHeaders = [
  { title: "Файл", key: "source_filename", width: "32%" },
  { title: "Slug", key: "slug", width: "12%" },
  { title: "Формат", key: "source_format", width: "8%" },
  { title: "Совместимость", key: "compatibility_score", width: "9%" },
  { title: "Статус", key: "status", width: "10%" },
  { title: "Дата", key: "created_at", width: "14%" },
  { title: "Действия", key: "actions", sortable: false, width: "16%", align: "end" as const },
];

type SdoConn = { id: string; name: string; is_default?: boolean };

const connections = ref<SdoConn[]>([]);
const promotingId = ref<string | null>(null);
const debugOpen = ref(false);
const debugRow = ref<RobinImportListItem | null>(null);
/** Полный отчёт импорта для отладки (security_findings, total_actions). */
const debugImportDetail = ref<RobinImportResponse | null>(null);
const debugConnId = ref<string | null>(null);
const debugDryRun = ref(true);
const debugScreenshots = ref(false);
const debugExecutionMode = ref<"auto" | "headless" | "headed">("auto");
const debugStarting = ref(false);
const debugResult = ref<{ task_id: string; scenario_run_id: string | null } | null>(null);
const debugPhase = ref<"idle" | "starting" | "streaming" | "done" | "error">("idle");
const debugProgressPct = ref(0);
const debugProgressMsg = ref("");
const debugStreamError = ref("");
const debugFinalResult = ref<Record<string, unknown> | null>(null);
const debugTimeline = ref<string[]>([]);
let debugStreamAbort: AbortController | null = null;

const executionModeItems = [
  { title: "Авто (как на сервере)", value: "auto" },
  { title: "Headless", value: "headless" },
  { title: "С окном (headed)", value: "headed" },
];

const debugFinalResultJson = computed(() => {
  const r = debugFinalResult.value;
  if (!r || typeof r !== "object") return "";
  try {
    const s = JSON.stringify(r, null, 2);
    return s.length > 20000 ? `${s.slice(0, 20000)}\n… (обрезано)` : s;
  } catch {
    return String(r);
  }
});

const debugPlannedSteps = computed(() => {
  const r = debugFinalResult.value;
  if (!r || !Array.isArray((r as { planned_steps?: unknown }).planned_steps)) return [];
  return (r as { planned_steps: unknown[] }).planned_steps;
});

const debugPlannedStepsRu = computed(() =>
  debugPlannedSteps.value.map((raw, i) => {
    const row = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
    const action = String(row.action ?? "");
    const args = Array.isArray(row.args) ? row.args.map((x) => String(x)).join(", ") : "";
    const kwargs = row.kwargs && typeof row.kwargs === "object"
      ? Object.entries(row.kwargs as Record<string, unknown>).map(([k, v]) => `${k}=${String(v)}`).join(", ")
      : "";
    return {
      idx: i + 1,
      title: formatActionRu(action),
      detail: [args, kwargs].filter(Boolean).join(" · ") || "—",
    };
  }),
);

const debugResultFacts = computed(() => {
  const r = debugFinalResult.value;
  if (!r || typeof r !== "object") return [] as string[];
  const out: string[] = [];
  if (r.ok === true) out.push("Сценарий завершился успешно.");
  if (r.ok === false) out.push("Сценарий завершился с ошибкой логики (ok=false).");
  if (typeof r.message === "string" && r.message.trim()) out.push(`Сообщение: ${r.message}`);
  if (typeof r.step_count === "number") out.push(`Количество шагов: ${r.step_count}.`);
  if (Array.isArray(r.planned_steps)) out.push(`Записано шагов dry-run: ${r.planned_steps.length}.`);
  if (Array.isArray(r.debug_screenshots)) out.push(`Скриншотов: ${r.debug_screenshots.length}.`);
  return out;
});

const debugResultSummary = computed(() => summarizeDebugResult(debugFinalResult.value));

const debugCredentialFindings = computed(
  () => debugImportDetail.value?.validation.security_findings ?? [],
);

/** Публикация с 0 действий запрещена API — блокируем запуск отладки. */
const debugRunBlockedNoActions = computed(
  () => debugImportDetail.value !== null && debugImportDetail.value.validation.total_actions === 0,
);

function summarizeDebugResult(r: Record<string, unknown> | null): string {
  if (!r) return "";
  if (r.dry_run === true && Array.isArray(r.planned_steps)) {
    return `Dry-run: записано шагов ${r.planned_steps.length}.`;
  }
  if (typeof r.step_count === "number") {
    return `Шагов (dry-run): ${r.step_count}.`;
  }
  if (Array.isArray(r.debug_screenshots) && r.debug_screenshots.length) {
    return `Скриншотов: ${r.debug_screenshots.length}. Пути — в JSON ниже.`;
  }
  if (r.ok === false && typeof r.message === "string") {
    return `Сценарий вернул ok=false: ${r.message}`;
  }
  if (r.ok === true || r.ok === undefined) {
    return "Сценарий отработал; подробности смотрите в блоках «Что происходит» и «Итог выполнения».";
  }
  return "";
}

function formatActionRu(actionRaw: string): string {
  const action = String(actionRaw || "").trim();
  if (!action) return "Шаг";
  if (action.includes("goto")) return "Открыть страницу";
  if (action.includes(".click")) return "Клик";
  if (action.includes(".fill")) return "Заполнить поле";
  if (action.includes("keyboard.press")) return "Нажатие клавиши";
  if (action.includes(".wait_for") || action.includes("wait_for_selector")) return "Ожидание элемента";
  if (action.includes(".select_option")) return "Выбор значения";
  if (action.includes(".check")) return "Отметить чекбокс";
  if (action.includes(".uncheck")) return "Снять чекбокс";
  if (action.includes(".screenshot")) return "Скриншот";
  return action;
}

function pushDebugTimeline(message: string) {
  const text = String(message || "").trim();
  if (!text) return;
  const last = debugTimeline.value[debugTimeline.value.length - 1];
  if (last === text) return;
  debugTimeline.value.push(text);
}

function resetDebugRunState() {
  debugProgressPct.value = 0;
  debugProgressMsg.value = "";
  debugPhase.value = "idle";
  debugStreamError.value = "";
  debugFinalResult.value = null;
  debugResult.value = null;
  debugTimeline.value = [];
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} kB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function onFilePicked(files: File | File[] | null) {
  const f = Array.isArray(files) ? files[0] : files;
  selectedFile.value = f ?? null;
  lastValidation.value = null;
  errorMsg.value = "";
  successMsg.value = "";
}

function onSourceModeChange() {
  lastValidation.value = null;
  errorMsg.value = "";
  successMsg.value = "";
  if (sourceMode.value === "file") {
    folderFiles.value = [];
    folderLabel.value = "";
    folderChosen.value = false;
    selectedFolderIndex.value = null;
    fileModel.value = null;
    selectedFile.value = null;
  } else {
    fileModel.value = null;
    selectedFile.value = null;
    folderFiles.value = [];
    folderLabel.value = "";
    folderChosen.value = false;
    selectedFolderIndex.value = null;
  }
}

function openFolderPicker() {
  folderInputEl.value?.click();
}

function onFolderPicked(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const list = input.files;
  folderChosen.value = true;
  folderLabel.value = "";
  folderFiles.value = [];
  selectedFolderIndex.value = null;
  selectedFile.value = null;

  if (!list?.length) {
    input.value = "";
    return;
  }

  const first = list[0] as File & { webkitRelativePath?: string };
  const rel = first.webkitRelativePath || "";
  const folderName = rel.includes("/") ? rel.slice(0, rel.indexOf("/")) : "папка";
  folderLabel.value = folderName;

  const all = Array.from(list) as File[];
  const filtered = all.filter((f) => isRobinSourceFilename(f.name));
  folderFiles.value = filtered.sort((a, b) => a.name.localeCompare(b.name, "ru"));

  if (folderFiles.value.length) {
    selectedFolderIndex.value = 0;
    selectedFile.value = folderFiles.value[0]!;
  }

  input.value = "";
}

function syncSelectedFileFromFolder() {
  const idx = selectedFolderIndex.value;
  if (idx === null || idx === undefined) {
    selectedFile.value = null;
    return;
  }
  selectedFile.value = folderFiles.value[idx] ?? null;
  lastValidation.value = null;
  errorMsg.value = "";
  successMsg.value = "";
}

/** Короткая дата для таблицы (меньше ширины колонки). */
function formatDateShort(iso: string): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      year: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

async function loadHistory() {
  historyLoading.value = true;
  errorMsg.value = "";
  try {
    history.value = await listRobinImports();
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : "Не удалось загрузить историю";
    history.value = [];
  } finally {
    historyLoading.value = false;
  }
}

async function validate() {
  const file = selectedFile.value;
  if (!file) return;
  validating.value = true;
  errorMsg.value = "";
  successMsg.value = "";
  lastValidation.value = null;
  try {
    const data = await validateRobinFile(file);
    lastValidation.value = data;
    successMsg.value = `Проверка: совместимость ${data.validation.compatibility_score}%`;
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : "Ошибка валидации";
  } finally {
    validating.value = false;
  }
}

async function doImport() {
  const file = selectedFile.value;
  if (!file) return;
  importing.value = true;
  errorMsg.value = "";
  successMsg.value = "";
  lastCatalogSlug.value = null;
  try {
    const data: ImportResponse = await importRobinFile(file, {
      slug: slugOverride.value,
      title: titleOverride.value,
    });
    lastCatalogSlug.value = data.slug || null;
    if (data.validation.total_actions === 0) {
      errorMsg.value =
        "Импорт выполнен, но в файле 0 действий — сценарий ничего не сделает в СДО. " +
        "Проверьте, что загружен главный файл робота.";
    } else {
      successMsg.value = `Импорт выполнен: slug «${data.slug}», совместимость ${data.compatibility_score}%`;
    }
    await loadHistory();
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : "Ошибка импорта";
    lastCatalogSlug.value = null;
  } finally {
    importing.value = false;
  }
}

async function loadConnections() {
  try {
    const cn = await apiFetch<SdoConn[]>("/api/sdo-connections");
    connections.value = Array.isArray(cn) ? cn : [];
    const def = connections.value.find((c) => c.is_default);
    debugConnId.value = def?.id ?? connections.value[0]?.id ?? null;
    try {
      const saved = sessionStorage.getItem("smartlms_pref_sdo_connection_id");
      if (saved && connections.value.some((c) => c.id === saved)) debugConnId.value = saved;
    } catch {
      /* ignore */
    }
  } catch {
    connections.value = [];
  }
}

async function promote(importId: string) {
  promotingId.value = importId;
  errorMsg.value = "";
  try {
    const r = await promoteRobinImport(importId);
    lastCatalogSlug.value = r.slug || null;
    successMsg.value = `Сценарий «${r.slug}» в каталоге. Откройте: ${r.scenario_url}`;
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : "Не удалось опубликовать";
    lastCatalogSlug.value = null;
  } finally {
    promotingId.value = null;
  }
}

async function openDebug(row: RobinImportListItem) {
  debugStreamAbort?.abort();
  debugStreamAbort = null;
  resetDebugRunState();
  debugRow.value = row;
  debugImportDetail.value = null;
  debugOpen.value = true;
  try {
    debugImportDetail.value = await getRobinImport(row.import_id);
  } catch {
    /* детали импорта не критичны для открытия диалога */
  }
}

async function startDebugRun() {
  const row = debugRow.value;
  const cid = debugConnId.value;
  if (!row?.slug || !cid || !row.import_id) return;
  debugStreamAbort?.abort();
  debugStreamAbort = new AbortController();
  resetDebugRunState();
  debugStarting.value = true;
  errorMsg.value = "";
  try {
    debugPhase.value = "starting";
    debugProgressMsg.value = "Публикация в каталог…";
    pushDebugTimeline("Публикация сценария в каталог…");
    await promoteRobinImport(row.import_id);

    debugProgressMsg.value = "Постановка в очередь Celery…";
    pushDebugTimeline("Сценарий опубликован. Ставим задачу в очередь Celery…");
    const r = await apiFetch<{ task_id: string; scenario_run_id: string | null }>(
      `/api/scenarios/${encodeURIComponent(row.slug)}/start`,
      {
        method: "POST",
        json: {
          sdo_connection_id: cid,
          kwargs: {},
          dry_run: debugDryRun.value,
          debug_screenshots: debugScreenshots.value,
          execution_mode: debugExecutionMode.value,
        },
      },
    );
    debugResult.value = r;
    debugPhase.value = "streaming";
    debugProgressMsg.value = "Выполнение…";
    debugProgressPct.value = 0;
    pushDebugTimeline("Задача поставлена в очередь. Начинаем выполнение…");

    await openAuthorizedEventStream(
      `/api/tasks/${encodeURIComponent(r.task_id)}/stream`,
      (data) => {
        try {
          const j = JSON.parse(data) as {
            pct?: number;
            message?: string;
            done?: boolean;
            error?: string;
            result?: Record<string, unknown>;
          };
          if (j.error) {
            debugStreamError.value = j.error;
            debugPhase.value = "error";
            debugProgressMsg.value = j.error;
            pushDebugTimeline(`Ошибка: ${j.error}`);
            return;
          }
          if (typeof j.pct === "number") debugProgressPct.value = j.pct;
          if (j.message) {
            debugProgressMsg.value = j.message;
            pushDebugTimeline(j.message);
          }
          if (j.done) {
            if (j.result && typeof j.result === "object") {
              debugFinalResult.value = j.result;
              const msg = typeof j.result.message === "string" ? j.result.message : "";
              if (msg) pushDebugTimeline(`Итог: ${msg}`);
            }
            if (!debugStreamError.value) {
              debugPhase.value = "done";
              pushDebugTimeline("Выполнение завершено.");
            }
          }
        } catch {
          /* ignore malformed chunk */
        }
      },
      debugStreamAbort.signal,
    );

    if (debugPhase.value === "streaming" && !debugStreamError.value) {
      debugPhase.value = "done";
    }
    if (debugPhase.value === "done") {
      successMsg.value = `Сценарий «${row.slug}»: выполнение завершено.`;
    }
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Ошибка запуска";
    errorMsg.value = msg;
    debugStreamError.value = msg;
    debugPhase.value = "error";
  } finally {
    debugStarting.value = false;
    debugStreamAbort = null;
  }
}

onMounted(() => {
  void loadHistory();
  void loadConnections();
});

onUnmounted(() => {
  debugStreamAbort?.abort();
});
</script>

<style scoped>
.slms-json-pre {
  max-height: 320px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: ui-monospace, monospace;
  font-size: 0.8rem;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(var(--v-theme-surface-variant), 0.35);
}

/* История: полная ширина контента, без обрезки карточки справа */
.robin-history-card {
  min-width: 0;
}

.robin-history-table-wrap {
  width: 100%;
  min-width: 0;
  padding: 0 16px 16px;
}

.robin-import-table {
  width: 100%;
}

.robin-import-table :deep(table) {
  table-layout: fixed;
}

.robin-file-cell {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

.robin-credential-list {
  font-family: ui-monospace, monospace;
  font-size: 0.78rem;
  word-break: break-all;
}
</style>
