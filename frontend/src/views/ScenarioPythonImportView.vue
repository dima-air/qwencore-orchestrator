<template>
  <SlmsAppLayout title="Импорт Python-сценария" @logout="logout">
    <v-container fluid class="slms-page slms-page--narrow">
      <SlmsPageHeader title="Импорт Python в каталог сценариев">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Загрузите <code class="text-caption">.py</code> или вставьте код. Режим LLM заполняет slug, описание, тип,
          <code class="text-caption">parameters_schema</code>, пример kwargs и предлагает код по шаблону SmartLMS. Перед
          импортом — этап отладки (синтаксис + AST + отчёт LLM). Активный провайдер и ключи (Ollama, DeepSeek и др.) —
          в <RouterLink class="text-primary" :to="{ name: 'admin-settings' }">Настройках</RouterLink> (раздел
          «AI / LLM»); опции импорта — в «Конструктор» (<code class="text-caption">python_import.*</code>). Скрипты с
          <code class="text-caption">os</code>/<code class="text-caption">requests</code>/файлами при финальном импорте
          часто требуют «Пропустить проверку безопасности».
        </p>
      </SlmsPageHeader>

      <v-alert type="info" variant="tonal" density="compact" class="mb-4 text-body-2">
        Для запуска browser/hybrid из UI по-прежнему нужно подключение СДО (
        <code class="text-caption">DynamicScenarioRunRequest</code>).
      </v-alert>

      <v-card elevation="0" rounded="lg" class="slms-surface-panel">
        <v-card-text class="pa-3">
          <v-switch
            v-model="manualMode"
            hide-details
            density="compact"
            color="primary"
            label="Ручной режим (без LLM — только вставка кода и импорт)"
            class="mb-3"
          />

          <v-stepper v-if="!manualMode" v-model="step" flat class="bg-transparent">
            <v-stepper-header>
              <v-stepper-item :value="1" title="Файл / код" />
              <v-divider />
              <v-stepper-item :value="2" title="Анализ LLM" />
              <v-divider />
              <v-stepper-item :value="3" title="Поля сценария" />
              <v-divider />
              <v-stepper-item :value="4" title="Предпросмотр кода" />
              <v-divider />
              <v-stepper-item :value="5" title="Отладка LLM" />
              <v-divider />
              <v-stepper-item :value="6" title="Импорт" />
            </v-stepper-header>
            <v-stepper-window>
              <v-stepper-window-item :value="1">
                <v-file-input
                  label="Выберите файл .py"
                  accept=".py,text/x-python"
                  prepend-icon="mdi-file-code-outline"
                  variant="outlined"
                  density="compact"
                  hide-details="auto"
                  class="mb-3"
                  @update:model-value="onFilePicked"
                />
                <p class="text-caption text-medium-emphasis mb-2">
                  Файл: <strong>{{ fileName || "—" }}</strong>
                </p>
                <v-textarea
                  v-model="code"
                  label="Python-код (можно править вручную)"
                  variant="outlined"
                  class="font-mono text-caption"
                  rows="14"
                />
                <div class="d-flex flex-wrap gap-2 mt-3">
                  <v-btn color="primary" :disabled="!canAnalyze" :loading="loadingAnalyze" @click="runAnalyze">
                    Анализировать через LLM
                  </v-btn>
                  <v-btn variant="text" @click="step = 3">Пропустить к полям (код уже готов)</v-btn>
                </div>
              </v-stepper-window-item>

              <v-stepper-window-item :value="2">
                <v-alert v-if="truncationNote" type="warning" density="compact" variant="tonal" class="mb-2">
                  {{ truncationNote }}
                </v-alert>
                <v-alert v-if="llmFindings.length" type="info" density="compact" variant="tonal" class="mb-2">
                  <div class="font-weight-medium mb-1">Замечания модели</div>
                  <ul class="mb-0 pl-4">
                    <li v-for="(f, i) in llmFindings" :key="i">{{ f }}</li>
                  </ul>
                </v-alert>
                <p class="text-body-2">Провайдер: <code>{{ llmProvider || "—" }}</code></p>
                <div class="d-flex gap-2 mt-3">
                  <v-btn variant="tonal" @click="step = 1">Назад</v-btn>
                  <v-btn color="primary" @click="step = 3">Далее к полям</v-btn>
                </div>
              </v-stepper-window-item>

              <v-stepper-window-item :value="3">
                <v-text-field
                  v-model="slug"
                  label="Slug (латиница, дефис)"
                  variant="outlined"
                  density="compact"
                  hide-details="auto"
                  class="mb-3"
                />
                <v-text-field
                  v-model="title"
                  label="Заголовок"
                  variant="outlined"
                  density="compact"
                  hide-details="auto"
                  class="mb-3"
                />
                <v-textarea v-model="description" label="Описание" variant="outlined" rows="2" class="mb-3" />
                <v-select
                  v-model="scenarioType"
                  :items="scenarioTypeItems"
                  label="Тип сценария"
                  variant="outlined"
                  density="compact"
                  hide-details="auto"
                  class="mb-3"
                />
                <v-textarea
                  v-model="parametersSchemaJson"
                  label="parameters_schema (JSON)"
                  variant="outlined"
                  class="font-mono text-caption mb-3"
                  rows="6"
                  hint="JSON Schema полей формы запуска"
                  persistent-hint
                />
                <v-textarea
                  v-model="kwargsExampleJson"
                  label="Пример kwargs (JSON)"
                  variant="outlined"
                  class="font-mono text-caption mb-3"
                  rows="5"
                />
                <v-textarea
                  v-model="uiMetaJson"
                  label="ui_meta (JSON, опционально)"
                  variant="outlined"
                  class="font-mono text-caption mb-3"
                  rows="6"
                />
                <div class="d-flex gap-2">
                  <v-btn variant="tonal" @click="step = manualMode ? 1 : 2">Назад</v-btn>
                  <v-btn color="primary" @click="step = 4">Далее к коду</v-btn>
                </div>
              </v-stepper-window-item>

              <v-stepper-window-item :value="4">
                <v-tabs v-model="codeTab" density="compact" class="mb-2">
                  <v-tab value="rewritten">Переписанный (LLM)</v-tab>
                  <v-tab value="original">Исходный файл</v-tab>
                </v-tabs>
                <v-window v-model="codeTab">
                  <v-window-item value="rewritten">
                    <v-textarea v-model="code" variant="outlined" class="font-mono text-caption" rows="18" />
                  </v-window-item>
                  <v-window-item value="original">
                    <v-textarea
                      v-model="originalCode"
                      variant="outlined"
                      class="font-mono text-caption"
                      rows="18"
                      readonly
                    />
                  </v-window-item>
                </v-window>
                <div class="d-flex gap-2 mt-3">
                  <v-btn variant="tonal" @click="step = 3">Назад</v-btn>
                  <v-btn color="primary" @click="step = 5">Далее к отладке</v-btn>
                </div>
              </v-stepper-window-item>

              <v-stepper-window-item :value="5">
                <v-btn
                  color="primary"
                  class="mb-3"
                  :loading="loadingDebug"
                  :disabled="loadingDebug"
                  @click="runDebug"
                >
                  Запустить проверку (синтаксис + безопасность + LLM)
                </v-btn>
                <v-checkbox
                  v-model="bypassDebugGate"
                  hide-details
                  density="compact"
                  class="mb-3"
                  label="Перейти к импорту без успешной отладки (если проверка не запускалась или есть блокировки)"
                />
                <v-alert v-if="debugResult" :type="debugResult.ready_for_import ? 'success' : 'warning'" variant="tonal">
                  <div class="font-weight-medium">
                    {{ debugResult.ready_for_import ? "Готово к импорту" : "Есть блокировки" }}
                  </div>
                  <ul v-if="debugResult.ready_blockers?.length" class="mb-2 pl-4">
                    <li v-for="(b, i) in debugResult.ready_blockers" :key="i">{{ b }}</li>
                  </ul>
                  <p v-if="debugResult.syntax_error" class="mb-1 text-error">Синтаксис: {{ debugResult.syntax_error }}</p>
                  <p class="text-caption">Провайдер LLM: {{ debugResult.llm_provider }}</p>
                </v-alert>
                <v-textarea
                  v-if="debugResult?.llm_debug_report"
                  :model-value="debugResult.llm_debug_report"
                  label="Отчёт LLM"
                  variant="outlined"
                  readonly
                  class="font-mono text-caption"
                  rows="12"
                />
                <div class="d-flex gap-2 mt-3">
                  <v-btn variant="tonal" @click="step = 4">Назад</v-btn>
                  <v-btn color="primary" :disabled="step5NextLocked" @click="step = 6"> Далее к импорту </v-btn>
                </div>
              </v-stepper-window-item>

              <v-stepper-window-item :value="6">
                <v-alert v-if="bypassDebugGate" type="warning" variant="tonal" density="compact" class="mb-3">
                  Отладка пропущена или неуспешна — перед запуском в проде проверьте код вручную.
                </v-alert>
                <v-checkbox
                  v-model="skipSecurity"
                  hide-details
                  density="compact"
                  label="Пропустить проверку безопасности AST при сохранении (типично для RPA: os, requests, файлы)"
                  class="mb-3"
                />
                <div class="d-flex flex-wrap gap-2">
                  <v-btn color="primary" :loading="loading" :disabled="!canSubmit" @click="submit"> Импортировать </v-btn>
                  <v-btn variant="text" :to="{ name: 'scenarios' }"> К каталогу </v-btn>
                </div>
              </v-stepper-window-item>
            </v-stepper-window>
          </v-stepper>

          <!-- Ручной режим -->
          <template v-else>
            <v-text-field
              v-model="slug"
              label="Slug (латиница, дефис)"
              variant="outlined"
              density="compact"
              hide-details="auto"
              class="mb-3"
            />
            <v-text-field
              v-model="title"
              label="Заголовок"
              variant="outlined"
              density="compact"
              hide-details="auto"
              class="mb-3"
            />
            <v-textarea v-model="description" label="Описание" variant="outlined" rows="2" class="mb-3" />
            <v-select
              v-model="scenarioType"
              :items="scenarioTypeItems"
              label="Тип сценария"
              variant="outlined"
              density="compact"
              hide-details="auto"
              class="mb-3"
            />
            <v-textarea
              v-model="parametersSchemaJson"
              label="parameters_schema (JSON)"
              variant="outlined"
              class="font-mono text-caption mb-3"
              rows="6"
            />
            <v-textarea v-model="code" label="Python-код" variant="outlined" class="font-mono text-caption" rows="18" />
            <v-checkbox
              v-model="skipSecurity"
              hide-details
              density="compact"
              label="Пропустить проверку безопасности AST (RPA: os, requests, файлы)"
              class="mt-2"
            />
            <div class="d-flex flex-wrap gap-2 mt-4">
              <v-btn color="primary" :loading="loading" :disabled="!canSubmit" @click="submit"> Импортировать </v-btn>
              <v-btn variant="text" :to="{ name: 'scenarios' }"> К каталогу </v-btn>
            </div>
          </template>

          <v-alert v-if="err" type="error" class="mt-4 text-body-2" density="compact">
            {{ err }}
          </v-alert>
          <v-alert v-if="resultMsg" type="success" class="mt-4 text-body-2" density="compact">
            {{ resultMsg }}
            <template v-if="resultSlug">
              <RouterLink
                class="text-primary font-weight-medium d-inline-block mt-2"
                :to="{ name: 'scenario-run', params: { slug: resultSlug } }"
              >
                Открыть запуск →
              </RouterLink>
            </template>
          </v-alert>
          <v-alert
            v-if="securityWarnings.length"
            type="warning"
            variant="tonal"
            class="mt-4 text-body-2"
            density="compact"
          >
            Предупреждения проверки:
            <ul class="mb-0 pl-4">
              <li v-for="(w, i) in securityWarnings" :key="i">{{ w }}</li>
            </ul>
          </v-alert>
        </v-card-text>
      </v-card>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";

