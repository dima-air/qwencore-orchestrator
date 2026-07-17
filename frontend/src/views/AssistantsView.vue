<template>
  <SlmsAppLayout title="AI-помощники" @logout="authLogout">
    <v-container fluid class="slms-page slms-page--narrow">
      <v-alert type="info" variant="tonal" density="compact" class="mb-6">
        Текстовые помощники (#2–#7) используют провайдер LLM из
        <strong>Администрирование → Настройки</strong>: Ollama, OpenAI-совместимый API, DeepSeek, Groq или Mistral.
        Включите флаг <strong>AI-помощники включены</strong> в Администрирование → Настройки. Ответы носят рекомендательный характер — проверяйте
        по документации Mirapolis и журналу сценариев.
      </v-alert>
      <v-alert v-if="aiStatus && !aiStatus.assistants_enabled" type="warning" variant="tonal" density="compact" class="mb-6">
        AI-помощники выключены в настройках. Запросы к модели вернут ошибку до
        включения флага и настройки провайдера
        (<template v-if="aiStatus.llm_provider_display">
          {{ aiStatus.llm_provider_display }}: <code>{{ aiStatus.llm_active_base_url || "—" }}</code>, модель
          <code>{{ aiStatus.llm_active_model || "—" }}</code>
        </template>
        <template v-else-if="aiStatus.ai_llm_provider === 'openai_compatible'">
          OpenAI-совместимый: <code>{{ aiStatus.openai_compatible_base_url || "—" }}</code>, модель
          <code>{{ aiStatus.openai_compatible_model }}</code>
        </template>
        <template v-else>
          Ollama: <code>{{ aiStatus.ollama_base_url }}</code>, модель <code>{{ aiStatus.ollama_model }}</code>
        </template>).
      </v-alert>
      <v-alert
        v-else-if="aiStatus && aiStatus.assistants_enabled && aiStatus.llm_provider_display"
        type="info"
        variant="tonal"
        density="compact"
        class="mb-6"
      >
        Активен провайдер <strong>{{ aiStatus.llm_provider_display }}</strong>
        (<code>{{ aiStatus.ai_llm_provider }}</code>): базовый URL
        <code>{{ aiStatus.llm_active_base_url || "не задан" }}</code>, модель
        <code>{{ aiStatus.llm_active_model || "—" }}</code>.
        <span v-if="!aiStatus.llm_api_key_configured" class="text-error"> API-ключ не задан в настройках. </span>
      </v-alert>

      <SlmsCard class="mb-8 pa-4">
        <v-card-title class="text-subtitle-1">
          #2 Scenario Generator
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 text-medium-emphasis mb-4">
            Опишите задачу автоматизации — модель предложит модули API, шаги и черновик JSON Schema параметров формы.
          </p>
          <v-textarea
            v-model="genGoal"
            label="Постановка задачи"
            rows="5"
            auto-grow
            density="compact"
            class="mb-3"
          />
          <v-textarea
            v-model="genExtra"
            label="Дополнительный контекст (необязательно)"
            rows="2"
            auto-grow
            density="compact"
            class="mb-4"
          />
          <v-alert v-if="genErr" type="error" density="compact" class="mb-4">
            {{ genErr }}
          </v-alert>
          <SlmsBtn color="primary" rounded="lg" :loading="genLoading" :disabled="genGoal.trim().length < 10" @click="runGenerator">
            Сгенерировать чертёж
          </SlmsBtn>
          <div v-if="genReply" class="mt-6 slms-md-out" v-html="mdHtml(genReply)" />
        </v-card-text>
      </SlmsCard>

      <SlmsCard class="mb-8 pa-4">
        <v-card-title class="text-subtitle-1">
          #3 Execution Copilot
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 text-medium-emphasis mb-4">
            После сбоя запуска укажите slug сценария и что увидели (сообщение, HTTP, фрагмент тела). Опционально —
            агрегаты JSON (например <code>{"updated":0,"total":5}</code>).
          </p>
          <v-text-field
            v-model="copSlug"
            label="Slug сценария"
            density="compact"
            class="mb-3"
            placeholder="measure-enroll"
          />
          <v-textarea
            v-model="copOutcome"
            label="Описание результата / ошибки"
            rows="5"
            auto-grow
            density="compact"
            class="mb-3"
          />
          <v-textarea
            v-model="copSummaryJson"
            label="Агрегаты результата, JSON (необязательно)"
            rows="2"
            auto-grow
            density="compact"
            class="mb-4"
            placeholder="{&quot;updated&quot;: 0, &quot;total&quot;: 3}"
          />
          <v-alert v-if="copErr" type="error" density="compact" class="mb-4">
            {{ copErr }}
          </v-alert>
          <SlmsBtn
            color="primary"
            rounded="lg"
            :loading="copLoading"
            :disabled="!copSlug.trim() || copOutcome.trim().length < 5"
            @click="runCopilot"
          >
            Разобрать ситуацию
          </SlmsBtn>
          <div v-if="copReply" class="mt-6 slms-md-out" v-html="mdHtml(copReply)" />
        </v-card-text>
      </SlmsCard>

      <SlmsCard class="mb-8 pa-4">
        <v-card-title class="text-subtitle-1">
          #4 Result Analyzer
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 text-medium-emphasis mb-4">
            Разбор успешного или частичного результата: передайте slug, вопрос и при необходимости JSON ответа
            <code>…/run</code> (ok, total_rows, errors, rows).
          </p>
          <v-text-field
            v-model="raSlug"
            label="Slug сценария"
            density="compact"
            class="mb-3"
            placeholder="measure-progress-export"
          />
          <v-textarea
            v-model="raQuestion"
            label="Вопрос по результату"
            rows="4"
            auto-grow
            density="compact"
            class="mb-3"
          />
          <v-textarea
            v-model="raJson"
            label="JSON результата (необязательно)"
            rows="4"
            auto-grow
            density="compact"
            class="mb-3"
            placeholder="{&quot;ok&quot;: true, &quot;total_rows&quot;: 10}"
          />
          <v-textarea
            v-model="raNotes"
            label="Заметки текстом (необязательно)"
            rows="2"
            auto-grow
            density="compact"
            class="mb-4"
          />
          <v-alert v-if="raErr" type="error" density="compact" class="mb-4">
            {{ raErr }}
          </v-alert>
          <SlmsBtn
            color="primary"
            rounded="lg"
            :loading="raLoading"
            :disabled="!raSlug.trim() || raQuestion.trim().length < 5"
            @click="runResultAnalyzer"
          >
            Проанализировать результат
          </SlmsBtn>
          <div v-if="raReply" class="mt-6 slms-md-out" v-html="mdHtml(raReply)" />
        </v-card-text>
      </SlmsCard>

      <SlmsCard class="mb-8 pa-4">
        <v-card-title class="text-subtitle-1">
          #5 Data Prep Assistant
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 text-medium-emphasis mb-4">
            Подготовка Excel/CSV: цель, список колонок (через запятую) и пример строк JSON-массивом.
          </p>
          <v-textarea
            v-model="dpGoal"
            label="Цель подготовки данных"
            rows="4"
            auto-grow
            density="compact"
            class="mb-3"
          />
          <v-text-field
            v-model="dpCols"
            label="Колонки через запятую"
            density="compact"
            class="mb-3"
            placeholder="ID, plastname, pfirstname"
          />
          <v-textarea
            v-model="dpSample"
            label="Пример строк (JSON-массив, необязательно)"
            rows="3"
            auto-grow
            density="compact"
            class="mb-4"
            placeholder="[{&quot;ID&quot;: 1, &quot;plastname&quot;: &quot;Иванов&quot;}]"
          />
          <v-alert v-if="dpErr" type="error" density="compact" class="mb-4">
            {{ dpErr }}
          </v-alert>
          <SlmsBtn
            color="primary"
            rounded="lg"
            :loading="dpLoading"
            :disabled="dpGoal.trim().length < 10"
            @click="runDataPrep"
          >
            Получить рекомендации
          </SlmsBtn>
          <div v-if="dpReply" class="mt-6 slms-md-out" v-html="mdHtml(dpReply)" />
        </v-card-text>
      </SlmsCard>

      <SlmsCard class="mb-8 pa-4">
        <v-card-title class="text-subtitle-1">
          #6 Troubleshooter
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 text-medium-emphasis mb-4">
            Симптомы инфраструктуры (API, Celery, Redis, TLS, тест СДО). Без паролей и PII в тексте.
          </p>
          <v-textarea
            v-model="tsSituation"
            label="Что происходит"
            rows="4"
            auto-grow
            density="compact"
            class="mb-3"
          />
          <v-textarea
            v-model="tsChecked"
            label="Что уже проверили (необязательно)"
            rows="2"
            auto-grow
            density="compact"
            class="mb-4"
          />
          <v-alert v-if="tsErr" type="error" density="compact" class="mb-4">
            {{ tsErr }}
          </v-alert>
          <SlmsBtn
            color="primary"
            rounded="lg"
            :loading="tsLoading"
            :disabled="tsSituation.trim().length < 10"
            @click="runTroubleshooter"
          >
            Запросить план диагностики
          </SlmsBtn>
          <div v-if="tsReply" class="mt-6 slms-md-out" v-html="mdHtml(tsReply)" />
        </v-card-text>
      </SlmsCard>

      <SlmsCard class="mb-8 pa-4">
        <v-card-title class="text-subtitle-1">
          #7 Training Report Assistant
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 text-medium-emphasis mb-4">
            Вопросы по успеваемости и отчётам — только агрегаты в JSON, без ФИО и логинов.
          </p>
          <v-textarea
            v-model="trQuestion"
            label="Вопрос"
            rows="4"
            auto-grow
            density="compact"
            class="mb-3"
          />
          <v-textarea
            v-model="trContextJson"
            label="Контекст JSON (необязательно)"
            rows="3"
            auto-grow
            density="compact"
            class="mb-4"
            placeholder="{&quot;completed&quot;: 80, &quot;total&quot;: 100}"
          />
          <v-alert v-if="trErr" type="error" density="compact" class="mb-4">
            {{ trErr }}
          </v-alert>
          <SlmsBtn
            color="primary"
            rounded="lg"
            :loading="trLoading"
            :disabled="trQuestion.trim().length < 10"
            @click="runTrainingReport"
          >
            Спросить
          </SlmsBtn>
          <div v-if="trReply" class="mt-6 slms-md-out" v-html="mdHtml(trReply)" />
        </v-card-text>
      </SlmsCard>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { marked } from "marked";
import { onMounted, ref } from "vue";
import { apiFetch } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import { useLogout } from "@/composables/useLogout";

marked.setOptions({ gfm: true, breaks: true });

function mdHtml(s: string): string {
  return marked.parse(s, { async: false }) as string;
}

type AssistantStatus = {
  assistants_enabled: boolean;
  ai_llm_provider: string;
  ollama_base_url: string;
  ollama_model: string;
  ollama_timeout_seconds: number;
  openai_compatible_base_url: string;
  openai_compatible_model: string;
  openai_compatible_api_key_configured: boolean;
  llm_provider_display?: string;
  llm_active_base_url?: string;
  llm_active_model?: string;
  llm_api_key_configured?: boolean;
};

const { logout: authLogout } = useLogout();
const aiStatus = ref<AssistantStatus | null>(null);

const genGoal = ref("");
const genExtra = ref("");
const genLoading = ref(false);
const genErr = ref("");
const genReply = ref("");

const copSlug = ref("");
const copOutcome = ref("");
const copSummaryJson = ref("");
const copLoading = ref(false);
const copErr = ref("");
const copReply = ref("");

const raSlug = ref("");
const raQuestion = ref("");
const raJson = ref("");
const raNotes = ref("");
const raLoading = ref(false);
const raErr = ref("");
const raReply = ref("");

const dpGoal = ref("");
const dpCols = ref("");
const dpSample = ref("");
const dpLoading = ref(false);
const dpErr = ref("");
const dpReply = ref("");

const tsSituation = ref("");
const tsChecked = ref("");
const tsLoading = ref(false);
const tsErr = ref("");
const tsReply = ref("");

const trQuestion = ref("");
const trContextJson = ref("");
const trLoading = ref(false);
const trErr = ref("");
const trReply = ref("");

async function runGenerator() {
  genErr.value = "";
  genReply.value = "";
  genLoading.value = true;
  try {
    const r = await apiFetch<{ reply_markdown: string }>("/api/assistant/scenario-generator", {
      method: "POST",
      json: { goal: genGoal.value.trim(), extra_context: genExtra.value.trim() },
    });
    genReply.value = r.reply_markdown;
  } catch (e) {
    genErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    genLoading.value = false;
  }
}

function parseSummary(): Record<string, unknown> | undefined {
  const t = copSummaryJson.value.trim();
  if (!t) return undefined;
  try {
    const o = JSON.parse(t) as unknown;
    if (o !== null && typeof o === "object" && !Array.isArray(o)) {
      return o as Record<string, unknown>;
    }
    copErr.value = "Агрегаты: нужен JSON-объект {...}";
    return undefined;
  } catch {
    copErr.value = "Агрегаты: невалидный JSON";
    return undefined;
  }
}

function parseRaJson(): Record<string, unknown> | undefined {
  const t = raJson.value.trim();
  if (!t) return undefined;
  try {
    const o = JSON.parse(t) as unknown;
    if (o !== null && typeof o === "object" && !Array.isArray(o)) {
      return o as Record<string, unknown>;
    }
    raErr.value = "JSON результата: нужен объект {...}";
    return undefined;
  } catch {
    raErr.value = "JSON результата: невалидный JSON";
    return undefined;
  }
}

async function runResultAnalyzer() {
  raErr.value = "";
  raReply.value = "";
  const parsed = parseRaJson();
  if (raErr.value) return;
  raLoading.value = true;
  try {
    const r = await apiFetch<{ reply_markdown: string }>("/api/assistant/result-analyzer", {
      method: "POST",
      json: {
        scenario_slug: raSlug.value.trim(),
        question: raQuestion.value.trim(),
        result_json: parsed,
        result_notes: raNotes.value.trim(),
      },
    });
    raReply.value = r.reply_markdown;
  } catch (e) {
    raErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    raLoading.value = false;
  }
}

async function runTroubleshooter() {
  tsErr.value = "";
  tsReply.value = "";
  tsLoading.value = true;
  try {
    const r = await apiFetch<{ reply_markdown: string }>("/api/assistant/troubleshooter", {
      method: "POST",
      json: {
        situation: tsSituation.value.trim(),
        checked_already: tsChecked.value.trim(),
      },
    });
    tsReply.value = r.reply_markdown;
  } catch (e) {
    tsErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    tsLoading.value = false;
  }
}

function parseTrContext(): Record<string, unknown> | undefined {
  const t = trContextJson.value.trim();
  if (!t) return undefined;
  try {
    const o = JSON.parse(t) as unknown;
    if (o !== null && typeof o === "object" && !Array.isArray(o)) {
      return o as Record<string, unknown>;
    }
    trErr.value = "Контекст: нужен JSON-объект {...}";
    return undefined;
  } catch {
    trErr.value = "Контекст: невалидный JSON";
    return undefined;
  }
}

async function runTrainingReport() {
  trErr.value = "";
  trReply.value = "";
  const ctx = parseTrContext();
  if (trErr.value) return;
  trLoading.value = true;
  try {
    const r = await apiFetch<{ reply_markdown: string }>("/api/assistant/training-report-assistant", {
      method: "POST",
      json: {
        question: trQuestion.value.trim(),
        context_json: ctx,
      },
    });
    trReply.value = r.reply_markdown;
  } catch (e) {
    trErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    trLoading.value = false;
  }
}

async function runDataPrep() {
  dpErr.value = "";
  dpReply.value = "";
  dpLoading.value = true;
  const cols = dpCols.value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  try {
    const r = await apiFetch<{ reply_markdown: string }>("/api/assistant/data-prep", {
      method: "POST",
      json: {
        goal: dpGoal.value.trim(),
        column_names: cols,
        sample_rows_json: dpSample.value.trim(),
      },
    });
    dpReply.value = r.reply_markdown;
  } catch (e) {
    dpErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    dpLoading.value = false;
  }
}

async function runCopilot() {
  copErr.value = "";
  copReply.value = "";
  const summary = parseSummary();
  if (copErr.value) return;
  copLoading.value = true;
  try {
    const r = await apiFetch<{ reply_markdown: string }>("/api/assistant/execution-copilot", {
      method: "POST",
      json: {
        scenario_slug: copSlug.value.trim(),
        outcome_text: copOutcome.value.trim(),
        result_summary: summary,
      },
    });
    copReply.value = r.reply_markdown;
  } catch (e) {
    copErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    copLoading.value = false;
  }
}

onMounted(async () => {
  try {
    aiStatus.value = await apiFetch<AssistantStatus>("/api/assistant/status");
  } catch {
    aiStatus.value = null;
  }
});
</script>

<style scoped>
.slms-md-out {
  font-size: 0.9rem;
  line-height: 1.55;
  padding: 12px 16px;
  border-radius: 8px;
  background: rgb(var(--v-theme-surface-variant));
  color: rgb(var(--v-theme-on-surface-variant));
}
.slms-md-out :deep(p) {
  margin: 0.4em 0;
}
.slms-md-out :deep(ul),
.slms-md-out :deep(ol) {
  margin: 0.4em 0 0.4em 1.25rem;
}
.slms-md-out :deep(h1),
.slms-md-out :deep(h2),
.slms-md-out :deep(h3) {
  margin: 0.75em 0 0.35em;
  font-size: 1.05rem;
  font-weight: 600;
}
.slms-md-out :deep(code) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
  font-size: 0.85em;
}
.slms-md-out :deep(pre) {
  overflow: auto;
  padding: 8px;
  border-radius: 6px;
  background: rgb(var(--v-theme-surface));
}
</style>
