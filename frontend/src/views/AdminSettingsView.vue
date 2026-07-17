<template>
  <SlmsAppLayout title="Настройки" @logout="logout">
    <v-container fluid class="slms-page admin-settings-page">
      <SlmsPageHeader title="Параметры приложения">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0 max-width-text">
          Значения хранятся в базе и подставляются вместо умолчаний из окружения (<code class="text-body-2">smartlms/.env</code>).
          Изменения действуют для всех пользователей. Ключи <code class="text-body-2">sco_*</code> — в разделе СЦО.
        </p>
      </SlmsPageHeader>

      <v-card variant="outlined" class="mb-4 pa-4 rounded-lg slms-settings-sco-card" rounded="lg">
        <div class="d-flex flex-wrap align-center justify-space-between ga-3">
          <div>
            <div class="text-subtitle-1 font-weight-medium mb-1">
              Модуль СЦО
            </div>
            <p class="text-body-2 text-medium-emphasis mb-0">
              Выгрузки, фильтры и параметры <span class="font-weight-medium">sco_*</span>
            </p>
          </div>
          <v-btn color="primary" variant="tonal" :to="{ name: 'sco-settings' }" prepend-icon="mdi-chart-box-outline">
            Настройки СЦО
          </v-btn>
        </div>
      </v-card>

      <v-alert v-if="err" type="error" class="mb-4" density="compact" closable @click:close="err = ''">
        {{ err }}
      </v-alert>
      <v-alert v-if="okMsg" type="success" class="mb-4" density="compact" closable @click:close="okMsg = ''">
        {{ okMsg }}
      </v-alert>

      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4 rounded" />

      <template v-else>
        <v-card variant="outlined" class="mb-4 rounded-lg slms-settings-toolbar" rounded="lg">
          <v-card-text class="d-flex flex-column flex-md-row flex-wrap ga-3 align-stretch align-md-center pa-4">
            <v-text-field
              v-model="search"
              density="compact"
              variant="outlined"
              hide-details
              clearable
              prepend-inner-icon="mdi-magnify"
              label="Поиск по названию или ключу"
              class="flex-grow-1"
              style="min-width: 200px; max-width: 420px"
            />
            <v-spacer class="d-none d-md-block" />
            <div class="d-flex flex-wrap ga-2">
              <SlmsBtn
                :loading="savingBulk"
                :disabled="!dirtyCount"
                color="primary"
                prepend-icon="mdi-content-save-all"
                @click="saveAllDirty"
              >
                Сохранить изменения ({{ dirtyCount }})
              </SlmsBtn>
              <SlmsBtn variant="tonal" prepend-icon="mdi-restore" :disabled="!dirtyCount" @click="revertDrafts">
                Сбросить черновики
              </SlmsBtn>
            </div>
          </v-card-text>
        </v-card>

        <v-tabs
          v-model="activeTab"
          color="primary"
          class="mb-4 slms-settings-tabs"
          show-arrows
          density="compact"
        >
          <v-tab v-for="g in tabGroups" :key="g.label" :value="g.label" class="text-none">
            <span class="d-inline-flex align-center ga-2">
              <v-icon size="18" :icon="groupIcon(g.label)" />
              {{ g.label }}
              <v-chip v-if="dirtyInGroup(g.label)" size="x-small" color="primary" variant="flat">
                {{ dirtyInGroup(g.label) }}
              </v-chip>
            </span>
          </v-tab>
        </v-tabs>

        <v-window v-model="activeTab">
          <v-window-item v-for="g in tabGroups" :key="`win-${g.label}`" :value="g.label">
            <v-card variant="outlined" rounded="lg" class="slms-settings-group-card">
              <v-card-text class="pa-0">
                <div
                  v-for="row in g.items"
                  :key="row.key"
                  class="slms-settings-row px-4 py-4"
                >
                  <div class="d-flex flex-column flex-lg-row ga-4 align-lg-start">
                    <div class="flex-grow-1" style="min-width: 0">
                      <div class="text-body-1 font-weight-medium">
                        {{ row.label || row.key }}
                      </div>
                      <div class="text-caption text-medium-emphasis font-mono mt-1">
                        {{ row.key }}
                      </div>
                      <p v-if="row.description" class="text-body-2 text-medium-emphasis mt-2 mb-0">
                        {{ row.description }}
                      </p>
                    </div>
                    <div class="slms-settings-controls d-flex flex-column flex-sm-row flex-wrap ga-3 align-sm-end">
                      <template v-if="settingValueType(row) === 'bool'">
                        <v-switch
                          :model-value="draft[row.key] === 'true'"
                          color="primary"
                          density="compact"
                          hide-details
                          inset
                          :label="draft[row.key] === 'true' ? 'Включено' : 'Выключено'"
                          class="mt-0"
                          @update:model-value="setDraft(row.key, $event ? 'true' : 'false')"
                        />
                      </template>
                      <v-text-field
                        v-else-if="settingValueType(row) === 'int'"
                        v-model="draft[row.key]"
                        type="number"
                        :label="shortLabel(row)"
                        density="compact"
                        variant="outlined"
                        hide-details="auto"
                        style="min-width: 200px; max-width: 360px"
                        @update:model-value="markDirty(row.key)"
                      />
                      <v-select
                        v-else-if="row.key === 'ai_llm_provider'"
                        v-model="draft[row.key]"
                        :items="llmProviderItems"
                        item-title="title"
                        item-value="value"
                        :label="shortLabel(row)"
                        density="compact"
                        variant="outlined"
                        hide-details="auto"
                        style="min-width: 220px; max-width: 400px"
                        @update:model-value="markDirty(row.key)"
                      />
                      <v-select
                        v-else-if="row.key === 'orchestrator.default_mode'"
                        v-model="draft[row.key]"
                        :items="browserModeItems"
                        item-title="title"
                        item-value="value"
                        :label="shortLabel(row)"
                        density="compact"
                        variant="outlined"
                        hide-details="auto"
                        style="min-width: 220px; max-width: 400px"
                        @update:model-value="markDirty(row.key)"
                      />
                      <v-text-field
                        v-else
                        v-model="draft[row.key]"
                        :label="shortLabel(row)"
                        :type="secretField(row.key) ? 'password' : 'text'"
                        :autocomplete="secretField(row.key) ? 'new-password' : 'off'"
                        density="compact"
                        variant="outlined"
                        hide-details="auto"
                        style="min-width: 220px; max-width: 480px"
                        @update:model-value="markDirty(row.key)"
                      />
                      <SlmsBtn
                        size="small"
                        variant="tonal"
                        :loading="savingKey === row.key"
                        :disabled="!isDirty(row.key)"
                        @click="saveOne(row)"
                      >
                        Сохранить
                      </SlmsBtn>
                    </div>
                  </div>
                </div>
                <div v-if="!g.items.length" class="pa-8 text-center text-medium-emphasis text-body-2">
                  Нет полей по текущему поиску.
                </div>
              </v-card-text>
              <v-divider />
              <v-card-actions class="pa-4">
                <SlmsBtn
                  color="primary"
                  :loading="savingBulk"
                  :disabled="!dirtyCountInGroup(g.label)"
                  @click="saveGroup(g.label)"
                >
                  Сохранить раздел
                </SlmsBtn>
              </v-card-actions>
            </v-card>
          </v-window-item>
        </v-window>
      </template>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";