import {
  analyzePythonImport,
  debugPythonImportLlm,
  importPythonScenario,
  type PythonImportDebugResult,
} from "@/api/builder";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";

const { logout } = useLogout();

const manualMode = ref(false);
const step = ref(1);
const codeTab = ref<"rewritten" | "original">("rewritten");

const fileName = ref("");
const originalCode = ref("");
const code = ref(`from __future__ import annotations

from typing import Any


async def run_imported(body: dict[str, Any], progress_fn) -> dict[str, Any]:
    """Пример: без браузера, только логика на API/файлах."""
    progress_fn(10, "Старт")
    progress_fn(100, "Готово")
    return {"ok": True, "message": "hello from imported script"}
`);

const slug = ref("");
const title = ref("");
const description = ref("");
const scenarioType = ref<"api" | "browser" | "hybrid">("api");
const parametersSchemaJson = ref("{}");
const kwargsExampleJson = ref("{}");
const uiMetaJson = ref("{}");

const llmFindings = ref<string[]>([]);
const truncationNote = ref("");
const llmProvider = ref("");

const debugResult = ref<PythonImportDebugResult | null>(null);
/** Разрешить шаг 6 без ready_for_import (большие/корпоративные скрипты). */
const bypassDebugGate = ref(false);

const skipSecurity = ref(false);
const loading = ref(false);
const loadingAnalyze = ref(false);
const loadingDebug = ref(false);
const err = ref("");
const resultMsg = ref("");
const resultSlug = ref("");
const securityWarnings = ref<string[]>([]);

