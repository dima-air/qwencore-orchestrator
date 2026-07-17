<template>
  <SlmsAppLayout title="Каталог ТНК" @logout="logout">
    <v-container fluid class="tnk-catalog slms-page slms-page--wide">
      <SlmsPageHeader
        title="Каталог ТНК"
        subtitle="Импорт и выгрузка Excel, сверка с нормами; при смешении шаблонов см. пояснение ниже."
      />
      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3 rounded" />
      <v-alert v-if="err" type="error" class="mb-3" density="compact">{{ err }}</v-alert>

      <v-alert
        type="info"
        variant="tonal"
        density="compact"
        border="start"
        class="mb-4 tnk-catalog__data-quality"
      >
        <div class="text-body-2">
          <strong>Качество данных и источники.</strong> В репозитории два разных шаблона Excel попадают в один
          тип каталога <code class="text-body-2">sdo</code>:
          <strong>«База данных ТНК СДО»</strong> (колонки: Процесс, Подпроцесс, виды работ, ТНК, количество,
          краткое описание, решение — без «Система»/«Тип» и без «Рабочая группа» в исходнике) и
          <strong>«ТНК+Исполнители»</strong> (лист «ТНК»: Название задачи, Система, Тип, процесс, ТНК, полное
          описание, решение, рабочая группа). При импорте оба набора строк объединяются в одну таблицу; часть
          полей заполняется значениями по умолчанию (например, рабочая группа
          <code class="text-body-2">СЦО-СДО-ЭКС</code>, если колонки не было). Для единого стандарта используйте
          выгрузку Excel из этой страницы и колонки как в файле экспорта; дозаполните:
          <strong>для строк из «Базы СДО»</strong> — рабочую группу и при необходимости полное описание;
          <strong>для строк из «ТНК+Исполнители»</strong> — краткое описание и проверку количества в упаковке.
          Колонка <code class="text-body-2">Тип каталога</code> в Excel не должна путаться с
          <code class="text-body-2">Тип системы</code>.
        </div>
      </v-alert>

      <v-card class="tnk-catalog__shell" flat rounded="lg">
        <v-card-text class="pa-4 pa-md-5 pb-2">
          <div class="tnk-catalog__actions">
            <div class="tnk-catalog__actions-primary">
              <SlmsBtn color="primary" size="small" prepend-icon="mdi-plus" @click="openCreate">
                Добавить
              </SlmsBtn>
              <SlmsBtn
                size="small"
                variant="tonal"
                prepend-icon="mdi-download"
                :disabled="loading"
                @click="downloadExport"
              >
                Excel
              </SlmsBtn>
              <SlmsBtn size="small" variant="tonal" prepend-icon="mdi-file-excel" @click="pickAppendFile">
                Импорт +
              </SlmsBtn>
              <SlmsBtn size="small" variant="tonal" prepend-icon="mdi-file-replace" @click="pickReplaceFile">
                Импорт замена
              </SlmsBtn>
            </div>
            <div class="tnk-catalog__actions-secondary">
              <SlmsBtn
                size="small"
                variant="tonal"
                color="error"
                prepend-icon="mdi-delete-sweep"
                :disabled="selectedIds.length === 0"
                @click="confirmBulkDeleteOpen = true"
              >
                Удалить ({{ selectedIds.length }})
              </SlmsBtn>
              <SlmsBtn
                size="small"
                variant="tonal"
                prepend-icon="mdi-pencil-box-multiple"
                :disabled="selectedIds.length === 0"
                @click="openBulkPatch"
              >
                Правка
              </SlmsBtn>
              <SlmsBtn size="small" variant="text" :disabled="selectedIds.length === 0" @click="clearSelection">
                Снять выбор
              </SlmsBtn>
              <SlmsBtn size="small" variant="text" @click="selectAllFiltered">Все по фильтру</SlmsBtn>
            </div>
          </div>

          <v-divider class="tnk-catalog__divider my-4" />

          <div class="d-flex align-center justify-space-between flex-wrap ga-2 mb-3">
            <h2 class="tnk-catalog__section-title mb-0">Фильтры</h2>
            <div class="d-flex align-center ga-2">
              <v-chip v-if="activeFilterCount > 0" size="small" variant="tonal" color="primary">
                {{ activeFilterCount }} активн.
              </v-chip>
              <SlmsBtn size="small" variant="text" @click="clearFilters">Сбросить</SlmsBtn>
            </div>
          </div>

          <v-row dense class="tnk-catalog__filter-grid">
            <v-col cols="12" md="6" lg="4">
              <v-text-field
                v-model="filters.q"
                label="Поиск по каталогу"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                prepend-inner-icon="mdi-magnify"
                @update:model-value="scheduleLoad"
              />
            </v-col>
            <v-col cols="6" sm="4" lg="2">
              <v-select
                v-model="filters.catalog_type"
                :items="catalogTypeItems"
                label="Тип каталога"
                density="compact"
                variant="outlined"
                hide-details
                @update:model-value="onCatalogTypeChange"
              />
            </v-col>
            <v-col cols="6" sm="4" lg="3">
              <v-autocomplete
                v-model="filters.subprocess_name"
                :items="distinct.subprocess_names"
                label="Подпроцесс"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                @update:model-value="scheduleLoad"
              />
            </v-col>
            <v-col cols="12" sm="4" lg="3">
              <v-autocomplete
                v-model="filters.process_pick"
                :items="distinct.process_names"
                label="Процесс"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                @update:model-value="onProcessFilterChange"
              />
            </v-col>
            <v-col cols="12" md="6" lg="4">
              <v-autocomplete
                v-model="filters.system_pair"
                :items="systemPairItems"
                item-title="title"
                item-value="value"
                return-object
                label="Система и тип"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                @update:model-value="scheduleLoad"
              />
            </v-col>
            <v-col cols="12" sm="6" lg="4">
              <v-autocomplete
                v-model="filters.assignment_pick"
                :items="distinct.assignments"
                label="Рабочая группа"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                @update:model-value="onAssignmentFilterChange"
              />
            </v-col>
            <v-col cols="12" sm="6" lg="4">
              <v-autocomplete
                v-model="filters.work_kind_pick"
                :items="distinct.work_kinds"
                label="Вид работ"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                @update:model-value="onWorkKindFilterChange"
              />
            </v-col>
            <v-col cols="12" md="6" lg="4">
              <v-text-field
                v-model="filters.tnk_name_contains"
                label="Фрагмент наименования ТНК"
                density="compact"
                variant="outlined"
                hide-details
                clearable
                @update:model-value="scheduleLoad"
              />
            </v-col>
          </v-row>
        </v-card-text>

        <v-divider class="border-opacity-100" />

        <div class="tnk-catalog__table-area pa-2 pa-md-3">
          <v-data-table
            :headers="headers"
            :items="items"
            :items-per-page="25"
            :height="tableBodyHeight"
            item-value="id"
            density="compact"
            fixed-header
            class="tnk-catalog__datatable slms-data-table elevation-0"
            no-data-text="Нет строк по фильтру"
          >
            <template #[`header.sel`]>
              <v-checkbox-btn
                :model-value="headerChecked"
                :indeterminate="headerIndeterminate"
                density="compact"
                hide-details
                @update:model-value="toggleHeader"
              />
            </template>
            <template #[`item.sel`]="{ item }">
              <v-checkbox-btn
                :model-value="selectedIds.includes(item.id)"
                density="compact"
                hide-details
                @update:model-value="(v: boolean | null) => toggleSel(item.id, Boolean(v))"
              />
            </template>
            <template #[`item.catalog_type`]="{ item }">
              <span class="tnk-catalog__cell tnk-catalog__cell--tag text-medium-emphasis">{{ item.catalog_type }}</span>
            </template>
            <template #[`item.process_scope`]="{ item }">
              <span class="tnk-catalog__cell" :title="fullProcessScopeTitle(item)">
                {{ formatProcessScope(item) }}
              </span>
            </template>
            <template #[`item.system`]="{ item }">
              <span class="tnk-catalog__cell" :title="formatSystem(item)">{{ formatSystem(item) }}</span>
            </template>
            <template #[`item.work_kind`]="{ item }">
              <span class="tnk-catalog__cell" :title="item.work_kind">{{ item.work_kind }}</span>
            </template>
            <template #[`item.tnk_name`]="{ item }">
              <span class="tnk-catalog__cell" :title="item.tnk_name">{{ item.tnk_name }}</span>
            </template>
            <template #[`item.assignment`]="{ item }">
              <span class="tnk-catalog__cell" :title="item.assignment">{{ item.assignment }}</span>
            </template>
            <template #[`item.pack_quantity`]="{ item }">
              <span class="tnk-catalog__cell tnk-catalog__cell--num">{{ item.pack_quantity }}</span>
            </template>
            <template #[`item.sort_order`]="{ item }">
              <span class="tnk-catalog__cell tnk-catalog__cell--num">{{ item.sort_order }}</span>
            </template>
            <template #[`item.actions`]="{ item }">
              <div class="d-flex align-center justify-end ga-0">
                <SlmsBtn icon="mdi-pencil" variant="text" size="small" @click="openEdit(item)" />
                <SlmsBtn icon="mdi-delete" variant="text" size="small" color="error" @click="askDeleteOne(item)" />
              </div>
            </template>
          </v-data-table>
        </div>
      </v-card>

      <input
        ref="appendInputRef"
        type="file"
        accept=".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        class="d-none"
        @change="onAppendFileChange"
      >
      <input
        ref="replaceInputRef"
        type="file"
        accept=".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        class="d-none"
        @change="onReplaceFileChange"
      >
    </v-container>

    <v-dialog v-model="entryDialog" max-width="720" scrollable>
      <SlmsCard>
        <v-card-title>{{ entryForm.id ? "Редактирование" : "Новая запись" }}</v-card-title>
        <v-card-text class="pt-2">
          <v-row dense>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.catalog_type" label="Тип каталога" density="compact" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.pack_quantity" label="Количество (упаковка)" type="number" density="compact" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.sort_order" label="Порядок" type="number" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-text-field v-model="entryForm.process_name" label="Процесс" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-text-field v-model="entryForm.subprocess_name" label="Подпроцесс" density="compact" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.system_name" label="Система" density="compact" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.system_type" label="Тип системы" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-text-field v-model="entryForm.work_kind" label="Вид работ / задача" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-text-field v-model="entryForm.tnk_name" label="Наименование ТНК" density="compact" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.assignment" label="Рабочая группа" density="compact" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="entryForm.assignee_code_hint" label="Код исполнителя" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-text-field v-model="entryForm.resolution" label="Решение" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-text-field v-model="entryForm.short_description" label="Краткое описание" density="compact" />
            </v-col>
            <v-col cols="12">
              <v-textarea v-model="entryForm.full_description" label="Полное описание" rows="3" density="compact" />
            </v-col>
          </v-row>
        </v-card-text>
        <v-card-actions class="px-4 pb-4">
          <v-spacer />
          <SlmsBtn variant="text" @click="entryDialog = false">Отмена</SlmsBtn>
          <SlmsBtn color="primary" :loading="saving" @click="saveEntry">Сохранить</SlmsBtn>
        </v-card-actions>
      </SlmsCard>
    </v-dialog>

    <v-dialog v-model="bulkDialog" max-width="520">
      <SlmsCard>
        <v-card-title>Массовая правка ({{ selectedIds.length }} строк)</v-card-title>
        <v-card-text class="text-body-2 text-medium-emphasis">
          Заполните только поля, которые нужно изменить у всех выбранных записей. Пустые поля не отправляются.
        </v-card-text>
        <v-card-text class="pt-0">
          <v-text-field v-model="bulkForm.catalog_type" label="Тип каталога" density="compact" class="mb-2" />
          <v-text-field v-model="bulkForm.process_name" label="Процесс" density="compact" class="mb-2" />
          <v-text-field v-model="bulkForm.subprocess_name" label="Подпроцесс" density="compact" class="mb-2" />
          <v-text-field v-model="bulkForm.assignment" label="Рабочая группа" density="compact" class="mb-2" />
          <v-text-field v-model="bulkForm.pack_quantity" label="Количество" type="number" density="compact" class="mb-2" />
          <v-text-field v-model="bulkForm.sort_order" label="Порядок" type="number" density="compact" />
        </v-card-text>
        <v-card-actions class="px-4 pb-4">
          <v-spacer />
          <SlmsBtn variant="text" @click="bulkDialog = false">Отмена</SlmsBtn>
          <SlmsBtn color="primary" :loading="saving" @click="saveBulk">Применить</SlmsBtn>
        </v-card-actions>
      </SlmsCard>
    </v-dialog>

    <SlmsConfirmDialog
      v-model="confirmBulkDeleteOpen"
      title="Удалить выбранные записи?"
      :confirm-text="`Удалить ${selectedIds.length}`"
      :loading="saving"
      @confirm="runBulkDelete"
    >
      Будет удалено строк: {{ selectedIds.length }}. Действие необратимо.
    </SlmsConfirmDialog>

    <SlmsConfirmDialog
      v-model="confirmReplaceOpen"
      title="Полная замена каталога по типу?"
      confirm-text="Заменить"
      confirm-color="error"
      :loading="saving"
      @confirm="runImportReplace"
    >
      Все записи с типом «{{ filters.catalog_type }}» будут удалены, затем загружен файл. Продолжить?
    </SlmsConfirmDialog>

    <SlmsConfirmDialog
      v-model="confirmDeleteOneOpen"
      title="Удалить запись?"
      :loading="saving"
      @confirm="runDeleteOne"
    />

    <v-snackbar v-model="snack">{{ snackText }}</v-snackbar>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from "vue";
