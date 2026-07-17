<template>
  <SlmsAppLayout title="Рекордер сценариев" @logout="logout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader title="Рекордер (Playwright)">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Сервер запускает Chromium и записывает клики и ввод в целевую страницу. Режимы «Только анализ» и «Авто-скрипт»
          не открывают браузер при старте. После остановки сценарий можно сохранить в каталог.
        </p>
      </SlmsPageHeader>

      <v-row>
        <v-col cols="12" lg="7">
          <SlmsCard rounded="lg" class="mb-4">
            <v-card-title class="text-body-1 font-weight-medium pa-4">Сессия</v-card-title>
            <v-card-text>
              <v-text-field
                v-model="targetUrl"
                label="Целевой URL"
                variant="outlined"
                density="compact"
                hide-details="auto"
                class="mb-3"
                :disabled="!!sessionId && session?.status === 'recording'"
              />
              <v-select
                v-model="mode"
                :items="modeItems"
                label="Режим"
                variant="outlined"
                density="compact"
                hide-details="auto"
                class="mb-2"
                :disabled="!!sessionId && session?.status === 'recording'"
              />
              <v-checkbox
                v-model="headed"
                hide-details
                density="compact"
                label="Показать окно Chromium на сервере (headed; нужен DISPLAY / Xvfb)"
                class="mb-2"
                :disabled="!!sessionId && session?.status === 'recording'"
              />
              <v-checkbox v-model="verifyTls" hide-details density="compact" label="Проверять TLS (verify)" class="mb-3" />
              <v-alert
                v-if="headed"
                type="info"
                density="compact"
                variant="tonal"
                class="text-body-2 mb-3"
              >
                <strong>Headed</strong>: окно Chromium рисуется на сервере API. В Docker используйте воркер
                <span class="font-mono text-caption">worker-browser</span> (образ
                <span class="font-mono text-caption">Dockerfile.playwright</span>), виртуальный дисплей
                <span class="font-mono text-caption">HEADED_DISPLAY=:99</span> и Xvfb; при необходимости VNC на порту
                5900. На Linux без контейнера задайте <span class="font-mono text-caption">DISPLAY</span>. На Windows без
                WSL headed на сервере может быть недоступен — снимите флажок или запускайте API в WSL/Docker.
              </v-alert>
              <div class="d-flex flex-wrap gap-2 align-center">
                <v-btn
                  color="primary"
                  :loading="loading"
                  :disabled="!targetUrl.trim() || (session?.status === 'recording')"
                  @click="onStart"
                >
                  Начать сессию
                </v-btn>
                <v-btn
                  color="primary"
                  variant="tonal"
                  :disabled="!sessionId || session?.status !== 'recording'"
                  :loading="analyzing"
                  @click="onAnalyze"
                >
                  Анализ страницы
                </v-btn>
                <v-btn
                  color="secondary"
                  variant="tonal"
                  :disabled="!sessionId || session?.status !== 'recording'"
                  :loading="shotLoading"
                  @click="onScreenshot"
                >
                  Скриншот
                </v-btn>
                <v-btn
                  color="error"
                  variant="tonal"
                  :disabled="!sessionId || session?.status !== 'recording'"
                  :loading="loading"
                  @click="onStop"
                >
                  Остановить
                </v-btn>
                <v-chip v-if="sessionId" size="small" variant="tonal" color="primary">
                  {{ session?.status ?? "—" }}
                </v-chip>
              </div>
              <v-alert
                v-if="sessionId && session?.status === 'recording'"
                type="info"
                density="compact"
                variant="tonal"
                class="mt-3 text-body-2"
              >
                Когда закончите — нажмите <strong>Остановить</strong>, затем откроется мастер публикации.
              </v-alert>
              <p v-if="sessionId" class="text-caption mt-3 mb-0">
                <strong>session_id:</strong> {{ sessionId }}
              </p>
              <v-alert
                v-if="streamError"
                type="warning"
                density="compact"
                variant="tonal"
                class="mt-3 text-body-2"
              >
                SSE: {{ streamError }}
              </v-alert>
              <v-alert
                v-if="session?.error_message"
                type="error"
                density="compact"
                variant="tonal"
                class="mt-3 text-body-2"
              >
                {{ session?.error_message }}
              </v-alert>
            </v-card-text>
          </SlmsCard>

          <SlmsCard v-if="sessionId" rounded="lg" class="mb-4">
            <v-card-title class="text-body-1 font-weight-medium pa-4">Живая запись</v-card-title>
            <v-card-text>
              <p class="text-body-2 text-medium-emphasis mb-2">
                Шагов: {{ stepsList.length }}
                <span v-if="lastTick?.steps !== undefined" class="ml-2">(SSE: {{ lastTick.steps }})</span>
              </p>
              <v-list v-if="stepsList.length" density="compact" class="rec-step-list border rounded">
                <v-list-item v-for="(st, idx) in stepsList" :key="idx" class="border-b">
                  <v-list-item-title class="text-body-2">
                    {{ idx + 1 }}. {{ st.action_description || "Шаг" }}
                    <v-chip v-if="st.kind" size="x-small" class="ml-1" variant="plain">{{ st.kind }}</v-chip>
                  </v-list-item-title>
                  <v-list-item-subtitle class="font-mono text-caption text-wrap mt-1">
                    {{ (st.playwright_code || "").slice(0, 200) }}{{ (st.playwright_code || "").length > 200 ? "…" : "" }}
                  </v-list-item-subtitle>
                  <template #append>
                    <v-btn
                      v-if="session?.status === 'recording'"
                      icon="mdi-delete-outline"
                      size="small"
                      variant="text"
                      :loading="removingIdx === idx"
                      @click="removeStep(idx)"
                    />
                  </template>
                </v-list-item>
              </v-list>
              <p v-else class="text-body-2 text-medium-emphasis">Пока нет шагов — выполните действия в браузере на сервере или добавьте вручную.</p>

              <v-divider class="my-4" />
              <div class="text-subtitle-2 mb-2">Добавить шаг вручную</div>
              <v-text-field
                v-model="manualDesc"
                label="Описание"
                variant="outlined"
                density="compact"
                hide-details="auto"
                class="mb-2"
                :disabled="session?.status !== 'recording'"
              />
              <v-textarea
                v-model="manualCode"
                label="Код Playwright"
                variant="outlined"
                rows="3"
                class="font-mono text-caption"
                :disabled="session?.status !== 'recording'"
              />
              <div class="d-flex flex-wrap gap-2 mt-2">
                <v-btn
                  color="primary"
                  variant="tonal"
                  size="small"
                  :disabled="session?.status !== 'recording'"
                  :loading="loading"
                  @click="onAddManual"
                >
                  Добавить шаг
                </v-btn>
                <v-btn
                  color="secondary"
                  variant="tonal"
                  size="small"
                  :disabled="!sessionId || !manualCode.trim() || session?.status !== 'recording'"
                  @click="onExecuteManual"
                >
                  Выполнить в браузере
                </v-btn>
                <v-btn
                  color="deep-purple"
                  variant="tonal"
                  size="small"
                  :disabled="!sessionId || !stepsList.length || loading"
                  :loading="loading"
                  @click="onAutoRun"
                >
                  Авто-запуск шагов
                </v-btn>
              </div>
              <v-alert
                v-if="autoRunSummary"
                type="info"
                density="compact"
                variant="tonal"
                class="mt-3 text-body-2"
                closable
                @click:close="autoRunSummary = ''"
              >
                {{ autoRunSummary }}
              </v-alert>
            </v-card-text>
          </SlmsCard>
        </v-col>

        <v-col cols="12" lg="5">
          <SlmsCard v-if="showPostRecordWizard" rounded="lg" class="mb-4">
            <v-card-title class="text-body-1 font-weight-medium pa-4">Мастер после записи</v-card-title>
            <v-card-text>
              <div class="d-flex flex-wrap gap-1 justify-center mb-4">
                <v-btn
                  v-for="n in 4"
                  :key="n"
                  size="small"
                  :variant="wizardStep === n ? 'flat' : 'text'"
                  :color="wizardStep === n ? 'primary' : 'default'"
                  @click="wizardStep = n"
                >
                  {{ n }}. {{ wizardStepTitles[n - 1] }}
                </v-btn>
              </div>
              <v-window v-model="wizardStep">
                <v-window-item :value="1">
                  <p class="text-body-2 mb-2">
                    Просмотрите список шагов и сгенерированный код Python в колонке справа (или ниже на узком экране).
                  </p>
                  <v-alert
                    v-if="!stepsList.length"
                    type="warning"
                    density="compact"
                    variant="tonal"
                    class="text-body-2"
                  >
                    Шагов пока нет — выполните действия в браузере или добавьте шаги вручную до сохранения.
                  </v-alert>
                  <div v-if="sessionId && generatedCode" class="mt-3">
                    <RouterLink
                      class="text-body-2 font-weight-medium text-primary text-decoration-none"
                      :to="{ name: 'scenario-builder', query: { recorderSession: sessionId } }"
                    >
                      Открыть в конструкторе сценариев →
                    </RouterLink>
                    <p class="text-caption text-medium-emphasis mt-1 mb-0">
                      В конструктор подставится сгенерированный Python; можно доработать описание, параметры и граф.
                    </p>
                  </div>
                </v-window-item>
                <v-window-item :value="2">
                  <p class="text-body-2 mb-3">
                    Запустите проигрывание записанных шагов в браузере сессии, чтобы проверить селекторы (необязательно).
                  </p>
                  <v-btn
                    color="deep-purple"
                    variant="tonal"
                    :disabled="!sessionId || !stepsList.length || loading"
                    :loading="loading"
                    @click="onAutoRun"
                  >
                    Авто-запуск шагов
                  </v-btn>
                  <v-alert
                    v-if="autoRunSummary"
                    type="info"
                    density="compact"
                    variant="tonal"
                    class="mt-3 text-body-2"
                    closable
                    @click:close="autoRunSummary = ''"
                  >
                    {{ autoRunSummary }}
                  </v-alert>
                </v-window-item>
                <v-window-item :value="3">
                  <p class="text-body-2 mb-2">Укажите slug и заголовок сценария в каталоге и сохраните.</p>
                  <v-text-field
                    v-model="saveSlug"
                    label="Slug"
                    variant="outlined"
                    density="compact"
                    hide-details="auto"
                    class="mb-2"
                    :disabled="isScenarioSaved"
                  />
                  <v-text-field
                    v-model="saveTitle"
                    label="Заголовок"
                    variant="outlined"
                    density="compact"
                    hide-details="auto"
                    class="mb-2"
                    :disabled="isScenarioSaved"
                  />
                  <v-btn
                    color="success"
                    variant="tonal"
                    :loading="saving"
                    :disabled="saving || isScenarioSaved"
                    @click="onSaveScenario"
                  >
                    Сохранить
                  </v-btn>
                  <p v-if="saveResult" class="text-body-2 mt-2 mb-0">
                    Сохранено: <strong>{{ saveResult.slug }}</strong> ({{ saveResult.scenario_id }})
                  </p>
                  <p v-else-if="session?.saved_scenario_id" class="text-body-2 mt-2 mb-0">
                    Сценарий уже привязан к сессии (id: {{ session.saved_scenario_id }}).
                  </p>
                </v-window-item>
                <v-window-item :value="4">
                  <p class="text-body-2 mb-3">
                    Сценарий в каталоге. Откройте страницу запуска или скопируйте slug.
                  </p>
                  <div v-if="scenarioSlugForRun" class="d-flex flex-column gap-2">
                    <RouterLink
                      class="text-body-1 font-weight-medium text-primary text-decoration-none"
                      :to="{ name: 'scenario-run', params: { slug: scenarioSlugForRun } }"
                    >
                      Открыть запуск сценария →
                    </RouterLink>
                    <v-text-field
                      :model-value="scenarioSlugForRun"
                      label="Slug для копирования"
                      variant="outlined"
                      density="compact"
                      hide-details="auto"
                      readonly
                      append-inner-icon="mdi-content-copy"
                      @click:append-inner="copyScenarioSlug"
                    />
                  </div>
                  <v-alert v-else type="info" density="compact" variant="tonal" class="text-body-2">
                    <template v-if="session?.saved_scenario_id">
                      Slug не найден для ссылки. Сценарий в каталоге:
                      <code class="text-caption">{{ session.saved_scenario_id }}</code>
                      — откройте раздел «Сценарии» и найдите запись по slug или дате.
                    </template>
                    <template v-else>
                      Slug недоступен — сначала сохраните сценарий на шаге «Каталог».
                    </template>
                  </v-alert>
                </v-window-item>
              </v-window>
              <div class="d-flex flex-wrap justify-space-between gap-2 mt-4">
                <v-btn variant="text" size="small" :disabled="wizardStep <= 1" @click="wizardStep--"> Назад </v-btn>
                <v-btn variant="text" size="small" color="primary" :disabled="wizardStep >= 4" @click="wizardStep++">
                  Далее
                </v-btn>
              </div>
            </v-card-text>
          </SlmsCard>

          <SlmsCard v-if="lastShot" rounded="lg" class="mb-4">
            <v-card-title class="text-body-1 font-weight-medium pa-4">Последний скриншот</v-card-title>
            <v-card-text>
              <img :src="lastShot" alt="screenshot" class="rec-screenshot-img">
            </v-card-text>
          </SlmsCard>

          <SlmsCard v-if="pageAnalysisJson" rounded="lg" class="mb-4">
            <v-card-title class="text-body-1 font-weight-medium pa-4">Анализ страницы</v-card-title>
            <v-card-text>
              <pre class="text-caption font-mono overflow-auto slms-json-pre">{{ pageAnalysisJson }}</pre>
            </v-card-text>
          </SlmsCard>

          <SlmsCard v-if="generatedCode" rounded="lg" class="mb-4">
            <v-card-title class="text-body-1 font-weight-medium pa-4 d-flex align-center flex-wrap ga-2">
              <span>Сгенерированный Python</span>
              <v-btn size="small" variant="tonal" @click="copyCode">Копировать</v-btn>
              <v-btn size="small" variant="tonal" @click="downloadGeneratedPy">Скачать .py</v-btn>
            </v-card-title>
            <v-card-text>
              <v-textarea :model-value="generatedCode" auto-grow rows="14" variant="outlined" readonly class="font-mono text-caption" />
            </v-card-text>
          </SlmsCard>
        </v-col>
      </v-row>

      <v-row>
        <v-col cols="12">
          <SlmsCard rounded="lg">
            <v-card-title class="text-body-1 font-weight-medium pa-4 d-flex align-center flex-wrap ga-2">
              <span>История сессий</span>
              <v-btn size="small" variant="text" :loading="historyLoading" @click="loadHistory">Обновить</v-btn>
            </v-card-title>
            <v-card-text class="pa-0 pt-2">
              <v-data-table
                :headers="historyHeaders"
                :items="history"
                :loading="historyLoading"
                density="compact"
                class="slms-data-table elevation-0"
                :items-per-page="15"
              >
                <template #[`item.session_id`]="{ item }">
                  <code class="text-caption">{{ item.session_id.slice(0, 8) }}…</code>
                </template>
                <template #[`item.started_at`]="{ item }">
                  {{ formatShort(item.started_at) }}
                </template>
                <template #[`item.actions`]="{ item }">
                  <div class="d-flex flex-wrap gap-1 justify-end">
                    <v-btn size="small" variant="tonal" @click="openSessionRow(item)">Открыть</v-btn>
                    <v-btn
                      size="small"
                      variant="text"
                      color="error"
                      :loading="deletingId === item.session_id"
                      @click="deleteRow(item)"
                    >
                      Удалить
                    </v-btn>
                  </div>
                </template>
              </v-data-table>
            </v-card-text>
          </SlmsCard>
        </v-col>
      </v-row>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import {
  analyzeSessionUrl,
  deleteRecorderSession,
  executeRecorderStep,
  getRecorderBuilderDraft,
  listRecorderSessions,
  removeRecorderStep,
  saveRecorderAsScenario,
  type RecorderSessionListItem,
} from "@/api/recorder";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";
import { useRecorderSession } from "@/composables/useRecorderSession";

