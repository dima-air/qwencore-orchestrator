<template>
  <SlmsAppLayout title="Конструктор сценариев">
      <div class="builder-layout">
      <v-progress-linear v-if="loadingBuilderScenario" indeterminate color="primary" height="3" />
      <!-- Тулбар -->
      <div class="builder-toolbar">
        <div class="d-flex align-center gap-2 px-2 py-1 flex-wrap slms-toolbar slms-toolbar--flush">
          <v-btn
            size="x-small"
            variant="text"
            :color="showSavedPanel ? 'primary' : undefined"
            prepend-icon="mdi-folder-open-outline"
            @click="showSavedPanel = !showSavedPanel"
          >
            Мои сценарии
          </v-btn>
          <v-divider vertical inset class="mx-1" />
          <v-text-field
            v-model="scenarioTitle"
            placeholder="Название сценария…"
            variant="plain"
            density="compact"
            hide-details
            class="builder-title-field"
          />
          <v-chip v-if="currentSlug" size="x-small" variant="outlined" class="text-mono">
            {{ currentSlug }}
          </v-chip>
          <v-divider vertical class="mx-1" />
          <v-btn-toggle
            v-model="scenarioType"
            mandatory
            divided
            density="compact"
            color="primary"
            variant="outlined"
            class="builder-type-toggle flex-shrink-0"
          >
            <v-btn value="api" size="x-small">
              <v-icon start size="x-small">mdi-api</v-icon>API
            </v-btn>
            <v-btn value="browser" size="x-small">
              <v-icon start size="x-small">mdi-web</v-icon>Browser
            </v-btn>
            <v-btn value="hybrid" size="x-small">
              <v-icon start size="x-small">mdi-shuffle</v-icon>Hybrid
            </v-btn>
          </v-btn-toggle>
          <v-spacer />
          <v-btn size="x-small" variant="tonal" prepend-icon="mdi-file-document-plus-outline" @click="confirmNewScenario">
            Новый
          </v-btn>
          <v-btn size="x-small" variant="tonal" prepend-icon="mdi-content-duplicate" @click="duplicateScenario">
            Дублировать
          </v-btn>
          <v-btn size="x-small" variant="tonal" prepend-icon="mdi-delete-outline" color="error" :disabled="!currentSlug" @click="confirmDeleteScenario">
            Удалить
          </v-btn>
          <v-btn size="x-small" variant="tonal" prepend-icon="mdi-keyboard-return" @click="showOpenSlugDialog = true">
            По slug…
          </v-btn>
          <v-btn size="x-small" variant="tonal" prepend-icon="mdi-variable" @click="showVariables = true">
            Переменные
          </v-btn>
          <v-btn size="small" variant="tonal" prepend-icon="mdi-code-tags" @click="showCode = true">
            Код
          </v-btn>
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-play-circle-outline"
            :color="showDebug ? 'primary' : undefined"
            @click="showDebug = !showDebug"
          >
            <span class="d-inline-flex align-center">
              Отладить
              <span
                v-if="debugRunStatus !== null"
                class="ml-2 rounded-circle"
                :style="{
                  width: '8px',
                  height: '8px',
                  backgroundColor: debugRunStatus ? 'rgb(var(--v-theme-success))' : 'rgb(var(--v-theme-error))',
                }"
                aria-hidden="true"
              />
            </span>
          </v-btn>
          <v-btn
            size="small"
            color="primary"
            prepend-icon="mdi-content-save"
            :loading="saving"
            :disabled="loadingBuilderScenario"
            @click="saveScenario"
          >
            Сохранить
          </v-btn>
        </div>
      </div>

      <!-- Основной layout -->
      <div class="builder-body">
        <!-- Сохранённые сценарии -->
        <div v-show="showSavedPanel" class="builder-saved-panel">
          <div class="saved-panel-header d-flex align-center justify-space-between px-2 py-1">
            <span class="text-caption font-weight-bold text-uppercase">Мои сценарии</span>
            <v-btn icon size="x-small" variant="text" title="Обновить список" @click="refreshSavedList">
              <v-icon size="small">mdi-refresh</v-icon>
            </v-btn>
          </div>
          <v-text-field
            v-model="savedSearch"
            placeholder="Поиск…"
            prepend-inner-icon="mdi-magnify"
            variant="outlined"
            density="compact"
            hide-details
            class="px-2 pb-1 builder-panel-search-field"
          />
          <div class="saved-panel-list">
            <v-progress-linear v-if="savedListLoading" indeterminate height="2" />
            <p v-if="!savedListLoading && filteredSavedScenarios.length === 0" class="text-caption text-medium-emphasis px-2 py-2">
              Нет сценариев. Сохраните черновик — он появится здесь и в БД (source=builder).
            </p>
            <v-list density="compact" class="py-0 bg-transparent">
              <v-list-item
                v-for="item in filteredSavedScenarios"
                :key="item.slug"
                :active="currentSlug === item.slug"
                rounded="sm"
                class="saved-list-item"
                @click="openSavedScenario(item.slug)"
              >
                <v-list-item-title class="text-body-2 text-truncate">{{ item.title }}</v-list-item-title>
                <v-list-item-subtitle class="text-caption text-truncate">
                  {{ item.slug }} · {{ item.scenario_type }}
                  <span v-if="item.updated_at"> · {{ formatSavedDate(item.updated_at) }}</span>
                </v-list-item-subtitle>
              </v-list-item>
            </v-list>
          </div>
        </div>
        <!-- Палитра -->
        <div class="builder-palette" :class="{ collapsed: paletteCollapsed }">
          <div class="palette-header d-flex align-center justify-space-between px-3 py-2">
            <span v-if="!paletteCollapsed" class="text-caption font-weight-bold text-uppercase">Шаги</span>
            <v-btn icon size="x-small" variant="text" @click="paletteCollapsed = !paletteCollapsed">
              <v-icon>{{ paletteCollapsed ? "mdi-chevron-right" : "mdi-chevron-left" }}</v-icon>
            </v-btn>
          </div>
          <v-text-field
            v-if="!paletteCollapsed"
            v-model="paletteSearch"
            placeholder="Поиск…"
            prepend-inner-icon="mdi-magnify"
            variant="outlined"
            density="compact"
            hide-details
            class="mx-2 mb-1 builder-panel-search-field"
          />
          <v-expansion-panels v-if="!paletteCollapsed" variant="accordion" class="palette-recipe mx-2 mb-1">
            <v-expansion-panel>
              <v-expansion-panel-title class="text-caption py-2">
                Рецепт: вход на сайт
              </v-expansion-panel-title>
              <v-expansion-panel-text class="text-caption text-medium-emphasis">
                <ol class="pl-4 mb-0">
                  <li>
                    Типовые поля <code class="text-caption">username</code>, <code class="text-caption">password</code>,
                    <code class="text-caption">start_url</code> уже добавлены в новых browser/hybrid-сценариях; в «Переменные»
                    их можно добавить чипами. В «Отладка» используйте кнопку шаблона kwargs с теми же ключами.
                  </li>
                  <li>Перейти по URL → Ожидать элемент (форма) → Ввести текст (логин) → Ввести текст (пароль) → Нажать (Войти).</li>
                  <li>В шаге «Ввести текст» выберите источник: текст, переменная сценария или ключ kwargs.</li>
                  <li>При необходимости добавьте «Нажатие клавиши» (Enter) после поля пароля.</li>
                </ol>
              </v-expansion-panel-text>
            </v-expansion-panel>
          </v-expansion-panels>
          <div v-if="!paletteCollapsed" class="palette-items">
            <template v-for="group in filteredGroups" :key="group.id">
              <div class="palette-group-title px-3 py-1 text-caption text-uppercase font-weight-bold">
                <v-icon size="x-small" :color="group.color" class="mr-1">{{ group.icon }}</v-icon>
                {{ group.label }}
              </div>
              <div
                v-for="step in group.steps"
                :key="step.type"
                class="palette-item"
                draggable="true"
                @dragstart="onDragStart($event, step)"
              >
                <v-icon size="small" :color="group.color" class="mr-2">{{ step.icon }}</v-icon>
                <div class="flex-grow-1">
                  <p class="text-body-2 mb-0">{{ step.label }}</p>
                  <p class="text-caption text-medium-emphasis mb-0">{{ step.description }}</p>
                </div>
              </div>
            </template>
          </div>
        </div>

        <!-- Холст Vue Flow -->
        <div
          ref="canvasRef"
          class="builder-canvas"
          @drop="onDrop"
          @dragover.prevent
          @dragenter.prevent
        >
          <VueFlow
            v-model:nodes="nodes"
            v-model:edges="edges"
            :node-types="nodeTypes"
            :default-viewport="{ zoom: 0.9 }"
            :min-zoom="0.3"
            :max-zoom="2"
            fit-view-on-init
            @connect="onConnect"
            @node-click="onFlowNodeClick"
            @pane-click="selectedNode = null"
          >
            <Background pattern-color="#ccc" :gap="20" />
            <Controls />
            <MiniMap />
          </VueFlow>
        </div>

        <!-- Конфиг-панель -->
        <transition name="slide-panel">
          <div v-if="selectedNode && !(showDebug && isNarrowViewport)" class="builder-config-panel">
            <div class="config-header d-flex align-center justify-space-between px-4 py-3">
              <span class="text-body-2 font-weight-medium">{{ selectedNode.data.label }}</span>
              <v-btn icon size="x-small" variant="text" @click="selectedNode = null">
                <v-icon>mdi-close</v-icon>
              </v-btn>
            </div>
            <v-divider />
            <div class="config-body pa-4">
              <v-text-field
                v-model="selectedNode.data.label"
                label="Название шага"
                variant="outlined"
                density="compact"
                class="mb-3"
              />
              <component
                :is="getConfigComponent(selectedNode.data.stepType)"
                :model-value="{ ...selectedNode.data.config, _stepType: selectedNode.data.stepType }"
                @update:model-value="onConfigPanelUpdate"
              />
              <v-textarea
                v-model="selectedNode.data.note"
                label="Примечание"
                variant="outlined"
                density="compact"
                rows="2"
                class="mt-3"
                hide-details
              />
              <v-divider class="my-3" />
              <div class="d-flex gap-2">
                <v-btn size="small" color="error" variant="tonal" prepend-icon="mdi-delete" @click="deleteSelected">
                  Удалить
                </v-btn>
                <v-btn size="small" variant="tonal" prepend-icon="mdi-content-copy" @click="duplicateSelected">
                  Дублировать
                </v-btn>
              </div>
            </div>
          </div>
        </transition>
      </div>
    </div>

    <!-- Диалог переменных -->
    <VariableManagerDialog v-model="showVariables" v-model:variables="scenarioVariables" />

    <!-- Предпросмотр кода -->
    <v-dialog v-model="showCode" max-width="900">
      <v-card>
        <v-card-title class="d-flex align-center justify-space-between">
          <span>Python-код сценария</span>
          <v-btn icon variant="text" @click="showCode = false"><v-icon>mdi-close</v-icon></v-btn>
        </v-card-title>
        <v-card-text>
          <v-alert
            v-if="recorderCodeOverride"
            type="info"
            density="compact"
            class="mb-3"
            variant="tonal"
          >
            Активен код из рекордера. Сверка с сервером выполняется по графу; поле ниже может отличаться от
            ответа сервера.
          </v-alert>
          <v-textarea
            :model-value="generatedCode"
            readonly
            auto-grow
            rows="22"
            variant="outlined"
            class="font-mono text-caption"
          />
          <v-alert
            v-if="serverCompiledPython !== null && serverMatchesGraph === true"
            type="success"
            class="mt-3"
            density="compact"
            variant="tonal"
          >
            Совпадает с локальной генерацией по графу.
          </v-alert>
          <v-alert
            v-else-if="serverCompiledPython !== null && serverMatchesGraph === false"
            type="warning"
            class="mt-3"
            density="compact"
            variant="tonal"
          >
            Есть отличия от локальной генерации по графу — ниже ответ API.
          </v-alert>
          <v-textarea
            v-if="serverCompiledPython !== null && serverMatchesGraph === false"
            :model-value="serverCompiledPython ?? ''"
            label="Ответ сервера (по графу)"
            readonly
            auto-grow
            rows="14"
            variant="outlined"
            class="font-mono text-caption mt-2"
          />
          <v-alert v-if="securityReport && !securityReport.is_safe" type="error" class="mt-2" density="compact">
            <strong>Нарушения безопасности:</strong>
            <ul>
              <li v-for="v in securityReport.violations" :key="v">{{ v }}</li>
            </ul>
          </v-alert>
          <v-alert v-else-if="securityReport?.warnings?.length" type="warning" class="mt-2" density="compact">
            <ul><li v-for="w in securityReport.warnings" :key="w">{{ w }}</li></ul>
          </v-alert>
        </v-card-text>
        <v-card-actions class="px-4 pb-4">
          <v-btn variant="tonal" prepend-icon="mdi-shield-check" :loading="validating" @click="validateCode">
            Проверить
          </v-btn>
          <v-btn
            variant="tonal"
            prepend-icon="mdi-server-network"
            :loading="compilingServer"
            @click="compareWithServer"
          >
            Сверить с сервером
          </v-btn>
          <v-btn variant="tonal" prepend-icon="mdi-download" @click="downloadCode">Скачать</v-btn>
          <v-spacer />
          <v-btn variant="text" @click="showCode = false">Закрыть</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <ScenarioDebugPanel
      v-model:show="showDebug"
      :definition-json="builderDefinitionJson"
      :title="scenarioTitle"
      :scenario-type="scenarioType"
      @debug-status="onDebugStatus"
    />

    <!-- Снэкбар -->
    <v-snackbar v-model="snack.show" :color="snack.color" timeout="3500">{{ snack.text }}</v-snackbar>

    <v-dialog v-model="showOpenSlugDialog" max-width="420">
      <v-card>
        <v-card-title class="text-subtitle-1">Открыть по slug</v-card-title>
        <v-card-text>
          <v-text-field
            v-model="openSlugValue"
            label="Slug сценария"
            variant="outlined"
            density="compact"
            hide-details
            autofocus
            @keyup.enter="submitOpenSlug"
          />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="showOpenSlugDialog = false">Отмена</v-btn>
          <v-btn color="primary" variant="flat" @click="submitOpenSlug">Открыть</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import type { Component } from "vue";
