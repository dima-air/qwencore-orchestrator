<template>
  <SlmsAppLayout title="Каталог физ лиц" @logout="logout">
    <v-container fluid class="slms-page">
      <SlmsPageHeader title="Каталог физ лиц">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Пользователи с ролями. Пароль при создании — не менее 6 символов.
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
        <v-col cols="12" md="3">
          <v-select
            v-model="filterRole"
            :items="roleOptions"
            label="Роль"
            density="compact"
            variant="outlined"
            hide-details
            clearable
          />
        </v-col>
        <v-col cols="12" md="5" class="d-flex align-center ga-3 flex-wrap">
          <SlmsBtn color="primary" @click="applyFilters">Применить</SlmsBtn>
          <SlmsBtn variant="outlined" @click="openCreate">Создать</SlmsBtn>
        </v-col>
      </v-row>

      <v-alert v-if="fetchError" type="error" class="mb-4" density="compact">
        {{ fetchError }}
      </v-alert>

      <v-data-table-server
        :headers="headers"
        :items="users"
        :items-length="totalUsers"
        :loading="loading"
        :items-per-page="pageSize"
        :page="currentPage"
        item-value="id"
        class="slms-data-table elevation-0 rounded-lg border"
        @update:options="onTableOptions"
      >
        <template #[`item.last_activity_at`]="{ item }">
          {{ formatActivity(item.last_activity_at) }}
        </template>
        <template #[`item.actions`]="{ item }">
          <SlmsBtn size="small" variant="text" @click="openEdit(item)">Изменить</SlmsBtn>
          <SlmsBtn
            size="small"
            variant="text"
            color="error"
            :disabled="item.login === selfLogin"
            @click="confirmDeactivate(item)"
          >
            Отключить
          </SlmsBtn>
        </template>
      </v-data-table-server>

      <v-dialog v-model="dialogOpen" max-width="520" persistent>
        <v-card>
          <v-card-title>{{ dialogMode === "create" ? "Новый пользователь" : "Редактирование" }}</v-card-title>
          <v-card-text>
            <v-text-field
              v-model="form.login"
              label="Логин"
              :disabled="dialogMode === 'edit'"
              density="compact"
              class="mb-2"
            />
            <v-text-field
              v-model="form.password"
              :label="dialogMode === 'create' ? 'Пароль' : 'Новый пароль (если меняете)'"
              type="password"
              density="compact"
              class="mb-2"
            />
            <v-select v-model="form.role" :items="roleChoices" label="Роль" density="compact" class="mb-2" />
            <v-text-field v-model="form.full_name" label="ФИО" density="compact" class="mb-2" />
            <v-text-field v-model="form.email" label="Email" density="compact" class="mb-2" />
            <v-text-field v-model="form.position" label="Должность" density="compact" class="mb-2" />
            <v-text-field v-model="form.organization_name" label="Организация" density="compact" />
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <SlmsBtn variant="text" @click="dialogOpen = false">Отмена</SlmsBtn>
            <SlmsBtn color="primary" :loading="saving" @click="saveUser">Сохранить</SlmsBtn>
          </v-card-actions>
        </v-card>
      </v-dialog>

      <v-dialog v-model="confirmOpen" max-width="400">
        <v-card v-if="confirmUser">
          <v-card-title>Отключить пользователя?</v-card-title>
          <v-card-text>{{ confirmUser.login }}</v-card-text>
          <v-card-actions>
            <v-spacer />
            <SlmsBtn variant="text" @click="confirmId = null">Отмена</SlmsBtn>
            <SlmsBtn color="error" :loading="deleting" @click="doDeactivate">Отключить</SlmsBtn>
          </v-card-actions>
        </v-card>
      </v-dialog>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import { apiFetch, getToken } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";
import { parseJwtPayload } from "@/utils/jwtPayload";

const { logout } = useLogout();

type UserRow = {
  id: string;
  login: string;
  full_name: string | null;
  email: string | null;
  position: string | null;
  role: string;
  organization_name: string | null;
  is_active: boolean;
  last_activity_at: string | null;
};

const headers = [
  { title: "ФИО", key: "full_name" },
  { title: "Логин", key: "login" },
  { title: "Email", key: "email" },
  { title: "Должность", key: "position" },
  { title: "Роль", key: "role" },
  { title: "Организация", key: "organization_name" },
  { title: "Активность", key: "last_activity_at" },
  { title: "", key: "actions", sortable: false },
];

const users = ref<UserRow[]>([]);
const totalUsers = ref(0);
const currentPage = ref(1);
const pageSize = ref(50);
const loading = ref(false);
const fetchError = ref("");
const searchInput = ref("");
const searchApplied = ref("");
const filterRole = ref<string | null>(null);
const roleOptions = ref<string[]>(["admin"]);
const roleChoices = ["admin"];

