<template>
  <div>
    <p class="text-body-2 text-medium-emphasis mb-4">
      Параметры выгрузки и фильтров (ключи без префикса в API — в БД хранятся как
      <code class="text-body-2">sco_*</code>). Подключение к серверу отчётов АИХ ИТ для синхронизации СЦО настраивается в
      разделе «Подключения» (тип АИХ ИТ).
    </p>

    <v-card variant="outlined" class="pa-4 mb-4" rounded="lg">
      <div class="d-flex flex-wrap align-center ga-2 mb-2">
        <div class="text-subtitle-2">Рабочие группы на дашбордах</div>
        <v-chip v-if="groupsNewCount > 0" size="small" color="primary" variant="flat"> Новых: {{ groupsNewCount }} </v-chip>
      </div>
      <v-alert type="info" variant="tonal" density="compact" class="mb-3">
        Состав рабочих групп на графиках качества: если задан многострочный список
        <code class="text-body-2">quality_dashboard_groups</code>, показываются только эти имена (в заданном порядке).
        Иначе, если в справочнике есть включённые группы, учитываются только они; если справочник пуст или все группы
        отключены — отображаются все группы из загруженных данных (как в legacy SCO).
      </v-alert>
      <v-progress-linear v-if="groupsLoading" indeterminate color="primary" class="mb-2 rounded" />
      <v-alert v-else-if="groupsErr" type="error" density="compact" class="mb-2" closable @click:close="groupsErr = ''">
        {{ groupsErr }}
      </v-alert>
      <div v-else class="d-flex flex-wrap align-center ga-2 mb-3">
        <v-text-field
          v-model="groupSearch"
          density="compact"
          variant="outlined"
          hide-details
          label="Поиск"
          clearable
          style="max-width: 280px"
        />
        <SlmsBtn size="small" :loading="groupsLoading" @click="loadGroups">Обновить список</SlmsBtn>
        <SlmsBtn size="small" color="primary" variant="tonal" :loading="groupsBusy" @click="toggleAllGroups(true)">
          Включить все
        </SlmsBtn>
        <SlmsBtn size="small" variant="tonal" :loading="groupsBusy" @click="toggleAllGroups(false)">Отключить все</SlmsBtn>
        <SlmsBtn
          size="small"
          variant="text"
          :disabled="groupsNewCount === 0"
          :loading="groupsBusy"
          @click="ackGroups"
        >
          Снять пометку «новая»
        </SlmsBtn>
      </div>
      <v-table v-if="!groupsLoading && filteredGroups.length" density="compact" class="sco-groups-table">
        <thead>
          <tr>
            <th>На дашборде</th>
            <th>Имя группы</th>
            <th>Источник</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in filteredGroups" :key="row.name">
            <td style="width: 120px">
              <v-switch
                :model-value="row.enabled"
                density="compact"
                hide-details
                color="primary"
                :disabled="groupsBusy"
                @update:model-value="(v) => setGroupEnabled(row.name, !!v)"
              />
            </td>
            <td>
              <span :class="row.is_new ? 'font-weight-medium' : ''">{{ row.name }}</span>
              <v-chip v-if="row.is_new" size="x-small" class="ml-2" variant="flat" color="primary">new</v-chip>
            </td>
            <td class="text-medium-emphasis text-body-2">{{ row.source || "—" }}</td>
            <td class="text-right" style="width: 72px">
              <v-btn icon="mdi-delete-outline" size="small" variant="text" :disabled="groupsBusy" @click="removeGroup(row.name)" />
            </td>
          </tr>
        </tbody>
      </v-table>
      <p v-else-if="!groupsLoading && !groupsErr" class="text-body-2 text-medium-emphasis mb-0">
        Справочник пуст. Запустите импорт или синхронизацию качества — группы появятся автоматически.
      </p>
    </v-card>

    <v-card variant="outlined" class="pa-4 mb-4" rounded="lg">
      <div class="text-subtitle-2 mb-3">Подключение АИХ ИТ (отчёты СЦО)</div>
      <v-progress-linear v-if="aihitLoading" indeterminate color="primary" class="mb-2 rounded" />
      <v-alert v-else-if="aihitErr" type="error" density="compact" class="mb-2" closable @click:close="aihitErr = ''">
        {{ aihitErr }}
      </v-alert>
      <template v-else-if="aihit">
        <v-alert v-if="aihit.note" type="info" density="compact" variant="tonal" class="mb-3">
          {{ aihit.note }}
        </v-alert>
        <v-table v-if="aihit.base_url || aihit.name" density="compact">
          <tbody>
            <tr v-if="aihit.name">
              <td class="text-medium-emphasis" style="width: 200px">Имя</td>
              <td>{{ aihit.name }}</td>
            </tr>
            <tr>
              <td class="text-medium-emphasis">Хост</td>
              <td class="text-body-2">{{ aihit.base_url || "—" }}</td>
            </tr>
            <tr v-if="aihit.username">
              <td class="text-medium-emphasis">Пользователь</td>
              <td class="text-body-2">{{ aihit.username }}</td>
            </tr>
            <tr>
              <td class="text-medium-emphasis">Источник</td>
              <td>{{ aihit.source === "database" ? "База данных" : "Переменные окружения" }}</td>
            </tr>
            <tr>
              <td class="text-medium-emphasis">По умолчанию</td>
              <td>{{ aihit.is_default ? "Да" : "—" }}</td>
            </tr>
            <tr>
              <td class="text-medium-emphasis">Активно</td>
              <td>{{ aihit.is_active ? "Да" : "Нет" }}</td>
            </tr>
          </tbody>
        </v-table>
        <v-alert v-else type="warning" density="compact" variant="tonal" class="mb-0">
          Не задан хост АИХ ИТ. Добавьте подключение в «Подключения» или задайте переменные
          <code class="text-body-2">sco_aihit_*</code> в .env.
        </v-alert>
        <div class="mt-4 d-flex flex-wrap ga-2">
          <v-btn color="primary" variant="tonal" :to="{ name: 'admin-connections' }"> Управление подключениями </v-btn>
        </div>
      </template>
    </v-card>

    <v-alert v-if="err" type="error" class="mb-3" density="compact" closable @click:close="err = ''">
      {{ err }}
    </v-alert>
    <v-alert v-if="savedMsg" type="success" class="mb-3" density="compact" closable @click:close="savedMsg = ''">
      {{ savedMsg }}
    </v-alert>
    <div class="slms-toolbar">
      <SlmsBtn color="primary" :loading="loading" @click="load">Обновить</SlmsBtn>
      <SlmsBtn :loading="saving" :disabled="loading || !editableKeys.length" @click="save">Сохранить изменения</SlmsBtn>
    </div>
    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3 rounded" />

    <v-card v-if="editableKeys.length" variant="outlined" class="pa-4" rounded="lg">
      <div class="text-subtitle-2 mb-3">Редактируемые параметры</div>
      <div v-for="k in editableKeys" :key="k" class="mb-4">
        <div class="text-caption text-medium-emphasis mb-1">{{ k }}</div>
        <v-textarea
          v-if="isTextareaKey(k)"
          v-model="draft[k]"
          :rows="textareaRows(k)"
          density="compact"
          variant="outlined"
          hide-details
        />
        <v-text-field v-else v-model="draft[k]" density="compact" variant="outlined" hide-details />
      </div>
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import {
  scoDeleteGroup,
  scoGetAihitConnectionStatus,
  scoGetGroups,
  scoGetGroupsNewCount,
  scoGetSettings,
  scoPostGroupsAcknowledge,
  scoPostGroupsToggleAll,
  scoPutGroupEnabled,
  scoPutSettings,
  type ScoAihitConnectionStatus,
  type ScoGroupRegistryRow,
} from "@/api/sco";

