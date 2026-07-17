<template>
  <v-navigation-drawer
    :model-value="show"
    location="right"
    width="400"
    temporary
    class="scenario-debug-drawer border-s"
    @update:model-value="emit('update:show', $event)"
  >
    <div class="d-flex flex-column h-100">
      <div class="d-flex align-center px-2 py-1 border-b">
        <v-icon class="mr-2" color="primary" size="small">mdi-bug-outline</v-icon>
        <span class="text-body-2 font-weight-medium">Отладка</span>
        <v-spacer />
        <v-btn icon size="x-small" variant="text" @click="emit('update:show', false)">
          <v-icon size="small">mdi-close</v-icon>
        </v-btn>
      </div>

      <v-tabs v-model="tab" density="compact" grow>
        <v-tab value="params" class="text-caption">
          Параметры
        </v-tab>
        <v-tab value="progress" class="text-caption">
          Прогресс
        </v-tab>
        <v-tab value="result" class="text-caption">
          Результат
        </v-tab>
      </v-tabs>

      <v-window v-model="tab" class="flex-grow-1 overflow-hidden" style="min-height: 0">
        <v-window-item value="params" class="h-100">
          <div class="pa-2 d-flex flex-column gap-2 h-100 overflow-y-auto">
            <v-alert
              v-if="hasBrowserSteps"
              type="info"
              density="compact"
              variant="tonal"
              class="text-caption"
            >
              Браузерные шаги — Celery + Playwright (очередь browser_headless). Первый запуск Chromium может занять ~1 мин.
            </v-alert>
            <v-alert
              v-if="playwrightHint"
              type="warning"
              density="compact"
              variant="tonal"
              class="text-caption"
            >
              {{ playwrightHint }}
            </v-alert>
            <v-select
              v-if="needsSdoUi"
              v-model="sdoConnectionId"
              :items="connections"
              item-title="name"
              item-value="id"
              label="Подключение СДО"
              density="compact"
              variant="outlined"
              hide-details
            />

            <v-expansion-panels variant="accordion" class="debug-expansion">
              <v-expansion-panel>
                <v-expansion-panel-title class="text-caption py-2">
                  Расширенные параметры
                </v-expansion-panel-title>
                <v-expansion-panel-text class="pa-0 pt-1">
                  <v-select
                    v-model="executionMode"
                    :items="executionModeItems"
                    label="Режим браузера"
                    density="compact"
                    variant="outlined"
                    hide-details
                    class="mb-2"
                  />
                  <v-switch
                    v-model="dryRun"
                    label="Dry-run (без Chromium)"
                    color="primary"
                    density="compact"
                    hide-details
                    class="mb-1"
                  />
                  <v-switch
                    v-model="debugScreenshots"
                    label="Скриншоты после шагов"
                    color="primary"
                    density="compact"
                    hide-details
                    class="mb-2"
                  />
                  <v-text-field
                    v-model.number="navigationTimeoutMs"
                    type="number"
                    label="Таймаут навигации (мс)"
                    hint="По умолчанию на сервере 120000. Увеличьте при net::ERR_TIMED_OUT."
                    persistent-hint
                    density="compact"
                    variant="outlined"
                    min="5000"
                    max="3600000"
                    hide-details="auto"
                    clearable
                  />
                </v-expansion-panel-text>
              </v-expansion-panel>
            </v-expansion-panels>

            <v-textarea
              v-model="kwargsText"
              label="kwargs (JSON)"
              variant="outlined"
              density="compact"
              rows="6"
              hide-details
              class="font-mono text-caption"
            />
            <div class="d-flex flex-wrap gap-1 mb-2">
              <v-btn
                size="x-small"
                variant="tonal"
                prepend-icon="mdi-account-key"
                @click="insertAuthKwargsTemplate"
              >
                Шаблон: логин / пароль / URL
              </v-btn>
            </div>
            <div class="d-flex gap-1 flex-wrap">
              <v-btn
                color="primary"
                size="small"
                prepend-icon="mdi-play"
                :loading="running"
                :disabled="running"
                @click="onRun"
              >
                Запустить
              </v-btn>
              <v-btn
                color="error"
                variant="tonal"
                size="small"
                prepend-icon="mdi-stop"
                :disabled="!running || !activeTaskId"
                @click="onAbort"
              >
                Прервать
              </v-btn>
            </div>
          </div>
        </v-window-item>

        <v-window-item value="progress" class="h-100 d-flex flex-column">
          <div class="pa-2 flex-shrink-0">
            <v-progress-linear :model-value="progressPct" height="6" rounded color="primary" />
            <p class="text-caption text-medium-emphasis mt-1 mb-0">
              {{ progressMsg || "—" }}
            </p>
            <div class="d-flex flex-column gap-2 mt-2">
              <v-btn block size="small" variant="tonal" prepend-icon="mdi-content-copy" @click="copyLog">
                Копировать лог
              </v-btn>
              <v-btn
                block
                size="small"
                variant="tonal"
                prepend-icon="mdi-book-open-variant"
                :disabled="!lastScenarioSlug"
                @click="openRunInJournal"
              >
                Журнал
              </v-btn>
            </div>
          </div>
          <div
            ref="logScrollRef"
            class="debug-log flex-grow-1 mx-2 mb-2 pa-2 rounded border overflow-y-auto font-mono text-caption"
          >
            <div v-for="(line, i) in logLines" :key="i" class="debug-log-line">
              {{ line }}
            </div>
            <div v-if="!logLines.length" class="text-medium-emphasis">
              Нет событий. Запустите сценарий на вкладке «Параметры».
            </div>
          </div>
        </v-window-item>

        <v-window-item value="result" class="result-tab h-100 d-flex flex-column overflow-hidden">
          <div class="result-tab-scroll flex-grow-1 overflow-y-auto pa-2">
            <v-alert
              v-if="lastResult && lastResult.ok === false && diagnosticHint"
              :type="diagnosticSeverity"
              density="compact"
              variant="tonal"
              class="text-caption mb-2"
              border="start"
            >
              <div class="font-weight-medium mb-1">{{ diagnosticTitle }}</div>
              {{ diagnosticHint }}
            </v-alert>
            <ScenarioRunJournalPanel slug="builder-debug" :result="lastResult" />
            <v-alert v-if="!lastResult" type="info" density="compact" variant="tonal" class="text-caption">
              Результат появится после завершения запуска.
            </v-alert>
          </div>
          <div
            v-if="lastResult"
            class="debug-result-actions flex-shrink-0 pa-2 pt-3 border-t d-flex flex-column gap-2"
          >
            <v-btn
              block
              size="small"
              variant="tonal"
              prepend-icon="mdi-content-copy"
              @click="copyResultJson"
            >
              Копировать JSON
            </v-btn>
            <v-btn
              block
              size="small"
              variant="tonal"
              prepend-icon="mdi-book-open-variant"
              :disabled="!lastScenarioSlug"
              @click="openRunInJournal"
            >
              Открыть журнал
            </v-btn>
            <v-btn
              block
              size="small"
              color="primary"
              variant="flat"
              prepend-icon="mdi-refresh"
              :disabled="running"
              @click="onRun"
            >
              Повторить запуск
            </v-btn>
          </div>
        </v-window-item>
      </v-window>
    </div>
  </v-navigation-drawer>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import ScenarioRunJournalPanel from "@/components/scenarios/ScenarioRunJournalPanel.vue";