const { logout } = useLogout();
const rec = useRecorderSession();
const { session, sessionId, loading, streamError, lastTick } = rec;

const targetUrl = ref("https://example.com/");
const mode = ref("both");
const headed = ref(true);
const verifyTls = ref(true);
const manualDesc = ref("");
const manualCode = ref("await page.getByRole('button', { name: 'OK' }).click();");
const saveSlug = ref("");
const saveTitle = ref("");
const saveResult = ref<{ scenario_id: string; slug: string } | null>(null);
const lastShot = ref("");
const analyzing = ref(false);
const shotLoading = ref(false);
const saving = ref(false);
const removingIdx = ref<number | null>(null);
const history = ref<RecorderSessionListItem[]>([]);
const historyLoading = ref(false);
const deletingId = ref<string | null>(null);
const autoRunSummary = ref("");
const wizardStep = ref(1);
/** Одна попытка подставить slug/title из GET builder-draft на сессию. */
const draftPrefillAttemptedFor = ref<string | null>(null);

const wizardStepTitles = ["Проверка", "Браузер", "Каталог", "Готово"];

const modeItems = [
  { title: "Запись и анализ (браузер + DOM)", value: "both" },
  { title: "Только запись", value: "record" },
  { title: "Только анализ (без браузера)", value: "analyze" },
  { title: "Авто-скрипт (без браузера при старте)", value: "autorun" },
];

