<template>
  <SlmsAppLayout title="Исполнители ЕСПП" @logout="logout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader title="Исполнители ЕСПП">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Исполнители для сценариев нарядов ЕСПП. Логин и пароль хранятся в открытом виде. Импорт — лист «Исполнители»
          в Excel. Кнопка ниже создаёт в SmartLMS пользователей с теми же логином и паролем (роль labor_user) и
          связывает запись исполнителя с учёткой.
        </p>
      </SlmsPageHeader>
      <v-row class="mb-4" dense>
        <v-col cols="12" md="4">
          <v-text-field
            v-model="searchInput"
            label="Поиск"
            density="compact"
            variant="outlined"
            hide-details
            clearable
            prepend-inner-icon="mdi-magnify"
            @keyup.enter="applyFilters"
          />
        </v-col>
        <v-col cols="12" md="8" class="d-flex align-center ga-3 flex-wrap">
          <SlmsBtn color="primary" @click="applyFilters">Применить</SlmsBtn>
          <SlmsBtn variant="outlined" @click="openCreate">Создать</SlmsBtn>
          <SlmsBtn
            variant="tonal"
            color="secondary"
            :loading="provisioning"
            @click="provisionUsers"
          >
            Пользователи SmartLMS из списка
          </SlmsBtn>
          <SlmsBtn
            variant="tonal"
            color="warning"
            :loading="deduping"
            @click="runDedupe"
          >
            Убрать дубликаты по ФИО
          </SlmsBtn>
          <v-file-input
            v-model="file"
            label="Импорт Excel"
            density="compact"
            variant="outlined"
            hide-details
            prepend-icon="mdi-file-excel"
            class="executors-import-input"
            @update:model-value="onFile"
          />
        </v-col>
      </v-row>

      <v-alert v-if="fetchError" type="error" class="mb-4" density="compact">
        {{ fetchError }}
      </v-alert>
      <v-alert v-if="dedupeMsg" type="success" class="mb-4" density="compact" closable @click:close="dedupeMsg = ''">
        {{ dedupeMsg }}
      </v-alert>

      <v-data-table
        :headers="headers"
        :items="filteredItems"
        :loading="loading"
        :items-per-page="25"
        item-value="id"
        class="slms-data-table elevation-0 rounded-lg border"
        no-data-text="Нет исполнителей"
      >
        <template #[`item.actions`]="{ item }">
          <SlmsBtn size="small" variant="text" @click="openEdit(item)">Изменить</SlmsBtn>
          <SlmsBtn size="small" variant="text" color="error" @click="confirmRemove(item)">Удалить</SlmsBtn>
        </template>
      </v-data-table>

      <v-dialog v-model="dialogOpen" max-width="560" persistent scrollable>
        <v-card>
          <v-card-title>{{ editId ? "Карточка исполнителя" : "Новый исполнитель" }}</v-card-title>
          <v-card-text>
            <p class="text-caption text-medium-emphasis mb-3">
              Как в листе «Исполнители» файла ТНК+Исполнители (hello1.py): ФИО, ID, пол — личные данные; логин/пароль/код —
              учётная запись ЕСПП для нарядов.
            </p>
            <p class="text-subtitle-2 mb-2">Личные данные</p>
            <v-text-field
              v-model="form.display_name"
              label="ФИО (отображаемое имя)"
              density="compact"
              class="mb-2"
            />
            <v-text-field
              v-model="form.source_personnel_id"
              label="ID в Excel (табельный / идентификатор строки)"
              density="compact"
              class="mb-2"
              hint="Для импорта и сопоставления с формами hello1"
              persistent-hint
            />
            <v-text-field
              v-model="form.gender"
              label="Пол (М / Ж)"
              density="compact"
              maxlength="8"
              class="mb-4"
            />
            <p class="text-subtitle-2 mb-2">Учётная запись ЕСПП</p>
            <v-text-field v-model="form.espp_login" label="Логин в ЕСПП" density="compact" class="mb-2" />
            <v-text-field
              v-model="form.espp_password"
              label="Пароль в ЕСПП"
              type="password"
              density="compact"
              class="mb-2"
            />
            <v-text-field
              v-model="form.espp_assignee_code"
              label="Код исполнителя в ЕСПП"
              density="compact"
              class="mb-2"
            />
            <v-textarea v-model="form.notes" label="Заметки" rows="2" density="compact" auto-grow />
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <SlmsBtn variant="text" @click="dialogOpen = false">Отмена</SlmsBtn>
            <SlmsBtn color="primary" :loading="saving" @click="save">Сохранить</SlmsBtn>
          </v-card-actions>
        </v-card>
      </v-dialog>

      <v-dialog v-model="provisionDialogOpen" max-width="520">
        <v-card v-if="provisionResult">
          <v-card-title>Готово</v-card-title>
          <v-card-text>
            <p class="text-body-2">
              Создано: {{ provisionResult.created }}, обновлено: {{ provisionResult.updated }}, связано с
              существующим пользователем (например admin): {{ provisionResult.linked }}.
            </p>
            <v-alert
              v-if="provisionResult.skipped.length"
              type="warning"
              density="compact"
              class="mt-3"
              title="Пропуски"
            >
              <ul class="text-caption ps-4 mb-0">
                <li v-for="(s, i) in provisionResult.skipped" :key="i">
                  {{ s.display_name }}: {{ s.reason }}
                </li>
              </ul>
            </v-alert>
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <SlmsBtn color="primary" @click="closeProvisionDialog">ОК</SlmsBtn>
          </v-card-actions>
        </v-card>
      </v-dialog>

      <v-dialog v-model="confirmRemoveOpen" max-width="400">
        <v-card v-if="removeTarget">
          <v-card-title>Удалить исполнителя?</v-card-title>
          <v-card-text>{{ removeTarget.display_name }}</v-card-text>
          <v-card-actions>
            <v-spacer />
            <SlmsBtn variant="text" @click="confirmRemoveOpen = false">Отмена</SlmsBtn>
            <SlmsBtn color="error" :loading="removing" @click="doRemove">Удалить</SlmsBtn>
          </v-card-actions>
        </v-card>
      </v-dialog>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import { apiFetch, apiUpload } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";