/** Многострочные списки из констант СЦО */
const TEXTAREA_KEYS = new Set([
  "filter_sco_services",
  "filter_sco_types",
  "filter_zhed_list",
  "filter_report_path",
  "quality_report_path",
  "dynamics_report_path",
  "timeliness_report_path",
  "quality_dashboard_groups",
]);

const loading = ref(false);
const saving = ref(false);
const err = ref("");
const savedMsg = ref("");
const data = ref<Record<string, string>>({});
const draft = reactive<Record<string, string>>({});

const aihitLoading = ref(true);
const aihitErr = ref("");
const aihit = ref<ScoAihitConnectionStatus | null>(null);

const groupsLoading = ref(false);
const groupsBusy = ref(false);
const groupsErr = ref("");
const groupsList = ref<ScoGroupRegistryRow[]>([]);
const groupsNewCount = ref(0);
const groupSearch = ref("");

const filteredGroups = computed(() => {
  const q = groupSearch.value.trim().toLowerCase();
  if (!q) return groupsList.value;
  return groupsList.value.filter((g) => g.name.toLowerCase().includes(q));
});

const keys = computed(() => Object.keys(data.value).sort());
const editableKeys = computed(() => keys.value.filter((k) => !k.startsWith("connection_")));

function isTextareaKey(k: string): boolean {
  return TEXTAREA_KEYS.has(k);
}