import { computed, markRaw, onMounted, onUnmounted, ref, triggerRef, watch } from "vue";
import { useDisplay } from "vuetify";
import { useRoute, useRouter } from "vue-router";
import type { Connection, Edge, Node } from "@vue-flow/core";
import { VueFlow, useVueFlow } from "@vue-flow/core";
import { Background } from "@vue-flow/background";
import { Controls } from "@vue-flow/controls";
import { MiniMap } from "@vue-flow/minimap";
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import "@vue-flow/controls/dist/style.css";
import "@vue-flow/minimap/dist/style.css";

import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import ScenarioDebugPanel from "@/components/builder/ScenarioDebugPanel.vue";
import VariableManagerDialog from "@/components/builder/VariableManagerDialog.vue";
import StepNode from "@/components/builder/nodes/StepNode.vue";
import ConditionNode from "@/components/builder/nodes/ConditionNode.vue";
import LoopNode from "@/components/builder/nodes/LoopNode.vue";
import StartNode from "@/components/builder/nodes/StartNode.vue";
import EndNode from "@/components/builder/nodes/EndNode.vue";
import ApiStepConfig from "@/components/builder/config/ApiStepConfig.vue";
import BrowserStepConfig from "@/components/builder/config/BrowserStepConfig.vue";
import FileStepConfig from "@/components/builder/config/FileStepConfig.vue";
import AiStepConfig from "@/components/builder/config/AiStepConfig.vue";
import ControlStepConfig from "@/components/builder/config/ControlStepConfig.vue";
import type { BuilderSavePayload, BuilderScenarioItem } from "@/api/builder";
import { builderCompile, builderDelete, builderList, builderLoad, builderSave, builderValidateCode } from "@/api/builder";
import { getRecorderBuilderDraft } from "@/api/recorder";
import { getDefaultAuthVariables } from "@/constants/scenarioVariablePresets";
import {
  emitFillValueExpr,
  emitUrlOrSelectorArg,
  keyboardKeyLiteral,
} from "@/utils/builderCodegen";