type Row = {
  id: string;
  display_name: string;
  source_personnel_id: string | null;
  gender: string | null;
  espp_login: string;
  espp_password: string;
  espp_assignee_code: string;
  is_active: boolean;
  notes: string | null;
};

const { logout } = useLogout();

const headers = [
  { title: "Имя", key: "display_name" },
  { title: "ID (Excel)", key: "source_personnel_id", width: "100px" },
  { title: "Пол", key: "gender", width: "64px" },
  { title: "Логин ЕСПП", key: "espp_login" },
  { title: "Код", key: "espp_assignee_code" },
  { title: "", key: "actions", sortable: false },
];

const items = ref<Row[]>([]);
const loading = ref(false);
const fetchError = ref("");
const searchInput = ref("");
const searchApplied = ref("");

const dialogOpen = ref(false);
const saving = ref(false);
const editId = ref<string | null>(null);
const form = ref({
  display_name: "",
  source_personnel_id: "",
  gender: "",
  espp_login: "",
  espp_password: "",
  espp_assignee_code: "",
  notes: "",
});

const file = ref<File[] | undefined>();
const confirmRemoveOpen = ref(false);
const removeTarget = ref<Row | null>(null);
const removing = ref(false);
const provisioning = ref(false);
const deduping = ref(false);
const provisionDialogOpen = ref(false);
const provisionResult = ref<{
  created: number;
  updated: number;
  linked: number;
  skipped: { display_name: string; reason: string }[];
} | null>(null);
const dedupeMsg = ref("");

const filteredItems = computed(() => {
  const q = searchApplied.value.trim().toLowerCase();
  if (!q) return items.value;
  return items.value.filter(
    (r) =>
      (r.display_name || "").toLowerCase().includes(q) ||
      (r.espp_login || "").toLowerCase().includes(q) ||
      (r.espp_assignee_code || "").toLowerCase().includes(q) ||
      (r.source_personnel_id || "").toLowerCase().includes(q),
  );
});