const stepsList = computed(() => session.value?.recorded_steps ?? []);
const isScenarioSaved = computed(
  () =>
    !!saveResult.value ||
    !!session.value?.saved_scenario_id ||
    session.value?.status === "saved",
);
const showPostRecordWizard = computed(() => {
  const s = session.value;
  return !!sessionId.value && !!s && ["stopped", "saved", "error"].includes(s.status);
});
const scenarioSlugForRun = computed(() => {
  const fromSave = saveResult.value?.slug?.trim();
  if (fromSave) return fromSave;
  const fromSession = session.value?.saved_scenario_slug?.trim();
  if (fromSession) return fromSession;
  if (isScenarioSaved.value) return saveSlug.value.trim();
  return "";
});
const generatedCode = computed(() => session.value?.generated_code ?? "");
const pageAnalysisJson = computed(() => {
  const a = session.value?.page_analysis;
  if (!a) return "";
  try {
    return JSON.stringify(a, null, 2);
  } catch {
    return "";
  }
});

const historyHeaders = [
  { title: "Сессия", key: "session_id", width: "12%" },
  { title: "URL", key: "target_url", width: "28%" },
  { title: "Режим", key: "mode", width: "10%" },
  { title: "Статус", key: "status", width: "10%" },
  { title: "Шаги", key: "total_steps", width: "8%" },
  { title: "Дата", key: "started_at", width: "14%" },
  { title: "Действия", key: "actions", sortable: false, width: "18%", align: "end" as const },
];