interface PaletteStep {
  type: string;
  icon: string;
  label: string;
  description: string;
}

interface ScenarioBuilderVariable {
  name: string;
  type: string;
  default_value: unknown;
  description: string;
}

const { addNodes, addEdges, project, getNodes } = useVueFlow();
const route = useRoute();
const router = useRouter();
const display = useDisplay();
const isNarrowViewport = computed(() => display.mdAndDown.value);

const scenarioTitle = ref("Новый сценарий");
const scenarioType = ref<"api" | "browser" | "hybrid">("browser");
const paletteSearch = ref("");
const paletteCollapsed = ref(false);
const showVariables = ref(false);
const showCode = ref(false);
const showDebug = ref(false);
/** null — ещё не было запуска; true/false — последний итог отладки */
const debugRunStatus = ref<boolean | null>(null);
const saving = ref(false);
const validating = ref(false);
const canvasRef = ref<HTMLElement | null>(null);
const selectedNode = ref<Node | null>(null);
const scenarioVariables = ref<ScenarioBuilderVariable[]>([]);

function onDebugStatus(payload: { ok: boolean | null }) {
  if (payload.ok === null) return;
  debugRunStatus.value = payload.ok;
}
const securityReport = ref<{ is_safe: boolean; violations: string[]; warnings: string[] } | null>(null);

/** Локальная генерация только по графу (для сравнения с POST /api/scenarios/builder/compile). */
const codeFromGraph = computed(() => buildPython());
const serverCompiledPython = ref<string | null>(null);
const compilingServer = ref(false);
const serverMatchesGraph = computed(() => {
  if (serverCompiledPython.value === null) return null;
  return serverCompiledPython.value === codeFromGraph.value;
});

/** Ревизия для optimistic lock (после сохранения или загрузки с сервера). */
const expectedUpdatedAt = ref<string | null>(null);
/** Slug с сервера или после сохранения — не пересчитывать из заголовка при каждом Save. */
const currentSlug = ref<string | null>(null);
const loadingBuilderScenario = ref(false);

const showSavedPanel = ref(true);
watch(isNarrowViewport, (narrow) => {
  if (narrow) showSavedPanel.value = false;
});

/** Если задан — взять готовый Python (например из рекордера), а не buildPython() с графа. */
const recorderCodeOverride = ref<string | null>(null);
const isApplyingRecorderDraft = ref(false);
/** Игнорировать сброс кода сразу после загрузки из рекордера (Vue Flow может дёрнуть граф асинхронно). */
let recorderDraftGuardUntil = 0;

const snack = ref({ show: false, text: "", color: "success" });
function showMsg(text: string, color = "success") {
  snack.value = { show: true, text, color };
}