import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { apiFetch } from "@/api/client";
import { useLogout } from "@/composables/useLogout";

type SettingRow = {
  key: string;
  value: string;
  valueType?: string;
  value_type?: string;
  label?: string | null;
  groupName?: string | null;
  group_name?: string | null;
  description?: string | null;
};

/** Порядок вкладок (совпадает с бэкендом app_settings_registry._GROUP_ORDER). */
const GROUP_ORDER = [
  "Брендинг",
  "TLS / СДО",
  "Сеть и загрузки",
  "AI / LLM",
  "Журнал и файлы",
  "Celery",
  "Оркестратор",
  "Рекордер",
  "Browser AI",
  "Robin Import",
  "Конструктор",
  "Вебхуки",
  "LDAP / AD",
];

const llmProviderItems = [
  { title: "Ollama (локальный сервер)", value: "ollama" },
  { title: "OpenAI-совместимый API (Chat Completions)", value: "openai_compatible" },
  { title: "DeepSeek (api.deepseek.com)", value: "deepseek" },
  { title: "Groq", value: "groq" },
  { title: "Mistral AI", value: "mistral" },
];

const browserModeItems = [
  { title: "Авто (по SMARTLMS_HEADED_MODE)", value: "auto" },
  { title: "Headless", value: "headless" },
  { title: "С окном (headed)", value: "headed" },
];