const dialogOpen = ref(false);
const dialogMode = ref<"create" | "edit">("create");
const editingId = ref<string | null>(null);
const saving = ref(false);
const form = ref({
  login: "",
  password: "",
  role: "admin",
  full_name: "",
  email: "",
  position: "",
  organization_name: "",
});

const confirmId = ref<string | null>(null);
const confirmUser = ref<UserRow | null>(null);
const deleting = ref(false);

const confirmOpen = computed({
  get: () => confirmUser.value !== null,
  set: (v: boolean) => {
    if (!v) {
      confirmId.value = null;
      confirmUser.value = null;
    }
  },
});

const selfLogin = computed(() => {
  const t = getToken();
  if (!t) return "";
  const p = parseJwtPayload(t);
  return typeof p?.sub === "string" ? p.sub : "";
});

function formatActivity(iso: string | null) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("ru-RU");
  } catch {
    return iso;
  }
}

async function loadRoles() {
  try {
    const roles = await apiFetch<string[]>("/api/users/roles");
    if (roles.length) roleOptions.value = [...new Set([...roleChoices, ...roles])].sort();
  } catch {
    /* ignore */
  }
}

async function fetchUsers(page = 1, limit = pageSize.value) {
  fetchError.value = "";
  loading.value = true;
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("limit", String(limit));
  if (searchApplied.value.trim()) params.set("search", searchApplied.value.trim());
  if (filterRole.value) params.set("role", filterRole.value);
  try {
    const data = await apiFetch<{
      users: UserRow[];
      total: number;
      page: number;
      total_pages: number;
    }>(`/api/users?${params}`);
    users.value = data.users ?? [];
    totalUsers.value = data.total ?? 0;
    currentPage.value = data.page ?? page;
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : "Ошибка загрузки";
    users.value = [];
    totalUsers.value = 0;
  } finally {
    loading.value = false;
  }
}

function onTableOptions(opt: { page: number; itemsPerPage: number }) {
  pageSize.value = opt.itemsPerPage;
  void fetchUsers(opt.page, opt.itemsPerPage);
}

function applyFilters() {
  searchApplied.value = searchInput.value;
  currentPage.value = 1;
  void fetchUsers(1, pageSize.value);
}

function openCreate() {
  dialogMode.value = "create";
  editingId.value = null;
  form.value = {
    login: "",
    password: "",
    role: "admin",
    full_name: "",
    email: "",
    position: "",
    organization_name: "",
  };
  dialogOpen.value = true;
}

function openEdit(row: UserRow) {
  dialogMode.value = "edit";
  editingId.value = row.id;
  form.value = {
    login: row.login,
    password: "",
    role: row.role,
    full_name: row.full_name ?? "",
    email: row.email ?? "",
    position: row.position ?? "",
    organization_name: row.organization_name ?? "",
  };
  dialogOpen.value = true;
}

async function saveUser() {
  saving.value = true;
  try {
    if (dialogMode.value === "create") {
      if (!form.value.password || form.value.password.length < 6) {
        throw new Error("Пароль не менее 6 символов");
      }
      await apiFetch("/api/users", {
        method: "POST",
        json: {
          login: form.value.login.trim(),
          password: form.value.password,
          role: form.value.role,
          full_name: form.value.full_name || null,
          email: form.value.email || null,
          position: form.value.position || null,
          organization_name: form.value.organization_name || null,
        },
      });
    } else if (editingId.value) {
      const patch: Record<string, unknown> = {
        role: form.value.role,
        full_name: form.value.full_name || null,
        email: form.value.email || null,
        position: form.value.position || null,
        organization_name: form.value.organization_name || null,
      };
      if (form.value.password.length >= 6) patch.password = form.value.password;
      await apiFetch(`/api/users/${editingId.value}`, { method: "PATCH", json: patch });
    }
    dialogOpen.value = false;
    await loadRoles();
    await fetchUsers(currentPage.value, pageSize.value);
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : "Ошибка сохранения";
  } finally {
    saving.value = false;
  }
}

function confirmDeactivate(row: UserRow) {
  confirmUser.value = row;
  confirmId.value = row.id;
}

async function doDeactivate() {
  if (!confirmId.value) return;
  deleting.value = true;
  try {
    await apiFetch(`/api/users/${confirmId.value}`, { method: "DELETE" });
    confirmId.value = null;
    confirmUser.value = null;
    await fetchUsers(currentPage.value, pageSize.value);
  } catch (e) {
    fetchError.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    deleting.value = false;
  }
}

onMounted(() => {
  void loadRoles();
  void fetchUsers(1, pageSize.value);
});
</script>