import { apiDownloadBlob, apiFetch, apiUpload } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsConfirmDialog from "@/components/SlmsConfirmDialog.vue";
import { useLogout } from "@/composables/useLogout";

type TnkRow = {
  id: string;
  catalog_type: string;
  system_name: string | null;
  system_type: string | null;
  process_name: string;
  subprocess_name: string;
  work_kind: string;
  tnk_name: string;
  assignment: string;
  assignee_code_hint: string | null;
  resolution: string | null;
  short_description: string | null;
  full_description: string | null;
  pack_quantity: number;
  sort_order: number;
};

type DistinctFields = {
  process_names: string[];
  subprocess_names: string[];
  assignments: string[];
  system_pairs: { system_name: string; system_type: string }[];
  work_kinds: string[];
};

type SystemPairItem = { title: string; value: { system_name: string; system_type: string } };

const { logout } = useLogout();
const loading = ref(true);
const saving = ref(false);
const err = ref("");
const items = ref<TnkRow[]>([]);
const selectedIds = ref<string[]>([]);
const appendInputRef = ref<HTMLInputElement | null>(null);
const replaceInputRef = ref<HTMLInputElement | null>(null);
const pendingReplaceFile = ref<File | null>(null);
const tableBodyHeight = ref(480);
const snack = ref(false);
const snackText = ref("");