const nodeTypes: Record<string, Component> = {
  step: markRaw(StepNode),
  condition: markRaw(ConditionNode),
  loop: markRaw(LoopNode),
  start: markRaw(StartNode),
  end: markRaw(EndNode),
};

const nodes = ref<Node[]>([
  {
    id: "start",
    type: "start",
    position: { x: 250, y: 60 },
    data: { label: "Начало" },
    deletable: false,
  } as Node,
  {
    id: "end",
    type: "end",
    position: { x: 250, y: 480 },
    data: { label: "Конец" },
    deletable: false,
  } as Node,
]);
const edges = ref<Edge[]>([]);

const builderDefinitionJson = computed(() => ({
  nodes: nodes.value,
  edges: edges.value,
  variables: scenarioVariables.value,
}));

const PALETTE = [
  {
    id: "browser", label: "Браузер", icon: "mdi-web", color: "blue",
    steps: [
      { type: "browser.goto", icon: "mdi-navigation", label: "Перейти по URL", description: "page.goto()" },
      { type: "browser.click", icon: "mdi-cursor-pointer", label: "Нажать", description: "page.click()" },
      { type: "browser.fill", icon: "mdi-form-textbox", label: "Ввести текст", description: "page.fill()" },
      { type: "browser.wait", icon: "mdi-timer-sand", label: "Ожидать элемент", description: "wait_for_selector()" },
      { type: "browser.press", icon: "mdi-keyboard", label: "Нажатие клавиши", description: "keyboard.press()" },
      { type: "browser.select_option", icon: "mdi-form-dropdown", label: "Выбор в списке", description: "select_option()" },
      { type: "browser.upload", icon: "mdi-file-upload", label: "Файл в input", description: "set_input_files()" },
      { type: "browser.download", icon: "mdi-download", label: "Скачать по клику", description: "expect_download + save_as" },
      { type: "browser.get_text", icon: "mdi-text", label: "Получить текст", description: "inner_text()" },
      { type: "browser.screenshot", icon: "mdi-camera", label: "Скриншот", description: "page.screenshot()" },
    ],
  },
  {
    id: "api", label: "API", icon: "mdi-api", color: "green",
    steps: [
      { type: "api.get", icon: "mdi-cloud-download", label: "HTTP GET", description: "httpx.get()" },
      { type: "api.post", icon: "mdi-cloud-upload", label: "HTTP POST", description: "httpx.post()" },
    ],
  },
  {
    id: "file", label: "Файлы", icon: "mdi-file", color: "orange",
    steps: [
      { type: "file.read_excel", icon: "mdi-microsoft-excel", label: "Читать Excel", description: "pd.read_excel()" },
      { type: "file.write_excel", icon: "mdi-microsoft-excel", label: "Записать Excel", description: "df.to_excel()" },
    ],
  },
  {
    id: "ai", label: "AI", icon: "mdi-robot", color: "purple",
    steps: [
      { type: "ai.prompt", icon: "mdi-chat", label: "AI-промпт", description: "ollama_chat()" },
      { type: "ai.browser_agent", icon: "mdi-robot-excited", label: "Browser Agent", description: "browser-use + Ollama" },
    ],
  },
  {
    id: "control", label: "Управление", icon: "mdi-code-braces", color: "grey",
    steps: [
      { type: "control.set_var", icon: "mdi-variable", label: "Задать переменную", description: "" },
      { type: "control.log", icon: "mdi-console", label: "Прогресс / Лог", description: "" },
      { type: "control.delay", icon: "mdi-timer", label: "Задержка", description: "asyncio.sleep()" },
      { type: "control.condition", icon: "mdi-call-split", label: "Условие (if/else)", description: "" },
      { type: "control.loop", icon: "mdi-repeat", label: "Цикл (for each)", description: "" },
    ],
  },
];

const filteredGroups = computed(() => {
  if (!paletteSearch.value) return PALETTE;
  const q = paletteSearch.value.toLowerCase();
  return PALETTE.map((g) => ({
    ...g,
    steps: g.steps.filter((s) => s.label.toLowerCase().includes(q) || s.description.toLowerCase().includes(q)),
  })).filter((g) => g.steps.length > 0);
});

function onDragStart(e: DragEvent, step: PaletteStep) {
  e.dataTransfer?.setData("application/vueflow-step", JSON.stringify(step));
}

function onConnect(c: Connection) {
  addEdges([
    {
      ...c,
      id: `e_${c.source}_${c.target}_${String(c.sourceHandle ?? "")}_${Date.now()}`,
    },
  ]);
}

function onFlowNodeClick({ node }: { node: Node }) {
  selectedNode.value = node;
}

function onConfigPanelUpdate(v: Record<string, unknown>) {
  if (!selectedNode.value) return;
  const next = { ...v };
  delete next._stepType;
  const data = selectedNode.value.data as Record<string, unknown>;
  data.config = next;
  triggerRef(nodes);
}

function onDrop(e: DragEvent) {
  const raw = e.dataTransfer?.getData("application/vueflow-step");
  if (!raw) return;
  const step = JSON.parse(raw) as PaletteStep;
  const bounds = canvasRef.value?.getBoundingClientRect();
  const pos = project({ x: e.clientX - (bounds?.left || 0), y: e.clientY - (bounds?.top || 0) });
  const nodeType = step.type.startsWith("control.condition")
    ? "condition"
    : step.type.startsWith("control.loop")
      ? "loop"
      : "step";
  addNodes([{
    id: `n_${Date.now()}`,
    type: nodeType,
    position: pos,
    data: { label: step.label, stepType: step.type, icon: step.icon, config: {}, note: "" },
  }]);
}

function getConfigComponent(stepType: string) {
  if (stepType?.startsWith("browser.")) return markRaw(BrowserStepConfig);
  if (stepType?.startsWith("api.")) return markRaw(ApiStepConfig);
  if (stepType?.startsWith("file.")) return markRaw(FileStepConfig);
  if (stepType?.startsWith("ai.")) return markRaw(AiStepConfig);
  return markRaw(ControlStepConfig);
}

function deleteSelected() {
  if (!selectedNode.value) return;
  const id = selectedNode.value.id;
  /* Vue Flow Node/Edge — глубокие дженерики; filter через узкий тип, без рекурсии TS */
  nodes.value = (nodes.value as unknown as { id: string }[]).filter((n) => n.id !== id) as Node[];
  edges.value = (edges.value as unknown as { source: string; target: string }[]).filter(
    (e) => e.source !== id && e.target !== id,
  ) as Edge[];
  selectedNode.value = null;
}