import { getAuthKwargsTemplateJson } from "@/constants/scenarioVariablePresets";
import { builderDebugRun } from "@/api/builder";
import { apiFetch, openAuthorizedEventStream } from "@/api/client";

type Conn = { id: string; name: string; is_default?: boolean };

const props = defineProps<{
  show: boolean;
  definitionJson: Record<string, unknown>;
  title: string;
  scenarioType: "api" | "browser" | "hybrid";
}>();

const emit = defineEmits<{
  "update:show": [boolean];
  "debug-status": [{ ok: boolean | null }];
}>();

const router = useRouter();

const tab = ref<"params" | "progress" | "result">("params");
const kwargsText = ref("{}");
const connections = ref<Conn[]>([]);
const sdoConnectionId = ref<string | null>(null);

const executionMode = ref<"headless" | "headed" | "auto">("auto");
const executionModeItems = [
  { title: "auto (как на сервере)", value: "auto" },
  { title: "headless", value: "headless" },
  { title: "headed (окно)", value: "headed" },
];
const dryRun = ref(false);
const debugScreenshots = ref(false);
const navigationTimeoutMs = ref<number | null>(null);

const running = ref(false);
const activeTaskId = ref<string | null>(null);
const progressPct = ref(0);
const progressMsg = ref("");
const logLines = ref<string[]>([]);
const lastResult = ref<Record<string, unknown> | null>(null);
const lastScenarioSlug = ref<string | null>(null);
const lastErrorKind = ref<string | null>(null);
const logScrollRef = ref<HTMLElement | null>(null);
const playwrightHint = ref("");

let streamAbort: AbortController | null = null;

const hasBrowserSteps = computed(() => {
  const nodes = props.definitionJson?.nodes;
  if (!Array.isArray(nodes)) return false;
  return nodes.some((n: { data?: { stepType?: string } }) => {
    const st = String(n?.data?.stepType ?? "");
    return st.startsWith("browser.") || st === "ai.browser_agent";
  });
});