const catalogTypeItems = ["sdo"];

const filters = reactive({
  catalog_type: "sdo",
  q: "",
  subprocess_name: null as string | null,
  process_pick: null as string | null,
  process_contains: "" as string,
  system_pair: null as SystemPairItem | null,
  assignment_pick: null as string | null,
  assignment_contains: "" as string,
  work_kind_pick: null as string | null,
  work_kind_contains: "" as string,
  tnk_name_contains: "" as string,
});

const distinct = ref<DistinctFields>({
  process_names: [],
  subprocess_names: [],
  assignments: [],
  system_pairs: [],
  work_kinds: [],
});

const systemPairItems = computed<SystemPairItem[]>(() =>
  distinct.value.system_pairs.map((p) => ({
    title: `${p.system_name} (${p.system_type})`,
    value: { system_name: p.system_name, system_type: p.system_type },
  })),
);

const headers = [
  { title: "", key: "sel", width: 40, minWidth: "40px", sortable: false },
  { title: "", key: "actions", width: 84, minWidth: "84px", sortable: false, align: "end" as const },
  { title: "Тип", key: "catalog_type", width: 52, minWidth: "52px", maxWidth: "64px" },
  {
    title: "Процесс / подпроцесс",
    key: "process_scope",
    sortable: false,
    minWidth: "200px",
    maxWidth: "280px",
  },
  { title: "Система", key: "system", sortable: false, minWidth: "120px", maxWidth: "200px" },
  { title: "Вид работ", key: "work_kind", sortable: false, minWidth: "140px", maxWidth: "220px" },
  { title: "ТНК", key: "tnk_name", sortable: false, minWidth: "180px" },
  { title: "Группа", key: "assignment", minWidth: "100px", maxWidth: "140px" },
  { title: "Упак.", key: "pack_quantity", width: 56, minWidth: "56px", align: "end" as const },
  { title: "№", key: "sort_order", width: 44, minWidth: "44px", align: "end" as const },
];