function duplicateSelected() {
  if (!selectedNode.value) return;
  const orig = selectedNode.value;
  const dup = {
    ...(orig as unknown as Record<string, unknown>),
    id: `n_${Date.now()}`,
    position: { x: orig.position.x + 40, y: orig.position.y + 40 },
    data: JSON.parse(JSON.stringify(orig.data)),
  };
  addNodes([dup as unknown as Node]);
}

const generatedCode = computed(() => recorderCodeOverride.value ?? buildPython());

watch(showCode, (open) => {
  if (!open) serverCompiledPython.value = null;
});

/** Узкий тип рёбер — без глубоких дженериков Vue Flow (vue-tsc «excessively deep»). */
type _BuilderEdge = { source: string; target: string; sourceHandle?: string | null };

function buildPython(): string {
  const all = getNodes.value;
  const edgeList = edges.value as _BuilderEdge[];
  const byId = new Map(all.map((n) => [n.id, n]));

  function firstOutgoing(sourceId: string): string | null {
    const outs = edgeList.filter((e) => e.source === sourceId);
    if (outs.length === 0) return null;
    return outs[0].target;
  }

  function outgoingByHandle(sourceId: string, handle: string): string | null {
    const e = edgeList.find(
      (ed) => ed.source === sourceId && String(ed.sourceHandle ?? "") === handle,
    );
    return e ? e.target : null;
  }

  const emitted = new Set<string>();

  function emitStepLine(n: Node): string {
    const data = n.data as Record<string, unknown>;
    const cfg = (data.config || {}) as Record<string, unknown>;
    const lbl = (data.label as string) || (data.stepType as string) || "";
    const pad = "    ";
    const st = data.stepType as string;
    switch (st) {
      case "browser.goto":
        return `${pad}# ${lbl}\n${pad}await page.goto(${emitUrlOrSelectorArg(cfg)})`;
      case "browser.click":
        return `${pad}# ${lbl}\n${pad}await page.click(${JSON.stringify(cfg.url || "")})`;
      case "browser.fill":
        return `${pad}# ${lbl}\n${pad}await page.fill(${JSON.stringify(cfg.url || "")}, ${emitFillValueExpr(cfg)})`;
      case "browser.press":
        return `${pad}# ${lbl}\n${pad}await page.keyboard.press(${JSON.stringify(keyboardKeyLiteral(String(cfg.key ?? "Enter")))})`;
      case "browser.select_option": {
        const sel = JSON.stringify(cfg.url || "");
        const om = String(cfg.option_mode ?? "value")
          .trim()
          .toLowerCase();
        const ov = JSON.stringify(cfg.option_value ?? "");
        if (om === "label") {
          return `${pad}# ${lbl}\n${pad}await page.select_option(${sel}, label=${ov})`;
        }
        return `${pad}# ${lbl}\n${pad}await page.select_option(${sel}, value=${ov})`;
      }
      case "browser.upload":
        return `${pad}# ${lbl}\n${pad}await page.set_input_files(${JSON.stringify(cfg.url || "")}, files=${JSON.stringify(cfg.path || "")})`;
      case "browser.download": {
        const sp = JSON.stringify(cfg.path || "/tmp/download.bin");
        const cs = JSON.stringify(cfg.url || "");
        return (
          `${pad}# ${lbl}\n` +
          `${pad}async with page.expect_download() as _dl_info:\n` +
          `${pad}    await page.click(${cs})\n` +
          `${pad}_download = await _dl_info.value\n` +
          `${pad}await _download.save_as(${sp})`
        );
      }
      case "browser.wait":
        return `${pad}# ${lbl}\n${pad}await page.wait_for_selector(${JSON.stringify(cfg.url || "")}, timeout=${cfg.timeout || 30000})`;
      case "browser.get_text":
        return `${pad}# ${lbl}\n${pad}${cfg.variable || "text"} = await page.inner_text(${JSON.stringify(cfg.url || "")})`;
      case "browser.screenshot":
        return `${pad}# ${lbl}\n${pad}await page.screenshot(path=${JSON.stringify(cfg.path || "/tmp/screenshot.png")}, full_page=${cfg.full_page ? "True" : "False"})`;
      case "api.get":
        return `${pad}# ${lbl}\n${pad}async with httpx.AsyncClient() as _c:\n${pad}    ${cfg.variable || "resp"} = await _c.get(${JSON.stringify(cfg.url || "")})`;
      case "api.post":
        return `${pad}# ${lbl}\n${pad}async with httpx.AsyncClient() as _c:\n${pad}    ${cfg.variable || "resp"} = await _c.post(${JSON.stringify(cfg.url || "")}, json=${JSON.stringify(cfg.body || {})})`;
      case "file.read_excel":
        return `${pad}# ${lbl}\n${pad}${cfg.variable || "df"} = pd.read_excel(${JSON.stringify(cfg.path || "")})`;
      case "file.write_excel":
        return `${pad}# ${lbl}\n${pad}${cfg.variable || "df"}.to_excel(${JSON.stringify(cfg.path || "")}, index=False)`;
      case "ai.prompt":
        return `${pad}# ${lbl}\n${pad}${cfg.variable || "ai_result"} = await ollama_chat(system_prompt=${JSON.stringify(cfg.system || "")}, user_message=${JSON.stringify(cfg.prompt || "")})`;
      case "ai.browser_agent":
        return `${pad}# ${lbl} (Browser Agent)\n${pad}agent_result = await browser_use_agent.execute_task(task_description=${JSON.stringify(cfg.task || "")}, target_url=${JSON.stringify(cfg.url || "")})`;
      case "control.set_var":
        return `${pad}# ${lbl}\n${pad}${cfg.variable || "var"} = ${JSON.stringify(cfg.value || "")}`;
      case "control.log":
        return `${pad}# ${lbl}\n${pad}if progress_fn: progress_fn(${cfg.progress || 0}, ${JSON.stringify(cfg.message || "")})`;
      case "control.delay":
        return `${pad}# ${lbl}\n${pad}await asyncio.sleep(${cfg.seconds || 1})`;
      default:
        return `${pad}# TODO: ${lbl}\n${pad}pass`;
    }
  }

  function walk(cur: string | null, indent: string): string {
    if (!cur || cur === "end") return "";
    const n = byId.get(cur);
    if (!n) return "";

    if (n.type === "start") {
      const nx = firstOutgoing(cur);
      return walk(nx, indent);
    }

    if (emitted.has(cur)) return "";

    if (n.type === "condition") {
      const data = n.data as Record<string, unknown>;
      const cfg = (data.config || {}) as Record<string, unknown>;
      const expr = String(cfg.expression ?? "True");
      const te =
        outgoingByHandle(cur, "true") ?? outgoingByHandle(cur, "t");
      const fe =
        outgoingByHandle(cur, "false") ?? outgoingByHandle(cur, "f");
      emitted.add(cur);
      let s = `${indent}if (${expr}):\n`;
      s += te ? walk(te, indent + "    ") : `${indent}    pass\n`;
      s += `${indent}else:\n`;
      s += fe ? walk(fe, indent + "    ") : `${indent}    pass\n`;
      return s;
    }

    if (n.type === "loop") {
      const data = n.data as Record<string, unknown>;
      const cfg = (data.config || {}) as Record<string, unknown>;
      const itemsVar = String(cfg.items_variable ?? "items");
      const itemVar = String(cfg.item_variable ?? "item");
      const nx = firstOutgoing(cur);
      emitted.add(cur);
      let s = `${indent}for ${itemVar} in ${itemsVar}:\n`;
      s += nx ? walk(nx, indent + "    ") : `${indent}    pass\n`;
      return s;
    }

    emitted.add(cur);
    const line = emitStepLine(n);
    const outs = edgeList.filter((e) => e.source === cur);
    if (outs.length === 0) return line;
    const next = outs[0].target;
    const rest = walk(next, indent);
    return rest ? `${line}\n\n${rest}` : line;
  }

  let stepsBody = walk("start", "    ");
  if (!stepsBody.trim()) {
    const orphan = all.filter((n) => !["start", "end"].includes(String(n.type)));
    if (orphan.length) {
      stepsBody = orphan.map((n) => emitStepLine(n)).join("\n\n");
    }
  }
  const steps = stepsBody.trim() ? stepsBody : "    pass";

  const varLines = scenarioVariables.value
    .map((v) => `    ${v.name} = ${JSON.stringify(v.default_value)}  # ${v.description}`)
    .join("\n") || "    pass";

  const nonBound = all.filter((n) => !["start", "end"].includes(String(n.type)));
  const slug =
    scenarioTitle.value.toLowerCase().replace(/[^a-z0-9]/g, "_").replace(/_+/g, "_").replace(/^_|_$/, "") ||
    "scenario";
  const needBrowser = nonBound.some((n) => ((n.data as Record<string, unknown>).stepType || "").toString().startsWith("browser."));
  const needHttpx = nonBound.some((n) => ((n.data as Record<string, unknown>).stepType || "").toString().startsWith("api."));
  const needPd = nonBound.some((n) => ((n.data as Record<string, unknown>).stepType || "").toString().startsWith("file."));
  const needAi = nonBound.some((n) => (n.data as Record<string, unknown>).stepType === "ai.prompt");
  const needAgent = nonBound.some((n) => (n.data as Record<string, unknown>).stepType === "ai.browser_agent");
  const imports = [
    "import asyncio",
    needHttpx ? "import httpx" : "",
    needPd ? "import pandas as pd" : "",
    needBrowser ? "from app.services.browser_scenario import BrowserScenario" : "",
    needAi ? "from app.services.ollama_client import ollama_chat" : "",
    needAgent ? "from app.services.browser_use_agent import browser_use_agent" : "",
  ].filter(Boolean).join("\n");

  const slugSafe = slug || "scenario";
  const clsName = /^[a-zA-Z_]/.test(slugSafe)
    ? `BuilderScenario_${slugSafe}`
    : `BuilderScenario_scn_${slugSafe}`;

  const indentExtra = (block: string, spaces: number) => {
    const pad = " ".repeat(spaces);
    return block
      .split("\n")
      .map((line) => (line.trim() ? pad + line : line))
      .join("\n");
  };

  if (needBrowser) {
    return `"""
Сценарий: ${scenarioTitle.value}
Тип: ${scenarioType.value}
Создан: SmartLMS Конструктор
"""
${imports}


class ${clsName}(BrowserScenario):
    async def execute(self, page, celery_task, **kwargs) -> dict:
        """${scenarioTitle.value}"""
        progress_fn = kwargs.get("progress_fn")

        # Переменные
${indentExtra(varLines, 4)}

        # Шаги
${indentExtra(steps, 4)}

        if progress_fn:
            progress_fn(100, "Завершено")
        return {"status": "success"}
`;
  }

  return `"""
Сценарий: ${scenarioTitle.value}
Тип: ${scenarioType.value}
Создан: SmartLMS Конструктор
"""
${imports}


async def run_${slugSafe}(body: dict, progress_fn=None) -> dict:
    """${scenarioTitle.value}"""

    # Переменные
${varLines}

    # Шаги
${steps}

    if progress_fn:
        progress_fn(100, "Завершено")
    return {"status": "success"}
`;
}