const scenarioTypeItems = [
  { title: "API (без Playwright)", value: "api" },
  { title: "Browser (Playwright)", value: "browser" },
  { title: "Hybrid", value: "hybrid" },
];

const canAnalyze = computed(() => code.value.trim().length >= 10 && !manualMode.value);
const canSubmit = computed(
  () => slug.value.trim().length >= 2 && title.value.trim().length >= 2 && code.value.trim().length >= 10,
);

/** Шаг «Отладка»: далее только если отладка успешна или явный обход. */
const step5NextLocked = computed(() => {
  if (bypassDebugGate.value) return false;
  if (!debugResult.value) return true;
  return !debugResult.value.ready_for_import;
});

watch(manualMode, (m) => {
  if (m) step.value = 1;
});

function onFilePicked(files: File | File[] | null) {
  const f = Array.isArray(files) ? files[0] : files;
  if (!f) return;
  fileName.value = f.name;
  bypassDebugGate.value = false;
  debugResult.value = null;
  const reader = new FileReader();
  reader.onload = () => {
    const t = String(reader.result ?? "");
    originalCode.value = t;
    code.value = t;
  };
  reader.readAsText(f);
}

async function runAnalyze() {
  err.value = "";
  loadingAnalyze.value = true;
  llmFindings.value = [];
  truncationNote.value = "";
  bypassDebugGate.value = false;
  debugResult.value = null;
  try {
    const r = await analyzePythonImport({
      source_code: code.value,
      filename: fileName.value || null,
    });
    slug.value = r.suggested_slug;
    title.value = r.suggested_title;
    description.value = r.suggested_description;
    scenarioType.value = r.suggested_scenario_type;
    parametersSchemaJson.value = JSON.stringify(r.suggested_parameters_schema ?? {}, null, 2);
    kwargsExampleJson.value = JSON.stringify(r.suggested_kwargs_example ?? {}, null, 2);
    uiMetaJson.value = JSON.stringify(r.suggested_ui_meta ?? {}, null, 2);
    code.value = r.rewritten_python_preview;
    llmFindings.value = r.llm_findings ?? [];
    truncationNote.value = r.truncation_note || "";
    llmProvider.value = r.llm_provider || "";
    step.value = 2;
  } catch (e: unknown) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    loadingAnalyze.value = false;
  }
}