const activeFilterCount = computed(() => {
  let n = 0;
  if (filters.q.trim()) n++;
  if (filters.subprocess_name?.trim()) n++;
  if (filters.process_pick?.trim() || filters.process_contains.trim()) n++;
  if (filters.system_pair) n++;
  if (filters.assignment_pick?.trim() || filters.assignment_contains.trim()) n++;
  if (filters.work_kind_pick?.trim() || filters.work_kind_contains.trim()) n++;
  if (filters.tnk_name_contains.trim()) n++;
  return n;
});

let loadDebounce: ReturnType<typeof setTimeout> | undefined;

const entryDialog = ref(false);
const bulkDialog = ref(false);
const confirmBulkDeleteOpen = ref(false);
const confirmReplaceOpen = ref(false);
const confirmDeleteOneOpen = ref(false);
const deleteOneId = ref<string | null>(null);

const emptyEntryForm = () => ({
  id: "" as string,
  catalog_type: "sdo",
  process_name: "",
  subprocess_name: "",
  system_name: "",
  system_type: "",
  work_kind: "",
  tnk_name: "",
  assignment: "СЦО-СДО-ЭКС",
  assignee_code_hint: "",
  resolution: "",
  short_description: "",
  full_description: "",
  pack_quantity: "1",
  sort_order: "0",
});