async function validateCode() {
  validating.value = true;
  try {
    securityReport.value = await builderValidateCode(generatedCode.value);
  } finally {
    validating.value = false;
  }
}

async function compareWithServer() {
  compilingServer.value = true;
  try {
    const definitionJson = {
      nodes: nodes.value,
      edges: edges.value,
      variables: scenarioVariables.value,
    };
    const res = await builderCompile({
      definition_json: definitionJson as Record<string, unknown>,
      title: scenarioTitle.value,
      scenario_type: scenarioType.value,
    });
    serverCompiledPython.value = res.python;
    if (res.python === codeFromGraph.value) {
      showMsg("Код на сервере совпадает с локальной генерацией по графу", "success");
    } else {
      showMsg("Ответ сервера отличается от локальной генерации по графу — см. блок ниже", "warning");
    }
  } catch (e: unknown) {
    showMsg(e instanceof Error ? e.message : "Не удалось запросить компиляцию на сервере", "error");
  } finally {
    compilingServer.value = false;
  }
}

function downloadCode() {
  const blob = new Blob([generatedCode.value], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  const fn =
    currentSlug.value?.replace(/[^a-z0-9_-]/gi, "_") ||
    scenarioTitle.value.toLowerCase().replace(/[^a-z0-9]/g, "_");
  a.download = `${fn || "scenario"}.py`;
  a.click();
  URL.revokeObjectURL(url);
}

function resetCanvasToDefault() {
  nodes.value = [
    {
      id: "start",
      type: "start",
      position: { x: 250, y: 60 },
      data: { label: "Начало" },
      deletable: false,
    } as Node,
    {
      id: "end",
      type: "end",
      position: { x: 250, y: 480 },
      data: { label: "Конец" },
      deletable: false,
    } as Node,
  ];
  triggerRef(nodes);
  edges.value = [];
  scenarioVariables.value = [];
}

const savedScenarios = ref<BuilderScenarioItem[]>([]);
const savedListLoading = ref(false);
const savedSearch = ref("");
const showOpenSlugDialog = ref(false);
const openSlugValue = ref("");

function computeScenarioSnapshot(): string {
  return JSON.stringify({
    t: scenarioTitle.value,
    st: scenarioType.value,
    n: nodes.value,
    e: edges.value,
    v: scenarioVariables.value,
  });
}
const savedStateBaseline = ref("");
function captureBaseline() {
  savedStateBaseline.value = computeScenarioSnapshot();
}
const isDirty = computed(() => savedStateBaseline.value !== computeScenarioSnapshot());

const filteredSavedScenarios = computed(() => {
  const q = savedSearch.value.trim().toLowerCase();
  if (!q) return savedScenarios.value;
  return savedScenarios.value.filter(
    (s) =>
      s.slug.toLowerCase().includes(q) ||
      s.title.toLowerCase().includes(q) ||
      (s.scenario_type || "").toLowerCase().includes(q),
  );
});

function formatSavedDate(iso: string | null): string {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" }).format(d);
  } catch {
    return iso.slice(0, 16);
  }
}