watch(sessionId, (newId, oldId) => {
  wizardStep.value = 1;
  if (newId !== oldId) {
    draftPrefillAttemptedFor.value = null;
  }
  if (oldId && newId !== oldId) {
    saveResult.value = null;
  }
});

watch(
  () =>
    [
      sessionId.value,
      saveResult.value,
      session.value?.saved_scenario_id,
      session.value?.status,
    ] as const,
  () => {
    if (!sessionId.value || !session.value) return;
    const saved =
      !!saveResult.value ||
      !!session.value.saved_scenario_id ||
      session.value.status === "saved";
    if (saved) wizardStep.value = 4;
  },
);

/** Подставить slug/title из черновика конструктора после остановки записи (v0.7). */
watch(
  () =>
    [sessionId.value, session.value?.status, session.value?.generated_code] as const,
  async ([sid, st, code]) => {
    if (!sid || !st || !code || typeof code !== "string" || !code.trim()) return;
    if (!["stopped", "saved", "error"].includes(st)) return;
    if (draftPrefillAttemptedFor.value === sid) return;
    if (saveSlug.value.trim() && saveTitle.value.trim()) return;
    try {
      const d = await getRecorderBuilderDraft(sid);
      if (!saveSlug.value.trim()) saveSlug.value = d.suggested_slug;
      if (!saveTitle.value.trim()) saveTitle.value = d.title;
      draftPrefillAttemptedFor.value = sid;
    } catch {
      /* код ещё не готов — повтор при следующем обновлении generated_code */
    }
  },
);