const entryForm = reactive(emptyEntryForm());

const bulkForm = reactive({
  catalog_type: "",
  process_name: "",
  subprocess_name: "",
  assignment: "",
  pack_quantity: "",
  sort_order: "",
});

const idsOnPage = computed(() => items.value.map((i) => i.id));
const headerChecked = computed(
  () =>
    idsOnPage.value.length > 0 && idsOnPage.value.every((id) => selectedIds.value.includes(id)),
);
const headerIndeterminate = computed(() => {
  const n = idsOnPage.value.filter((id) => selectedIds.value.includes(id)).length;
  return n > 0 && n < idsOnPage.value.length;
});

function formatSystem(item: TnkRow) {
  const a = (item.system_name || "").trim();
  const b = (item.system_type || "").trim();
  if (!a && !b) return "—";
  if (a && b) return `${a} (${b})`;
  return a || b;
}

/** Одна колонка: при совпадении процесса и подпроцесса не дублируем текст (меньше высоты строк). */
function formatProcessScope(item: TnkRow) {
  const p = (item.process_name || "").trim();
  const s = (item.subprocess_name || "").trim();
  if (!p && !s) return "—";
  if (p === s) return s || p;
  if (!p) return s;
  if (!s) return p;
  return `${p} → ${s}`;
}

function fullProcessScopeTitle(item: TnkRow) {
  const p = (item.process_name || "").trim();
  const s = (item.subprocess_name || "").trim();
  if (p === s) return p || s;
  return [p, s].filter(Boolean).join("\n");
}

function pickAppendFile() {
  appendInputRef.value?.click();
}

function pickReplaceFile() {
  replaceInputRef.value?.click();
}

function onAppendFileChange(ev: Event) {
  const el = ev.target as HTMLInputElement;
  const f = el.files?.[0];
  el.value = "";
  if (f) void onImportAppend(f);
}

function onReplaceFileChange(ev: Event) {
  const el = ev.target as HTMLInputElement;
  const f = el.files?.[0];
  el.value = "";
  if (!f) return;
  pendingReplaceFile.value = f;
  confirmReplaceOpen.value = true;
}