const needsSdoUi = computed(() => props.scenarioType === "browser" || props.scenarioType === "hybrid");

const diagnosticTitle = computed(() => {
  const k = lastErrorKind.value || inferKindFromMessage(String(lastResult.value?.message ?? ""));
  if (k === "network_timeout") return "Сеть / таймаут страницы";
  if (k === "timeout") return "Таймаут Playwright";
  if (k === "selector_not_found" || k === "selector_ambiguous") return "Селектор";
  if (k === "http_forbidden" || k === "http_unauthorized") return "Доступ (HTTP)";
  if (k === "http_not_found") return "Страница не найдена";
  return "Ошибка выполнения";
});

const diagnosticSeverity = computed(() => {
  const k = lastErrorKind.value || inferKindFromMessage(String(lastResult.value?.message ?? ""));
  if (k === "unknown") return "info";
  return "warning";
});

const diagnosticHint = computed(() => {
  const msg = String(lastResult.value?.message ?? "");
  const kind = lastErrorKind.value || inferKindFromMessage(msg);
  return hintForKind(kind, msg);
});

function hintForKind(kind: string, message: string): string {
  const hints: Record<string, string> = {
    network_timeout:
      "Типично: хост недоступен из сети API, firewall/VPN, неверный URL или SSL. Проверьте адрес в шаге goto, увеличьте «Таймаут навигации» и повторите.",
    timeout:
      "Операция превысила лимит времени: упростите шаги, проверьте селекторы ожидания или увеличьте таймаут.",
    selector_not_found:
      "Элемент не появился на странице: уточните селектор, добавьте ожидание загрузки.",
    selector_ambiguous:
      "Найдено несколько элементов по селектору — сделайте селектор однозначным.",
    http_forbidden: "Доступ запрещён (403): проверьте роли, cookie, URL после входа.",
    http_unauthorized: "Требуется авторизация (401): проверьте подключение СДО и учётные данные.",
    http_not_found: "Ресурс не найден (404): проверьте URL.",
    unknown: message || "См. текст ошибки и лог выше.",
  };
  return hints[kind] || hints.unknown;
}

function inferKindFromMessage(message: string): string {
  const m = message.toLowerCase();
  if (m.includes("err_timed_out") || m.includes("net::err_timed_out")) return "network_timeout";
  if (m.includes("timeout") && (m.includes("exceeded") || m.includes("ms"))) return "timeout";
  if (m.includes("waiting for selector") || m.includes("strict mode violation")) return "selector_not_found";
  if (m.includes("403") || m.includes("forbidden")) return "http_forbidden";
  if (m.includes("401") || m.includes("unauthorized")) return "http_unauthorized";
  if (m.includes("404")) return "http_not_found";
  return "unknown";
}

function appendLog(line: string) {
  const t = new Date().toLocaleTimeString();
  logLines.value.push(`[${t}] ${line}`);
  void nextTick(() => {
    const el = logScrollRef.value;
    if (el) el.scrollTop = el.scrollHeight;
  });
}

async function loadConnections() {
  try {
    const list = await apiFetch<Conn[]>("/api/sdo-connections");
    connections.value = Array.isArray(list) ? list : [];
    const def = connections.value.find((c) => c.is_default);
    if (def && !sdoConnectionId.value) sdoConnectionId.value = def.id;
  } catch {
    connections.value = [];
  }
}

onMounted(() => {
  void loadConnections();
});

watch(
  () => props.show,
  (v) => {
    if (v) void loadConnections();
  },
);

function copyLog() {
  const t = logLines.value.join("\n");
  void navigator.clipboard.writeText(t).then(() => appendLog("(лог скопирован в буфер)"));
}

function copyResultJson() {
  try {
    void navigator.clipboard.writeText(JSON.stringify(lastResult.value, null, 2));
  } catch {
    /* ignore */
  }
}

function openRunInJournal() {
  const slug = lastScenarioSlug.value;
  if (!slug) return;
  void router.push({ name: "scenario-runs", query: { slug } });
  emit("update:show", false);
}

function insertAuthKwargsTemplate() {
  const t = kwargsText.value.trim();
  if (
    t &&
    t !== "{}" &&
    !window.confirm("Заменить текущий kwargs на шаблон с username, password и start_url?")
  ) {
    return;
  }
  kwargsText.value = getAuthKwargsTemplateJson();
}