async function refreshSavedList() {
  savedListLoading.value = true;
  try {
    savedScenarios.value = await builderList();
  } catch (e: unknown) {
    showMsg(e instanceof Error ? e.message : "Не удалось загрузить список сценариев", "error");
  } finally {
    savedListLoading.value = false;
  }
}

async function openSavedScenario(slug: string) {
  if (isDirty.value && !window.confirm("Есть несохранённые изменения. Открыть другой сценарий?")) {
    return;
  }
  await router.replace({ path: route.path, query: { ...route.query, slug } });
}

function submitOpenSlug() {
  const s = openSlugValue.value.trim();
  if (!s) {
    showMsg("Укажите slug", "warning");
    return;
  }
  showOpenSlugDialog.value = false;
  void openSavedScenario(s);
  openSlugValue.value = "";
}

function confirmNewScenario() {
  if (isDirty.value && !window.confirm("Есть несохранённые изменения. Создать новый сценарий?")) {
    return;
  }
  void startNewScenario();
}

async function startNewScenario() {
  recorderCodeOverride.value = null;
  expectedUpdatedAt.value = null;
  currentSlug.value = null;
  scenarioTitle.value = "Новый сценарий";
  resetCanvasToDefault();
  if (scenarioType.value === "browser" || scenarioType.value === "hybrid") {
    scenarioVariables.value = getDefaultAuthVariables();
  }
  await router.replace({ path: route.path, query: { ...route.query, slug: undefined } });
  captureBaseline();
}

function duplicateScenario() {
  const base = scenarioTitle.value.trim() || "Сценарий";
  scenarioTitle.value = `${base} (копия)`;
  currentSlug.value = null;
  expectedUpdatedAt.value = null;
  void router.replace({ path: route.path, query: { ...route.query, slug: undefined } });
}

async function confirmDeleteScenario() {
  const slug = currentSlug.value;
  if (!slug) return;
  if (!window.confirm(`Удалить сценарий «${slug}» из базы? Это действие необратимо.`)) return;
  try {
    await builderDelete(slug);
    showMsg("Сценарий удалён", "success");
    await refreshSavedList();
    await startNewScenario();
  } catch (e: unknown) {
    showMsg(e instanceof Error ? e.message : "Не удалось удалить", "error");
  }
}

/** Снятие guard при размонтировании (надёжнее onBeforeRouteLeave при кешировании deps Vite). */
let unregisterLeaveGuard: (() => void) | undefined;

onMounted(() => {
  captureBaseline();
  void refreshSavedList();

  unregisterLeaveGuard = router.beforeEach((to, from) => {
    if (from.name !== "scenario-builder") return true;
    if (to.name === "scenario-builder") return true;
    if (!isDirty.value) return true;
    return window.confirm("Есть несохранённые изменения. Покинуть страницу?");
  });
});

onUnmounted(() => {
  unregisterLeaveGuard?.();
});

watch(isDirty, (d) => {
  if (typeof window === "undefined") return;
  window.onbeforeunload = d ? () => "" : null;
});

async function loadRecorderDraftFromQuery() {
  const sid = route.query.recorderSession;
  if (!sid || typeof sid !== "string") return;
  isApplyingRecorderDraft.value = true;
  try {
    const d = await getRecorderBuilderDraft(sid);
    scenarioTitle.value = d.title;
    if (d.scenario_type === "api" || d.scenario_type === "browser" || d.scenario_type === "hybrid") {
      scenarioType.value = d.scenario_type;
    }
    const def = d.definition_json as {
      nodes?: Node[];
      edges?: Edge[];
      variables?: ScenarioBuilderVariable[];
    };
    if (Array.isArray(def.nodes) && def.nodes.length) {
      nodes.value = def.nodes as Node[];
      triggerRef(nodes);
    }
    if (Array.isArray(def.edges)) {
      edges.value = def.edges as Edge[];
    }
    if (Array.isArray(def.variables)) {
      scenarioVariables.value = def.variables;
    }
    recorderCodeOverride.value = d.compiled_python;
    recorderDraftGuardUntil = Date.now() + 1200;
    showMsg(
      "Загружен черновик из рекордера. При изменении графа сбрасывается привязка к коду записи — далее используется код с холста.",
      "info",
    );
    captureBaseline();
    await router.replace({ path: route.path, query: {} });
  } catch (e: unknown) {
    showMsg(e instanceof Error ? e.message : "Не удалось загрузить черновик рекордера", "error");
  } finally {
    isApplyingRecorderDraft.value = false;
  }
}

watch(
  () => [nodes.value, edges.value],
  () => {
    if (isApplyingRecorderDraft.value) return;
    if (Date.now() < recorderDraftGuardUntil) return;
    if (recorderCodeOverride.value) recorderCodeOverride.value = null;
  },
  { deep: true },
);

watch(
  () => route.query.recorderSession,
  (sid) => {
    if (sid && typeof sid === "string") void loadRecorderDraftFromQuery();
  },
  { immediate: true },
);