function updateTableHeight() {
  tableBodyHeight.value = Math.max(320, Math.min(720, Math.floor(window.innerHeight - 268)));
}

function buildQuery(): string {
  const params = new URLSearchParams();
  if (filters.catalog_type.trim()) params.set("catalog_type", filters.catalog_type.trim());
  const sp = filters.subprocess_name?.trim();
  if (sp) params.set("subprocess_name", sp);
  const pc = filters.process_contains.trim();
  if (pc) params.set("process_contains", pc);
  if (filters.system_pair) {
    params.set("system_name", filters.system_pair.value.system_name);
    params.set("system_type", filters.system_pair.value.system_type);
  }
  const ac = filters.assignment_contains.trim();
  if (ac) params.set("assignment_contains", ac);
  const wk = filters.work_kind_contains.trim();
  if (wk) params.set("work_kind_contains", wk);
  const tn = filters.tnk_name_contains.trim();
  if (tn) params.set("tnk_name_contains", tn);
  const q = filters.q.trim();
  if (q) params.set("q", q);
  return params.toString();
}

function onProcessFilterChange() {
  filters.process_contains = filters.process_pick?.trim() || "";
  scheduleLoad();
}

function onAssignmentFilterChange() {
  filters.assignment_contains = filters.assignment_pick?.trim() || "";
  scheduleLoad();
}

function onWorkKindFilterChange() {
  filters.work_kind_contains = filters.work_kind_pick?.trim() || "";
  scheduleLoad();
}

function scheduleLoad() {
  if (loadDebounce) clearTimeout(loadDebounce);
  loadDebounce = setTimeout(() => void load(), 320);
}

async function loadDistinct() {
  try {
    const ct = filters.catalog_type.trim() || "sdo";
    distinct.value = await apiFetch<DistinctFields>(`/api/tnk-catalog/distinct-fields?catalog_type=${encodeURIComponent(ct)}`);
  } catch {
    /* второстепенно */
  }
}

async function load() {
  loading.value = true;
  err.value = "";
  try {
    const qs = buildQuery();
    items.value = await apiFetch<TnkRow[]>(`/api/tnk-catalog?${qs}`);
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    loading.value = false;
  }
}

function onCatalogTypeChange() {
  void loadDistinct();
  scheduleLoad();
}

function clearFilters() {
  filters.q = "";
  filters.subprocess_name = null;
  filters.process_pick = null;
  filters.process_contains = "";
  filters.system_pair = null;
  filters.assignment_pick = null;
  filters.assignment_contains = "";
  filters.work_kind_pick = null;
  filters.work_kind_contains = "";
  filters.tnk_name_contains = "";
  void load();
}

function toggleSel(id: string, on: boolean) {
  if (on) {
    if (!selectedIds.value.includes(id)) selectedIds.value = [...selectedIds.value, id];
  } else {
    selectedIds.value = selectedIds.value.filter((x) => x !== id);
  }
}

function toggleHeader(v: boolean | null) {
  const on = Boolean(v);
  const pageIds = idsOnPage.value;
  if (on) {
    const set = new Set(selectedIds.value);
    for (const id of pageIds) set.add(id);
    selectedIds.value = [...set];
  } else {
    const pageSet = new Set(pageIds);
    selectedIds.value = selectedIds.value.filter((id) => !pageSet.has(id));
  }
}

function clearSelection() {
  selectedIds.value = [];
}

function selectAllFiltered() {
  selectedIds.value = items.value.map((i) => i.id);
}