async function onStart() {
  saveResult.value = null;
  saveSlug.value = "";
  saveTitle.value = "";
  lastShot.value = "";
  await rec.start(targetUrl.value, mode.value, headed.value, verifyTls.value);
}

async function onStop() {
  saveResult.value = null;
  wizardStep.value = 1;
  await rec.stop();
  await loadHistory();
}

async function onAnalyze() {
  if (!sessionId.value) return;
  analyzing.value = true;
  try {
    await analyzeSessionUrl(sessionId.value, undefined, verifyTls.value);
    await rec.refresh();
  } finally {
    analyzing.value = false;
  }
}

async function onScreenshot() {
  if (!sessionId.value) return;
  shotLoading.value = true;
  try {
    const r = await rec.screenshot();
    if (r?.image) lastShot.value = r.image;
  } finally {
    shotLoading.value = false;
  }
}

async function onAddManual() {
  await rec.addManualStep(manualDesc.value, manualCode.value);
  manualDesc.value = "";
}

async function onExecuteManual() {
  if (!sessionId.value || !manualCode.value.trim()) return;
  await executeRecorderStep(sessionId.value, manualCode.value.trim());
}

async function onAutoRun() {
  autoRunSummary.value = "";
  const r = await rec.autoRun(false);
  await loadHistory();
  if (r) {
    const failed = r.results.filter((x) => !x.ok);
    if (failed.length) {
      autoRunSummary.value = `Проигрывание остановлено на шаге ${failed[0].step_index + 1}: ${failed[0].error || "ошибка"}`;
    } else {
      autoRunSummary.value = `Проиграно шагов: ${r.steps_played} из ${r.steps_total}. Скриншоты сохранены в сессии.`;
    }
  }
}