async function loadBuilderScenarioBySlug(slug: string) {
  if (route.query.recorderSession) return;
  loadingBuilderScenario.value = true;
  try {
    const d = await builderLoad(slug);
    scenarioTitle.value = d.title;
    if (d.scenario_type === "api" || d.scenario_type === "browser" || d.scenario_type === "hybrid") {
      scenarioType.value = d.scenario_type;
    }
    const def = (d.definition_json || {}) as {
      nodes?: Node[];
      edges?: Edge[];
      variables?: ScenarioBuilderVariable[];
    };
    isApplyingRecorderDraft.value = true;
    try {
      currentSlug.value = slug;
      if (Array.isArray(def.nodes) && def.nodes.length) {
        nodes.value = def.nodes as Node[];
        triggerRef(nodes);
        recorderCodeOverride.value = null;
        edges.value = Array.isArray(def.edges) ? (def.edges as Edge[]) : [];
        scenarioVariables.value = Array.isArray(def.variables) ? def.variables : [];
      } else {
        resetCanvasToDefault();
        recorderCodeOverride.value = d.compiled_python || null;
        recorderDraftGuardUntil = Date.now() + 1200;
      }
      expectedUpdatedAt.value = d.updated_at;
      showMsg(`Загружен сценарий «${d.title}»`, "success");
      captureBaseline();
    } finally {
      isApplyingRecorderDraft.value = false;
    }
  } catch (e: unknown) {
    expectedUpdatedAt.value = null;
    showMsg(e instanceof Error ? e.message : "Не удалось загрузить сценарий", "error");
  } finally {
    loadingBuilderScenario.value = false;
  }
}

watch(
  () => route.query.slug,
  async (raw) => {
    const slug = typeof raw === "string" ? raw : Array.isArray(raw) ? raw[0] : undefined;
    if (!slug) {
      expectedUpdatedAt.value = null;
      currentSlug.value = null;
      return;
    }
    if (route.query.recorderSession) return;
    await loadBuilderScenarioBySlug(slug);
  },
  { immediate: true },
);

async function saveScenario() {
  saving.value = true;
  try {
    const derived =
      scenarioTitle.value.toLowerCase().replace(/[^a-z0-9]/g, "-").replace(/-+/g, "-").replace(/^-|-$/, "") ||
      "builder-scenario";
    const slug = currentSlug.value ?? derived;
    const definitionJson = {
      nodes: nodes.value,
      edges: edges.value,
      variables: scenarioVariables.value,
    };
    const savePayload: BuilderSavePayload = {
      slug,
      title: scenarioTitle.value,
      scenario_type: scenarioType.value,
      category: "orchestrator",
      definition_json: definitionJson as Record<string, unknown>,
      compiled_python: generatedCode.value,
    };
    if (expectedUpdatedAt.value) {
      savePayload.expected_updated_at = expectedUpdatedAt.value;
    }
    const result = await builderSave(savePayload);
    expectedUpdatedAt.value = result.updated_at;
    currentSlug.value = result.slug;
    await router.replace({ path: route.path, query: { ...route.query, slug: result.slug } });
    void refreshSavedList();
    captureBaseline();
    if (result.security_warnings.length) {
      showMsg(`Сохранено. Предупреждения безопасности: ${result.security_warnings.length}`, "warning");
    } else {
      showMsg(`Сценарий «${result.title}» сохранён! Slug: ${result.slug}`, "success");
    }
  } catch (e: unknown) {
    showMsg(e instanceof Error ? e.message : "Ошибка сохранения", "error");
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
.builder-layout {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: calc(100vh - var(--slms-header-height, 3rem));
  overflow: hidden;
}
/* Поверх холста Vue Flow (иначе клики могут уходить на pane под тулбаром при flex-переполнении) */
.builder-toolbar {
  position: relative;
  z-index: 6;
  background: rgb(var(--v-theme-surface));
  border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
  flex-shrink: 0;
}
.builder-body {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  position: relative;
  z-index: 1;
}
.builder-saved-panel {
  width: 240px;
  min-width: 240px;
  background: rgb(var(--v-theme-surface));
  border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}
.saved-panel-header { background: rgba(var(--v-theme-surface-variant), 0.35); flex-shrink: 0; }
/* VInput по умолчанию flex: 1 1 auto — в колонке поле поиска растягивалось на всю высоту панели */
.builder-panel-search-field { flex: 0 0 auto !important; }
.saved-panel-list { flex: 1; overflow-y: auto; min-height: 0; }
.builder-title-field { max-width: 280px; font-weight: 600; }
.builder-palette { width: 260px; min-width: 260px; background: rgb(var(--v-theme-surface)); border-right: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); display: flex; flex-direction: column; transition: width .15s; flex-shrink: 0; }
.builder-palette.collapsed { width: 40px; min-width: 40px; }
.palette-header { background: rgba(var(--v-theme-surface-variant), .4); flex-shrink: 0; }
.palette-recipe { flex-shrink: 0; }
.palette-items { overflow-y: auto; flex: 1; padding-bottom: 8px; }
.palette-group-title {
  background: rgba(var(--v-theme-surface-variant), 0.35);
  flex-shrink: 0;
  margin-top: 4px;
  border-radius: var(--slms-radius-sm, 4px) var(--slms-radius-sm, 4px) 0 0;
}
.palette-item { display: flex; align-items: center; padding: 6px 10px; cursor: grab; border-radius: var(--slms-radius-md, 6px); margin: 2px 6px; transition: background .12s; }
.palette-item:hover { background: rgba(var(--v-theme-primary), .07); }
.builder-canvas {
  flex: 1;
  min-height: 0;
  position: relative;
  overflow: hidden;
  isolation: isolate;
}
.builder-config-panel { width: 300px; min-width: 300px; background: rgb(var(--v-theme-surface)); border-left: 1px solid rgba(var(--v-border-color), var(--v-border-opacity)); display: flex; flex-direction: column; flex-shrink: 0; }
.config-header { background: rgba(var(--v-theme-surface-variant), .4); flex-shrink: 0; }
.config-body { overflow-y: auto; flex: 1; }
.slide-panel-enter-active, .slide-panel-leave-active { transition: transform .15s, opacity .15s; }
.slide-panel-enter-from, .slide-panel-leave-to { transform: translateX(20px); opacity: 0; }
.font-mono { font-family: "Fira Code", "Cascadia Code", monospace !important; }
</style>