async function downloadExport() {
  err.value = "";
  try {
    const qs = buildQuery();
    const blob = await apiDownloadBlob(`/api/tnk-catalog/export?${qs}`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "tnk-catalog.xlsx";
    a.click();
    URL.revokeObjectURL(url);
    snackText.value = "Файл сохранён";
    snack.value = true;
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  }
}

async function onImportAppend(f: File) {
  const fd = new FormData();
  fd.append("file", f);
  saving.value = true;
  err.value = "";
  try {
    const r = await apiUpload<{ imported: number }>(
      `/api/tnk-catalog/import-excel?catalog_type=${encodeURIComponent(filters.catalog_type)}`,
      fd,
    );
    snackText.value = `Импортировано строк: ${r.imported}`;
    snack.value = true;
    await loadDistinct();
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

async function runImportReplace() {
  const f = pendingReplaceFile.value;
  if (!f) {
    confirmReplaceOpen.value = false;
    return;
  }
  saving.value = true;
  err.value = "";
  try {
    const fd = new FormData();
    fd.append("file", f);
    const r = await apiUpload<{ imported: number }>(
      `/api/tnk-catalog/import-excel?catalog_type=${encodeURIComponent(filters.catalog_type)}&replace=true`,
      fd,
    );
    snackText.value = `Каталог заменён: импортировано ${r.imported} строк`;
    snack.value = true;
    pendingReplaceFile.value = null;
    confirmReplaceOpen.value = false;
    clearSelection();
    await loadDistinct();
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

function openCreate() {
  Object.assign(entryForm, emptyEntryForm());
  entryForm.id = "";
  entryDialog.value = true;
}

function openEdit(item: TnkRow) {
  entryForm.id = item.id;
  entryForm.catalog_type = item.catalog_type;
  entryForm.process_name = item.process_name;
  entryForm.subprocess_name = item.subprocess_name;
  entryForm.system_name = item.system_name || "";
  entryForm.system_type = item.system_type || "";
  entryForm.work_kind = item.work_kind;
  entryForm.tnk_name = item.tnk_name;
  entryForm.assignment = item.assignment;
  entryForm.assignee_code_hint = item.assignee_code_hint || "";
  entryForm.resolution = item.resolution || "";
  entryForm.short_description = item.short_description || "";
  entryForm.full_description = item.full_description || "";
  entryForm.pack_quantity = String(item.pack_quantity);
  entryForm.sort_order = String(item.sort_order);
  entryDialog.value = true;
}

async function saveEntry() {
  saving.value = true;
  err.value = "";
  const body = {
    catalog_type: entryForm.catalog_type.trim(),
    process_name: entryForm.process_name.trim(),
    subprocess_name: entryForm.subprocess_name.trim(),
    work_kind: entryForm.work_kind.trim(),
    tnk_name: entryForm.tnk_name.trim(),
    assignment: entryForm.assignment.trim(),
    system_name: entryForm.system_name.trim() || null,
    system_type: entryForm.system_type.trim() || null,
    assignee_code_hint: entryForm.assignee_code_hint.trim() || null,
    resolution: entryForm.resolution.trim() || null,
    short_description: entryForm.short_description.trim() || null,
    full_description: entryForm.full_description.trim() || null,
    pack_quantity: Math.max(1, parseInt(entryForm.pack_quantity, 10) || 1),
    sort_order: parseInt(entryForm.sort_order, 10) || 0,
  };
  try {
    if (entryForm.id) {
      await apiFetch(`/api/tnk-catalog/${entryForm.id}`, { method: "PATCH", json: body });
      snackText.value = "Запись обновлена";
    } else {
      await apiFetch("/api/tnk-catalog", { method: "POST", json: body });
      snackText.value = "Запись создана";
    }
    snack.value = true;
    entryDialog.value = false;
    await loadDistinct();
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

function openBulkPatch() {
  bulkForm.catalog_type = "";
  bulkForm.process_name = "";
  bulkForm.subprocess_name = "";
  bulkForm.assignment = "";
  bulkForm.pack_quantity = "";
  bulkForm.sort_order = "";
  bulkDialog.value = true;
}

async function saveBulk() {
  const patch: Record<string, string | number> = {};
  if (bulkForm.catalog_type.trim()) patch.catalog_type = bulkForm.catalog_type.trim();
  if (bulkForm.process_name.trim()) patch.process_name = bulkForm.process_name.trim();
  if (bulkForm.subprocess_name.trim()) patch.subprocess_name = bulkForm.subprocess_name.trim();
  if (bulkForm.assignment.trim()) patch.assignment = bulkForm.assignment.trim();
  if (bulkForm.pack_quantity.trim()) {
    patch.pack_quantity = Math.max(1, parseInt(bulkForm.pack_quantity, 10) || 1);
  }
  if (bulkForm.sort_order.trim()) {
    patch.sort_order = parseInt(bulkForm.sort_order, 10) || 0;
  }
  if (Object.keys(patch).length === 0) {
    err.value = "Укажите хотя бы одно поле";
    return;
  }
  saving.value = true;
  err.value = "";
  try {
    const r = await apiFetch<{ updated: number }>("/api/tnk-catalog/bulk-patch", {
      method: "POST",
      json: { ids: selectedIds.value, patch },
    });
    snackText.value = `Обновлено записей: ${r.updated}`;
    snack.value = true;
    bulkDialog.value = false;
    await loadDistinct();
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

async function runBulkDelete() {
  saving.value = true;
  err.value = "";
  try {
    const r = await apiFetch<{ deleted: number }>("/api/tnk-catalog/bulk-delete", {
      method: "POST",
      json: { ids: selectedIds.value },
    });
    snackText.value = `Удалено: ${r.deleted}`;
    snack.value = true;
    confirmBulkDeleteOpen.value = false;
    clearSelection();
    await loadDistinct();
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

function askDeleteOne(item: TnkRow) {
  deleteOneId.value = item.id;
  confirmDeleteOneOpen.value = true;
}

async function runDeleteOne() {
  const id = deleteOneId.value;
  if (!id) {
    confirmDeleteOneOpen.value = false;
    return;
  }
  saving.value = true;
  err.value = "";
  try {
    await apiFetch(`/api/tnk-catalog/${id}`, { method: "DELETE" });
    snackText.value = "Удалено";
    snack.value = true;
    confirmDeleteOneOpen.value = false;
    deleteOneId.value = null;
    selectedIds.value = selectedIds.value.filter((x) => x !== id);
    await loadDistinct();
    await load();
  } catch (e) {
    err.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

watch(confirmReplaceOpen, (open) => {
  if (!open) pendingReplaceFile.value = null;
});

onMounted(() => {
  updateTableHeight();
  window.addEventListener("resize", updateTableHeight);
  void loadDistinct();
  void load();
});

onUnmounted(() => {
  window.removeEventListener("resize", updateTableHeight);
  if (loadDebounce) clearTimeout(loadDebounce);
});
</script>

<style scoped>
.tnk-catalog__shell {
  border: 1px solid var(--sdo-border);
  background: var(--sdo-surface);
  box-shadow: var(--slms-shadow-soft);
}

.tnk-catalog__divider {
  border-color: var(--sdo-border);
  opacity: 1;
}

.tnk-catalog__section-title {
  font-size: 0.6875rem;
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--sdo-text-secondary);
}

.tnk-catalog__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.tnk-catalog__actions-primary,
.tnk-catalog__actions-secondary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

@media (max-width: 960px) {
  .tnk-catalog__actions {
    flex-direction: column;
    align-items: stretch;
  }

  .tnk-catalog__actions-secondary {
    padding-top: 4px;
    border-top: 1px solid var(--sdo-border);
  }
}

.tnk-catalog__filter-grid :deep(.v-field__input) {
  font-size: 0.8125rem;
}

.tnk-catalog__table-area {
  background: var(--sdo-surface-alt);
  border-radius: 0 0 var(--sdo-radius) var(--sdo-radius);
}

.tnk-catalog__datatable :deep(.v-data-table__th) {
  font-size: 0.6875rem !important;
  font-weight: 600 !important;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--sdo-text-secondary) !important;
  white-space: nowrap;
  vertical-align: middle !important;
}

.tnk-catalog__datatable :deep(.v-data-table__td) {
  vertical-align: middle !important;
  padding-top: 6px !important;
  padding-bottom: 6px !important;
}

.tnk-catalog__datatable :deep(.v-data-table__td:last-child),
.tnk-catalog__datatable :deep(th:last-child) {
  padding-right: 8px !important;
}

.tnk-catalog__cell {
  display: block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.8125rem;
  line-height: 1.35;
  color: var(--sdo-text);
}

.tnk-catalog__cell--num {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.tnk-catalog__cell--tag {
  font-size: 0.75rem;
}
</style>