function textareaRows(k: string): number {
  if (k === "quality_dashboard_groups") return 8;
  if (k.includes("filter_") && k.includes("list")) return 8;
  if (k.includes("path")) return 2;
  return 5;
}

function rebuildDraft(from: Record<string, string>) {
  for (const k of Object.keys(draft)) delete draft[k];
  for (const k of Object.keys(from).sort()) {
    if (k.startsWith("connection_")) continue;
    draft[k] = from[k] ?? "";
  }
}

async function loadGroups() {
  groupsErr.value = "";
  groupsLoading.value = true;
  try {
    const [rows, nc] = await Promise.all([scoGetGroups(), scoGetGroupsNewCount()]);
    groupsList.value = rows;
    groupsNewCount.value = nc.count ?? 0;
  } catch (e) {
    groupsErr.value = e instanceof Error ? e.message : "Ошибка загрузки справочника групп";
    groupsList.value = [];
  } finally {
    groupsLoading.value = false;
  }
}

async function setGroupEnabled(name: string, enabled: boolean) {
  groupsBusy.value = true;
  groupsErr.value = "";
  try {
    await scoPutGroupEnabled(name, enabled);
    const row = groupsList.value.find((g) => g.name === name);
    if (row) row.enabled = enabled;
  } catch (e) {
    groupsErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    groupsBusy.value = false;
  }
}

async function toggleAllGroups(enabled: boolean) {
  groupsBusy.value = true;
  groupsErr.value = "";
  try {
    await scoPostGroupsToggleAll(enabled);
    await loadGroups();
  } catch (e) {
    groupsErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    groupsBusy.value = false;
  }
}

async function ackGroups() {
  groupsBusy.value = true;
  groupsErr.value = "";
  try {
    await scoPostGroupsAcknowledge();
    await loadGroups();
  } catch (e) {
    groupsErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    groupsBusy.value = false;
  }
}

async function removeGroup(name: string) {
  if (!confirm(`Удалить «${name}» из справочника?`)) return;
  groupsBusy.value = true;
  groupsErr.value = "";
  try {
    await scoDeleteGroup(name);
    await loadGroups();
  } catch (e) {
    groupsErr.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    groupsBusy.value = false;
  }
}

async function loadAihit() {
  aihitErr.value = "";
  aihitLoading.value = true;
  try {
    aihit.value = await scoGetAihitConnectionStatus();
  } catch (e) {
    aihitErr.value = e instanceof Error ? e.message : "Ошибка загрузки статуса АИХ ИТ";
    aihit.value = null;
  } finally {
    aihitLoading.value = false;
  }
}

async function load() {
  err.value = "";
  loading.value = true;
  try {
    const [r] = await Promise.all([scoGetSettings(), loadAihit(), loadGroups()]);
    data.value = r;
    rebuildDraft(r);
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    loading.value = false;
  }
}

async function save() {
  savedMsg.value = "";
  saving.value = true;
  try {
    const payload: Record<string, string> = {};
    for (const k of editableKeys.value) {
      payload[k] = draft[k] ?? "";
    }
    const r = await scoPutSettings(payload);
    data.value = r;
    rebuildDraft(r);
    savedMsg.value = "Настройки сохранены";
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка сохранения";
  } finally {
    saving.value = false;
  }
}

onMounted(async () => {
  document.title = "СЦО — настройки — SmartLMS";
  await load();
});
</script>