const { logout } = useLogout();
const loading = ref(true);
const err = ref("");
const okMsg = ref("");
const items = ref<SettingRow[]>([]);
const draft = reactive<Record<string, string>>({});
const baseline = reactive<Record<string, string>>({});
const dirtyKeys = reactive(new Set<string>());
const savingKey = ref<string | null>(null);
const savingBulk = ref(false);
const search = ref("");
const activeTab = ref<string>(GROUP_ORDER[0] ?? "Брендинг");

function groupIcon(label: string): string {
  const m: Record<string, string> = {
    "Брендинг": "mdi-palette-outline",
    "TLS / СДО": "mdi-shield-lock-outline",
    "Сеть и загрузки": "mdi-web",
    "AI / LLM": "mdi-robot-outline",
    "Журнал и файлы": "mdi-file-document-multiple-outline",
    Celery: "mdi-timer-cog-outline",
    Оркестратор: "mdi-play-network-outline",
    Рекордер: "mdi-record-circle-outline",
    "Browser AI": "mdi-robot-happy-outline",
    "Robin Import": "mdi-import",
    Конструктор: "mdi-puzzle-outline",
    Вебхуки: "mdi-webhook",
    "LDAP / AD": "mdi-domain",
  };
  return m[label] ?? "mdi-cog-outline";
}

function settingValueType(row: SettingRow): string {
  return (row.valueType ?? row.value_type ?? "str").toLowerCase();
}

function secretField(key: string): boolean {
  const k = key.toLowerCase();
  return (
    k.includes("api_key") ||
    k.includes("secret") ||
    k.endsWith("_password") ||
    k.includes("bot_token") ||
    k.includes("webhook_url")
  );
}

function shortLabel(row: SettingRow): string {
  return (row.label || row.key).slice(0, 80);
}

const grouped = computed(() => {
  const map = new Map<string, SettingRow[]>();
  for (const row of items.value) {
    const label = row.groupName ?? row.group_name ?? "Общие";
    if (!map.has(label)) map.set(label, []);
    map.get(label)!.push(row);
  }
  const arr = Array.from(map.entries()).map(([label, list]) => ({ label, items: list }));
  arr.sort((a, b) => {
    const ia = GROUP_ORDER.indexOf(a.label);
    const ib = GROUP_ORDER.indexOf(b.label);
    if (ia === -1 && ib === -1) return a.label.localeCompare(b.label, "ru");
    if (ia === -1) return 1;
    if (ib === -1) return -1;
    return ia - ib;
  });
  return arr;
});

const q = computed(() => search.value.trim().toLowerCase());

const tabGroups = computed(() => {
  const query = q.value;
  return grouped.value
    .map((g) => {
      if (!query) return g;
      const filtered = g.items.filter((row) => {
        const hay = `${row.key} ${row.label ?? ""} ${row.description ?? ""}`.toLowerCase();
        return hay.includes(query);
      });
      return { label: g.label, items: filtered };
    })
    .filter((g) => g.items.length > 0 || !query);
});

function normalizeRow(r: SettingRow): SettingRow {
  return {
    ...r,
    valueType: r.valueType ?? r.value_type,
    groupName: r.groupName ?? r.group_name ?? null,
  };
}

function setDraft(key: string, v: string) {
  draft[key] = v;
  dirtyKeys.add(key);
}

function markDirty(key: string) {
  dirtyKeys.add(key);
}

function isDirty(key: string): boolean {
  return dirtyKeys.has(key) && (draft[key] ?? "") !== (baseline[key] ?? "");
}

const dirtyCount = computed(() =>
  [...dirtyKeys].filter((k) => (draft[k] ?? "") !== (baseline[k] ?? "")).length,
);

function dirtyInGroup(label: string): number {
  const g = grouped.value.find((x) => x.label === label);
  if (!g) return 0;
  return g.items.filter((row) => isDirty(row.key)).length;
}