async function removeStep(idx: number) {
  if (!sessionId.value) return;
  removingIdx.value = idx;
  try {
    await removeRecorderStep(sessionId.value, idx);
    await rec.refresh();
  } finally {
    removingIdx.value = null;
  }
}

async function onSaveScenario() {
  if (!sessionId.value) return;
  saving.value = true;
  try {
    const r = await saveRecorderAsScenario(sessionId.value, saveSlug.value, saveTitle.value);
    saveResult.value = { scenario_id: r.scenario_id, slug: r.slug };
    await rec.refresh();
    await loadHistory();
  } finally {
    saving.value = false;
  }
}

function copyCode() {
  if (!generatedCode.value) return;
  void navigator.clipboard.writeText(generatedCode.value);
}

function downloadGeneratedPy() {
  const code = generatedCode.value;
  if (!code?.trim()) return;
  const base =
    scenarioSlugForRun.value ||
    saveSlug.value.trim() ||
    sessionId.value ||
    "recorder";
  const safe = base.replace(/[^a-z0-9-_]/gi, "_").replace(/_+/g, "_").slice(0, 80);
  const blob = new Blob([code], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${safe || "recorder"}.py`;
  a.click();
  URL.revokeObjectURL(url);
}

function copyScenarioSlug() {
  const s = scenarioSlugForRun.value;
  if (!s) return;
  void navigator.clipboard.writeText(s);
}

async function loadHistory() {
  historyLoading.value = true;
  try {
    history.value = await listRecorderSessions(100, 0);
  } catch {
    history.value = [];
  } finally {
    historyLoading.value = false;
  }
}

async function openSessionRow(item: RecorderSessionListItem) {
  rec.sessionId.value = item.session_id;
  await rec.refresh();
  const s = rec.session.value;
  if (s?.target_url) targetUrl.value = s.target_url;
  mode.value = item.mode;
  if (s?.saved_scenario_id && s.saved_scenario_slug) {
    saveSlug.value = s.saved_scenario_slug;
    saveTitle.value = (s.saved_scenario_title ?? "").trim();
    saveResult.value = { scenario_id: s.saved_scenario_id, slug: s.saved_scenario_slug };
  } else {
    saveResult.value = null;
    saveSlug.value = "";
    saveTitle.value = "";
  }
}

async function deleteRow(item: RecorderSessionListItem) {
  if (!confirm(`Удалить сессию ${item.session_id.slice(0, 8)}…?`)) return;
  deletingId.value = item.session_id;
  try {
    await deleteRecorderSession(item.session_id);
    if (rec.sessionId.value === item.session_id) rec.reset();
    await loadHistory();
  } finally {
    deletingId.value = null;
  }
}

function formatShort(iso: string | null): string {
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

onMounted(() => {
  void loadHistory();
});
</script>

<style scoped>
.rec-step-list {
  max-height: 360px;
  overflow-y: auto;
}
.rec-screenshot-img {
  max-width: 100%;
  border-radius: 8px;
  border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}
.slms-json-pre {
  max-height: 240px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: ui-monospace, monospace;
  font-size: 0.78rem;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(var(--v-theme-surface-variant), 0.35);
}
</style>