async function runDebug() {
  err.value = "";
  loadingDebug.value = true;
  debugResult.value = null;
  try {
    let kwargs: Record<string, unknown> = {};
    try {
      const p = JSON.parse(kwargsExampleJson.value || "{}") as unknown;
      if (p && typeof p === "object" && !Array.isArray(p)) kwargs = p as Record<string, unknown>;
    } catch {
      err.value = "Некорректный JSON в примере kwargs";
      return;
    }
    debugResult.value = await debugPythonImportLlm({
      compiled_python: code.value,
      kwargs_sample: kwargs,
    });
  } catch (e: unknown) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    loadingDebug.value = false;
  }
}

async function submit() {
  err.value = "";
  resultMsg.value = "";
  resultSlug.value = "";
  securityWarnings.value = [];
  let parameters_schema: Record<string, unknown> = {};
  let ui_meta: Record<string, unknown> | undefined;
  try {
    const p = JSON.parse(parametersSchemaJson.value || "{}") as unknown;
    if (p && typeof p === "object" && !Array.isArray(p)) parameters_schema = p as Record<string, unknown>;
    else throw new Error("parameters_schema должен быть JSON-объектом");
  } catch (e: unknown) {
    err.value = e instanceof Error ? e.message : "Ошибка parameters_schema";
    return;
  }
  try {
    const raw = uiMetaJson.value.trim();
    if (raw) {
      const u = JSON.parse(raw) as unknown;
      if (u && typeof u === "object" && !Array.isArray(u)) ui_meta = u as Record<string, unknown>;
      else throw new Error("ui_meta должен быть JSON-объектом");
    }
  } catch (e: unknown) {
    err.value = e instanceof Error ? e.message : "Ошибка ui_meta";
    return;
  }
  loading.value = true;
  try {
    const r = await importPythonScenario({
      slug: slug.value.trim(),
      title: title.value.trim(),
      description: description.value.trim(),
      compiled_python: code.value,
      scenario_type: scenarioType.value,
      category: "orchestrator",
      parameters_schema,
      ui_meta,
      skip_security_check: skipSecurity.value,
    });
    resultMsg.value = r.message;
    resultSlug.value = r.slug;
    securityWarnings.value = r.security_warnings ?? [];
  } catch (e: unknown) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    loading.value = false;
  }
}
</script>