function dirtyCountInGroup(label: string): number {
  const g = tabGroups.value.find((x) => x.label === label);
  if (!g) return 0;
  return g.items.filter((row) => isDirty(row.key)).length;
}

function revertDrafts() {
  for (const key of dirtyKeys) {
    draft[key] = baseline[key] ?? "";
  }
  dirtyKeys.clear();
}

async function load() {
  err.value = "";
  loading.value = true;
  try {
    const data = await apiFetch<{ items: SettingRow[] }>("/api/admin/settings");
    items.value = (data.items || []).map(normalizeRow);
    dirtyKeys.clear();
    for (const row of items.value) {
      const v = row.value ?? "";
      draft[row.key] = v;
      baseline[row.key] = v;
    }
    if (!tabGroups.value.some((t) => t.label === activeTab.value) && tabGroups.value[0]) {
      activeTab.value = tabGroups.value[0].label;
    }
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Не удалось загрузить настройки";
  } finally {
    loading.value = false;
  }
}

async function saveOne(row: SettingRow) {
  const key = row.key;
  err.value = "";
  okMsg.value = "";
  savingKey.value = key;
  try {
    let value = draft[key] ?? "";
    if (settingValueType(row) === "int") {
      value = String(value).trim();
    }
    const updated = await apiFetch<SettingRow>(`/api/admin/settings/${encodeURIComponent(key)}`, {
      method: "PUT",
      json: { value },
    });
    const u = normalizeRow(updated);
    const ix = items.value.findIndex((x) => x.key === key);
    if (ix >= 0) items.value[ix] = { ...items.value[ix], ...u };
    draft[key] = u.value ?? "";
    baseline[key] = u.value ?? "";
    dirtyKeys.delete(key);
    okMsg.value = `Сохранено: ${row.label || key}`;
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка сохранения";
  } finally {
    savingKey.value = null;
  }
}

async function saveKeys(keys: string[]) {
  const toSave = keys.filter((k) => (draft[k] ?? "") !== (baseline[k] ?? ""));
  for (const key of toSave) {
    const row = items.value.find((x) => x.key === key);
    if (row) await saveOne(row);
  }
}

async function saveGroup(label: string) {
  const g = grouped.value.find((x) => x.label === label);
  if (!g) return;
  savingBulk.value = true;
  err.value = "";
  okMsg.value = "";
  try {
    const keys = g.items.map((r) => r.key).filter((k) => isDirty(k));
    await saveKeys(keys);
    okMsg.value = `Сохранено полей: ${keys.length}`;
  } finally {
    savingBulk.value = false;
  }
}

async function saveAllDirty() {
  const keys = [...dirtyKeys].filter((k) => (draft[k] ?? "") !== (baseline[k] ?? ""));
  if (!keys.length) return;
  savingBulk.value = true;
  err.value = "";
  okMsg.value = "";
  try {
    await saveKeys(keys);
    okMsg.value = `Сохранено полей: ${keys.length}`;
  } finally {
    savingBulk.value = false;
  }
}

watch(tabGroups, (tabs) => {
  if (tabs.length && !tabs.some((t) => t.label === activeTab.value)) {
    activeTab.value = tabs[0].label;
  }
});

onMounted(() => {
  void load();
});
</script>

<style scoped>
.admin-settings-page {
  max-width: 1100px;
  margin-left: auto;
  margin-right: auto;
}

.max-width-text {
  max-width: 52rem;
}

.font-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 0.75rem;
}

.slms-settings-sco-card {
  border-color: rgba(var(--v-theme-primary), 0.22);
  background: linear-gradient(
    135deg,
    rgba(var(--v-theme-primary), 0.06) 0%,
    rgba(var(--v-theme-surface), 1) 48%
  );
}

.slms-settings-toolbar {
  position: sticky;
  top: 72px;
  z-index: 3;
  background: rgb(var(--v-theme-surface));
}

.slms-settings-group-card {
  overflow: hidden;
}

.slms-settings-row + .slms-settings-row {
  border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}

.slms-settings-controls {
  flex-shrink: 0;
}

@media (max-width: 599px) {
  .slms-settings-toolbar {
    top: 64px;
  }
}
</style>