async function load() {
  fetchError.value = "";
  loading.value = true;
  try {
    items.value = await apiFetch<Row[]>("/api/executors");
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e);
    items.value = [];
  } finally {
    loading.value = false;
  }
}

function applyFilters() {
  searchApplied.value = searchInput.value;
}

function openCreate() {
  editId.value = null;
  form.value = {
    display_name: "",
    source_personnel_id: "",
    gender: "",
    espp_login: "",
    espp_password: "",
    espp_assignee_code: "",
    notes: "",
  };
  dialogOpen.value = true;
}

function openEdit(row: Row) {
  editId.value = row.id;
  form.value = {
    display_name: row.display_name,
    source_personnel_id: row.source_personnel_id ?? "",
    gender: row.gender ?? "",
    espp_login: row.espp_login,
    espp_password: row.espp_password,
    espp_assignee_code: row.espp_assignee_code,
    notes: row.notes ?? "",
  };
  dialogOpen.value = true;
}

async function save() {
  saving.value = true;
  fetchError.value = "";
  try {
    if (editId.value) {
      const patch: Record<string, unknown> = {
        display_name: form.value.display_name,
        espp_assignee_code: form.value.espp_assignee_code,
        source_personnel_id: form.value.source_personnel_id.trim() || null,
        gender: form.value.gender.trim() || null,
        notes: form.value.notes.trim() || null,
      };
      if (form.value.espp_login) patch.espp_login = form.value.espp_login;
      if (form.value.espp_password) patch.espp_password = form.value.espp_password;
      await apiFetch(`/api/executors/${editId.value}`, { method: "PATCH", json: patch });
    } else {
      await apiFetch("/api/executors", {
        method: "POST",
        json: {
          display_name: form.value.display_name,
          espp_login: form.value.espp_login,
          espp_password: form.value.espp_password,
          espp_assignee_code: form.value.espp_assignee_code,
          source_personnel_id: form.value.source_personnel_id.trim() || null,
          gender: form.value.gender.trim() || null,
          notes: form.value.notes.trim() || null,
        },
      });
    }
    dialogOpen.value = false;
    await load();
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e);
  } finally {
    saving.value = false;
  }
}

function confirmRemove(row: Row) {
  removeTarget.value = row;
  confirmRemoveOpen.value = true;
}

async function doRemove() {
  if (!removeTarget.value) return;
  removing.value = true;
  fetchError.value = "";
  try {
    await apiFetch(`/api/executors/${removeTarget.value.id}`, { method: "DELETE" });
    confirmRemoveOpen.value = false;
    removeTarget.value = null;
    await load();
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e);
  } finally {
    removing.value = false;
  }
}

async function provisionUsers() {
  provisioning.value = true;
  fetchError.value = "";
  try {
    const res = await apiFetch<{
      created: number;
      updated: number;
      linked: number;
      skipped: { executor_id: string; display_name: string; reason: string }[];
    }>("/api/executors/provision-smartlms-users", { method: "POST" });
    provisionResult.value = res;
    provisionDialogOpen.value = true;
    await load();
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e);
  } finally {
    provisioning.value = false;
  }
}

function closeProvisionDialog() {
  provisionDialogOpen.value = false;
  provisionResult.value = null;
}

async function runDedupe() {
  deduping.value = true;
  fetchError.value = "";
  dedupeMsg.value = "";
  try {
    const res = await apiFetch<{
      groups_processed: number;
      executors_removed: number;
      labor_orders_reassigned: number;
    }>("/api/executors/deduplicate", { method: "POST" });
    dedupeMsg.value = `Групп с дубликатами: ${res.groups_processed}. Удалено записей: ${res.executors_removed}. Перепривязано нарядов: ${res.labor_orders_reassigned}.`;
    await load();
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e);
  } finally {
    deduping.value = false;
  }
}

async function onFile() {
  const f = file.value?.[0];
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  fetchError.value = "";
  try {
    await apiUpload<{ imported: number; updated?: number }>("/api/executors/import-excel", fd);
    file.value = undefined;
    await load();
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : String(e);
  }
}

onMounted(() => void load());
</script>

<style scoped>
.executors-import-input {
  flex: 1 1 240px;
  max-width: 280px;
  min-width: 180px;
}
</style>