async function onRun() {
  playwrightHint.value = "";
  let kwargs: Record<string, unknown> = {};
  try {
    const parsed = JSON.parse(kwargsText.value || "{}") as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      kwargs = parsed as Record<string, unknown>;
    } else {
      throw new Error("kwargs должен быть JSON-объектом");
    }
  } catch (e) {
    appendLog(`Ошибка JSON kwargs: ${e instanceof Error ? e.message : String(e)}`);
    tab.value = "progress";
    emit("debug-status", { ok: false });
    return;
  }

  lastResult.value = null;
  lastErrorKind.value = null;
  logLines.value = [];
  progressPct.value = 0;
  progressMsg.value = "Постановка в очередь…";
  streamAbort?.abort();
  streamAbort = new AbortController();
  running.value = true;
  activeTaskId.value = null;
  emit("debug-status", { ok: null });
  tab.value = "progress";

  try {
    const navRaw = navigationTimeoutMs.value;
    let navMs: number | null = null;
    if (navRaw !== null && navRaw !== undefined) {
      const n = Number(navRaw);
      if (Number.isFinite(n)) navMs = n;
    }

    const { task_id, scenario_slug } = await builderDebugRun({
      definition_json: props.definitionJson,
      title: props.title || "Отладка",
      scenario_type: props.scenarioType,
      kwargs,
      sdo_connection_id: needsSdoUi.value && sdoConnectionId.value ? sdoConnectionId.value : null,
      dry_run: dryRun.value,
      debug_screenshots: debugScreenshots.value,
      execution_mode: executionMode.value,
      navigation_timeout_ms: navMs,
    });
    lastScenarioSlug.value = scenario_slug ?? null;
    activeTaskId.value = task_id;
    appendLog(`task_id=${task_id}`);
    if (scenario_slug) appendLog(`scenario_slug=${scenario_slug}`);
    progressMsg.value = "Выполнение…";

    await openAuthorizedEventStream(
      `/api/tasks/${encodeURIComponent(task_id)}/stream`,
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
            appendLog(`Ошибка: ${j.error}`);
            lastResult.value = { ok: false, message: j.error };
            lastErrorKind.value = inferKindFromMessage(j.error);
            emit("debug-status", { ok: false });
            streamAbort?.abort();
            tab.value = "result";
            return;
          }
          if (typeof j.pct === "number") {
            progressPct.value = j.pct;
            appendLog(`${j.pct}% ${j.message ?? ""}`.trim());
          } else if (j.message) {
            appendLog(j.message);
          }
          if (j.done && j.result) {
            lastResult.value = j.result;
            const ok = j.result.ok !== false;
            if (!ok) {
              const ek =
                typeof j.result.error_kind === "string"
                  ? j.result.error_kind
                  : inferKindFromMessage(String(j.result.message ?? ""));
              lastErrorKind.value = ek;
            } else {
              lastErrorKind.value = null;
            }
            emit("debug-status", { ok });
            tab.value = "result";
          }
        } catch {
          /* ignore */
        }
      },
      streamAbort.signal,
    );
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") {
      appendLog("Остановлено (прервано)");
      emit("debug-status", { ok: false });
      return;
    }
    const msg = e instanceof Error ? e.message : String(e);
    appendLog(`Запуск: ${msg}`);
    if (/playwright|503|Playwright/i.test(msg)) {
      playwrightHint.value =
        "Сервер ответил 503: установите Playwright на API (pip / playwright install chromium) или используйте сценарий без браузера.";
    }
    lastResult.value = { ok: false, message: msg };
    lastErrorKind.value = inferKindFromMessage(msg);
    emit("debug-status", { ok: false });
    tab.value = "result";
  } finally {
    running.value = false;
    activeTaskId.value = null;
    streamAbort = null;
  }
}

async function onAbort() {
  streamAbort?.abort();
  const tid = activeTaskId.value;
  if (tid) {
    try {
      await apiFetch<{ ok: boolean }>(`/api/tasks/${encodeURIComponent(tid)}/revoke`, { method: "POST" });
      appendLog("Запрошена остановка (revoke)");
    } catch {
      /* ignore */
    }
  }
  running.value = false;
  activeTaskId.value = null;
  emit("debug-status", { ok: false });
}
</script>

<style scoped>
.scenario-debug-drawer :deep(.v-navigation-drawer__content) {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.debug-expansion :deep(.v-expansion-panel-title) {
  min-height: 40px;
}
.debug-log {
  background: rgba(var(--v-theme-surface-variant), 0.35);
  max-height: 100%;
}
.debug-log-line {
  white-space: pre-wrap;
  word-break: break-word;
}
.border-b {
  border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}
/* Вкладка «Результат»: скролл только по контенту, кнопки — отдельным блоком снизу (без наложения в узком drawer) */
.result-tab {
  min-height: 0;
}
.result-tab-scroll {
  min-height: 0;
}
.debug-result-actions {
  background: rgb(var(--v-theme-surface));
  z-index: 1;
}
</style>
