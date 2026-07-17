<template>
  <SlmsAppLayout title="Подключения" @logout="logout">
    <v-container fluid class="slms-page slms-page--wide">
      <p class="text-body-2 text-medium-emphasis mb-4">
        Все подключения в одной таблице: <strong>СДО</strong> (Mirapolis API), <strong>АИХ ИТ</strong> (SSRS, отчёты
        модуля СЦО, NTLM) и <strong>ЕСПП</strong> (REST + веб SM9). Проверка СДО с записью в журнал — «Здоровье»;
        быстрый тест подписи — «Тест API». Для АИХ ИТ — GET к странице отчёта по пути из настроек СЦО. Для ЕСПП —
        GetChangeList без кеша.
      </p>

      <div class="slms-toolbar">
        <SlmsBtn color="primary" :loading="loading" @click="load">Обновить</SlmsBtn>
        <v-switch
          v-model="showInactiveConnections"
          class="ml-2"
          color="primary"
          density="compact"
          hide-details
          inset
          label="Показывать отключённые"
          @update:model-value="load"
        />
        <SlmsBtn
          color="error"
          variant="tonal"
          class="ml-2"
          :loading="purgeInactiveLoading"
          :disabled="loading"
          @click="purgeAllInactiveConnections"
        >
          Удалить отключённые из базы
        </SlmsBtn>
        <v-menu v-model="addMenuOpen" location="bottom start">
          <template #activator="{ props: menuProps }">
            <SlmsBtn v-bind="menuProps" variant="tonal" color="primary">
              Добавить
              <v-icon end size="small">mdi-chevron-down</v-icon>
            </SlmsBtn>
          </template>
          <v-list density="compact" class="py-1" min-width="260">
            <v-list-item
              title="Mirapolis (СДО)"
              subtitle="API подписи, сценарии"
              prepend-icon="mdi-school-outline"
              @click="openSdoCreate(); closeAddMenu()"
            />
            <v-list-item
              title="АИХ ИТ (отчёты СЦО)"
              subtitle="SSRS, NTLM"
              prepend-icon="mdi-chart-box-outline"
              @click="openAihitCreate(); closeAddMenu()"
            />
            <v-list-item
              title="ЕСПП (SM9)"
              subtitle="REST и веб-интерфейс"
              prepend-icon="mdi-lan-connect"
              @click="openEsppCreate(); closeAddMenu()"
            />
          </v-list>
        </v-menu>
      </div>

      <v-alert v-if="err" type="error" class="mb-4" density="compact" closable @click:close="err = ''">
        {{ err }}
      </v-alert>

      <v-alert
        v-if="!loading && unifiedRows.length === 0"
        type="info"
        variant="tonal"
        class="mb-4"
        border="start"
      >
        <div class="text-body-2">
          <strong>В таблице нет строк.</strong> Убедитесь, что в базе есть записи подключений; при смене
          <code class="text-body-2">DATABASE_URL</code>
          или новом файле SQLite данные нужно восстановить из резервной копии или создать подключения кнопкой «Добавить».
        </div>
        <div class="mt-3 d-flex flex-wrap ga-2 align-center">
          <SlmsBtn variant="tonal" color="primary" :loading="loading" @click="load">Обновить список</SlmsBtn>
          <SlmsBtn color="primary" :loading="reactivateAllLoading" @click="reactivateAllConnections">
            Включить все отключённые в БД
          </SlmsBtn>
        </div>
        <p class="text-caption text-medium-emphasis mt-3 mb-0">
          Отключённые подключения (через API) остаются в базе. Переключатель «Показывать отключённые» и кнопка выше
          помогают снова их увидеть или активировать.
        </p>
      </v-alert>

      <SlmsCard>
        <SlmsDataTable :headers="headers" :items="unifiedRows" :items-per-page="25" no-data-text="Нет подключений">
          <template #[`item.kind`]="{ item }">
            <v-chip
              size="small"
              :color="item.kind === 'sdo' ? 'primary' : item.kind === 'aihit' ? 'info' : 'secondary'"
              variant="tonal"
            >
              {{ item.kind === "sdo" ? "СДО" : item.kind === "aihit" ? "АИХ ИТ" : "ЕСПП" }}
            </v-chip>
          </template>
          <template #[`item.isDefault`]="{ item }">
            <span v-if="item.kind === 'espp'">—</span>
            <span v-else>{{ item.isDefault ? "Да" : "—" }}</span>
          </template>
          <template #[`item.isActive`]="{ item }">
            {{ item.isActive ? "Да" : "Нет" }}
          </template>
          <template #[`item.url`]="{ item }">
            <span class="text-body-2 text-truncate d-inline-block" style="max-width: 280px" :title="item.url">
              {{ item.url }}
            </span>
          </template>
          <template #[`item.extraUrl`]="{ item }">
            <span
              class="text-body-2 text-truncate d-inline-block"
              style="max-width: 220px"
              :title="item.extraUrl"
            >
              {{ item.extraUrl }}
            </span>
          </template>
          <template #[`item.health`]="{ item }">
            <div class="d-flex align-center ga-2">
              <v-tooltip location="top">
                <template #activator="{ props: tip }">
                  <v-icon
                    v-bind="tip"
                    :color="healthVisual(resolvedHealthStatus(item)).color"
                    size="22"
                  >
                    {{ healthVisual(resolvedHealthStatus(item)).icon }}
                  </v-icon>
                </template>
                <div class="text-caption">
                  <div v-for="(line, idx) in healthTooltipLines(item)" :key="idx">{{ line }}</div>
                </div>
              </v-tooltip>
              <span class="text-caption text-medium-emphasis d-none d-md-inline">
                {{ healthCaption(item) }}
              </span>
            </div>
          </template>
          <template #[`item.actions`]="{ item }">
            <div class="d-flex flex-nowrap align-center ga-0">
              <template v-if="item.kind === 'sdo'">
                <v-tooltip location="top" text="Быстрый тест API (подпись)">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-test`"
                      aria-label="Тест API"
                      @click="sdoTest(item.id)"
                    >
                      <v-icon size="20">mdi-flask-outline</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
                <v-tooltip location="top" text="Проверка здоровья с записью в журнал">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-health`"
                      aria-label="Здоровье"
                      @click="sdoHealth(item.id)"
                    >
                      <v-icon size="20">mdi-heart-pulse</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
                <v-tooltip v-if="!item.isDefault" location="top" text="Назначить подключением по умолчанию">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-def`"
                      aria-label="По умолчанию"
                      @click="sdoSetDefault(item.id)"
                    >
                      <v-icon size="20">mdi-star-outline</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
              </template>
              <template v-else-if="item.kind === 'aihit'">
                <v-tooltip location="top" text="Проверка страницы отчёта SSRS (путь из настроек СЦО)">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-test`"
                      aria-label="Тест АИХ ИТ"
                      @click="aihitTest(item.id)"
                    >
                      <v-icon size="20">mdi-lan-check</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
                <v-tooltip v-if="!item.isDefault" location="top" text="Назначить подключением по умолчанию для СЦО">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-def`"
                      aria-label="По умолчанию"
                      @click="aihitSetDefault(item.id)"
                    >
                      <v-icon size="20">mdi-star-outline</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
              </template>
              <template v-else>
                <v-tooltip location="top" text="Проверка GetChangeList">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-test`"
                      aria-label="Проверить ЕСПП"
                      @click="esppTest(item.id)"
                    >
                      <v-icon size="20">mdi-lan-check</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
                <v-tooltip location="top" text="Подставить данные из hello.py на сервере API">
                  <template #activator="{ props: tip }">
                    <SlmsBtn
                      v-bind="tip"
                      icon
                      variant="text"
                      size="small"
                      :loading="actingId === `${item.kind}-${item.id}-sync`"
                      aria-label="Из hello.py"
                      @click="esppSyncHello(item.id)"
                    >
                      <v-icon size="20">mdi-language-python</v-icon>
                    </SlmsBtn>
                  </template>
                </v-tooltip>
              </template>
              <v-tooltip location="top" text="Редактировать">
                <template #activator="{ props: tip }">
                  <SlmsBtn
                    v-bind="tip"
                    icon
                    variant="text"
                    size="small"
                    color="primary"
                    aria-label="Редактировать"
                    @click="openEdit(item)"
                  >
                    <v-icon size="20">mdi-pencil-outline</v-icon>
                  </SlmsBtn>
                </template>
              </v-tooltip>
              <v-tooltip
                v-if="item.kind === 'sdo' && !item.isActive"
                location="top"
                text="Удалить строку из БД (только отключённые)"
              >
                <template #activator="{ props: tip }">
                  <SlmsBtn
                    v-bind="tip"
                    icon
                    variant="text"
                    size="small"
                    color="error"
                    :loading="actingId === `sdo-${item.id}-purge`"
                    aria-label="Удалить из базы"
                    @click="sdoPurgeRow(item.id)"
                  >
                    <v-icon size="20">mdi-delete-forever-outline</v-icon>
                  </SlmsBtn>
                </template>
              </v-tooltip>
            </div>
          </template>
        </SlmsDataTable>
      </SlmsCard>

      <SdoConnectionDialog
        v-model="sdoDialogOpen"
        :connection-id="sdoEditId"
        @saved="onSdoSaved"
      />
      <ScoAihitConnectionDialog
        v-model="aihitDialogOpen"
        :connection-id="aihitEditId"
        @saved="onSaved"
      />
      <EsppConnectionDialog
        v-model="esppDialogOpen"
        :connection-id="esppEditId"
        @saved="onSaved"
      />

      <v-snackbar v-model="snack.show" :color="snack.color" timeout="8000" location="bottom">
        {{ snack.text }}
      </v-snackbar>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import EsppConnectionDialog from "@/components/EsppConnectionDialog.vue";
import ScoAihitConnectionDialog from "@/components/ScoAihitConnectionDialog.vue";
import SdoConnectionDialog from "@/components/SdoConnectionDialog.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsDataTable from "@/components/SlmsDataTable.vue";
import type { SlmsTableHeader } from "@/components/SlmsDataTable.vue";
import { apiFetch } from "@/api/client";
import { useLogout } from "@/composables/useLogout";

type SdoRow = {
  id: string;
  name: string;
  base_url: string;
  is_default?: boolean;
  is_active?: boolean;
  last_health_check?: string | null;
  last_health_status?: string | null;
};

type EsppRow = {
  id: string;
  name: string;
  rest_base_url: string;
  web_base_url: string;
  is_active: boolean;
};

type AihitRow = {
  id: string;
  name: string;
  base_url: string;
  username: string;
  is_default: boolean;
  is_active: boolean;
};

type Unified = {
  kind: "sdo" | "espp" | "aihit";
  id: string;
  name: string;
  url: string;
  extraUrl: string;
  isDefault: boolean;
  isActive: boolean;
  lastHealthStatus: string | null;
  lastHealthCheck: string | null;
};

const { logout } = useLogout();
const loading = ref(false);
const err = ref("");
const sdoRows = ref<SdoRow[]>([]);
const esppRows = ref<EsppRow[]>([]);
const aihitRows = ref<AihitRow[]>([]);
const actingId = ref("");

const sdoDialogOpen = ref(false);
const sdoEditId = ref<string | null>(null);
const aihitDialogOpen = ref(false);
const aihitEditId = ref<string | null>(null);
const esppDialogOpen = ref(false);
const esppEditId = ref<string | null>(null);
const addMenuOpen = ref(false);
/** true — в таблице и активные, и отключённые (рекомендуется: без скрытия записей). false — только активные. */
const showInactiveConnections = ref(true);

const snack = ref({ show: false, text: "", color: "success" as string });

/** Результат последней проверки для строк без полей last_health в API (АИХ ИТ, ЕСПП) и для СДО «Тест API», пока нет записи «Здоровье». */
type LastConnCheck = { status: string; detail: string; at: string };
const lastConnCheck = ref<Record<string, LastConnCheck>>({});

const headers: readonly SlmsTableHeader[] = [
  { title: "Тип", key: "kind", width: "88px", sortable: true },
  { title: "Имя", key: "name", sortable: true },
  { title: "Основной URL", key: "url", sortable: false },
  { title: "Доп. URL", key: "extraUrl", sortable: false },
  { title: "По умолч.", key: "isDefault", width: "100px", sortable: true },
  { title: "Активно", key: "isActive", width: "90px", sortable: true },
  { title: "Проверка", key: "health", sortable: false, width: "140px" },
  { title: "", key: "actions", sortable: false, width: "240px" },
];

function kindOrder(k: Unified["kind"]): number {
  if (k === "sdo") return 0;
  if (k === "aihit") return 1;
  return 2;
}

const unifiedRows = computed<Unified[]>(() => {
  const sdo: Unified[] = sdoRows.value.map((r) => ({
    kind: "sdo" as const,
    id: r.id,
    name: r.name,
    url: r.base_url,
    extraUrl: "—",
    isDefault: !!r.is_default,
    isActive: !!r.is_active,
    lastHealthStatus: r.last_health_status ?? null,
    lastHealthCheck: r.last_health_check ?? null,
  }));
  const aihit: Unified[] = aihitRows.value.map((r) => ({
    kind: "aihit" as const,
    id: r.id,
    name: r.name,
    url: r.base_url,
    extraUrl: r.username || "—",
    isDefault: !!r.is_default,
    isActive: r.is_active,
    lastHealthStatus: null,
    lastHealthCheck: null,
  }));
  const espp: Unified[] = esppRows.value.map((r) => ({
    kind: "espp" as const,
    id: r.id,
    name: r.name,
    url: r.rest_base_url,
    extraUrl: r.web_base_url,
    isDefault: false,
    isActive: r.is_active,
    lastHealthStatus: null,
    lastHealthCheck: null,
  }));
  return [...sdo, ...aihit, ...espp].sort((a, b) => {
    const o = kindOrder(a.kind) - kindOrder(b.kind);
    if (o !== 0) return o;
    return a.name.localeCompare(b.name, "ru");
  });
});

function healthVisual(status: string | null): { icon: string; color: string } {
  const s = (status || "").toLowerCase();
  if (s === "ok" || s === "success") return { icon: "mdi-heart-pulse", color: "success" };
  if (s === "fail" || s === "error" || s.includes("fail")) return { icon: "mdi-heart-broken", color: "error" };
  if (s) return { icon: "mdi-heart-half-full", color: "warning" };
  return { icon: "mdi-heart-outline", color: "medium-emphasis" };
}

function checkKey(item: Unified): string {
  return `${item.kind}-${item.id}`;
}

function setConnCheck(kind: Unified["kind"], id: string, status: string, detail: string) {
  const key = `${kind}-${id}`;
  lastConnCheck.value = {
    ...lastConnCheck.value,
    [key]: { status, detail, at: new Date().toISOString() },
  };
}

/** Статус для иконки: у СДО приоритет у last_health с сервера, иначе локальный результат «Тест API». */
function resolvedHealthStatus(item: Unified): string | null {
  if (item.kind === "sdo" && item.lastHealthStatus?.trim()) return item.lastHealthStatus;
  return lastConnCheck.value[checkKey(item)]?.status ?? null;
}

function healthCaption(item: Unified): string {
  if (item.kind === "sdo" && item.lastHealthStatus?.trim()) return item.lastHealthStatus;
  const lc = lastConnCheck.value[checkKey(item)];
  if (!lc) return "—";
  const s = lc.status.toLowerCase();
  if (s === "ok" || s === "success") return "ok";
  if (s === "error" || s === "fail") return "ошибка";
  return lc.status;
}

function healthTooltipLines(item: Unified): string[] {
  if (item.kind === "sdo") {
    if (item.lastHealthStatus?.trim()) {
      const lines = [`Статус: ${item.lastHealthStatus}`];
      if (item.lastHealthCheck) lines.push(formatDt(item.lastHealthCheck));
      return lines;
    }
    const lc = lastConnCheck.value[checkKey(item)];
    if (lc) return [lc.detail, formatDt(lc.at)].filter((x) => x.length > 0);
    return ["Проверка ещё не выполнялась (кнопка «Здоровье»)"];
  }
  const lc = lastConnCheck.value[checkKey(item)];
  if (!lc) return ["Проверка ещё не выполнялась (кнопка «Тест»)"];
  return [lc.detail, formatDt(lc.at)].filter((x) => x.length > 0);
}

function formatDt(iso: string | null | undefined): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function showSnack(text: string, color: "success" | "error" | "warning" = "success") {
  snack.value = { show: true, text, color };
}

const reactivateAllLoading = ref(false);
const purgeInactiveLoading = ref(false);

type ReactivateAllResponse = {
  sdo_reactivated: number;
  espp_reactivated: number;
  aihit_reactivated: number;
};

async function reactivateAllConnections() {
  if (
    !confirm(
      "Включить все отключённые подключения СДО, АИХ ИТ и ЕСПП? URL и сохранённые секреты не меняются.",
    )
  ) {
    return;
  }
  err.value = "";
  reactivateAllLoading.value = true;
  try {
    const res = await apiFetch<ReactivateAllResponse>("/api/admin/connections/reactivate-all", {
      method: "POST",
    });
    const total = res.sdo_reactivated + res.espp_reactivated + res.aihit_reactivated;
    showInactiveConnections.value = false;
    await load();
    if (total > 0) {
      showSnack(
        `Снова активны: СДО — ${res.sdo_reactivated}, ЕСПП — ${res.espp_reactivated}, АИХ ИТ — ${res.aihit_reactivated}`,
      );
    } else {
      showSnack(
        "В базе нет отключённых подключений (или все уже активны). Если данных не было — восстановите копию БД.",
        "warning",
      );
    }
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    reactivateAllLoading.value = false;
  }
}

async function load() {
  err.value = "";
  loading.value = true;
  try {
    const inc = showInactiveConnections.value ? "true" : "false";
    const [sdo, aihit, espp] = await Promise.all([
      apiFetch<SdoRow[]>(`/api/sdo-connections?include_inactive=${inc}`),
      apiFetch<AihitRow[]>(`/api/sco-aihit-connections?include_inactive=${inc}`),
      apiFetch<EsppRow[]>(`/api/espp-connections?include_inactive=${inc}`),
    ]);
    sdoRows.value = sdo;
    aihitRows.value = aihit;
    esppRows.value = espp;
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки";
  } finally {
    loading.value = false;
  }
}

function openSdoCreate() {
  sdoEditId.value = null;
  sdoDialogOpen.value = true;
}

function openAihitCreate() {
  aihitEditId.value = null;
  aihitDialogOpen.value = true;
}

function openEsppCreate() {
  esppEditId.value = null;
  esppDialogOpen.value = true;
}

function closeAddMenu() {
  addMenuOpen.value = false;
}

function openEdit(item: Unified) {
  if (item.kind === "sdo") {
    sdoEditId.value = item.id;
    sdoDialogOpen.value = true;
  } else if (item.kind === "aihit") {
    aihitEditId.value = item.id;
    aihitDialogOpen.value = true;
  } else {
    esppEditId.value = item.id;
    esppDialogOpen.value = true;
  }
}

function onSaved() {
  void load();
}

function onSdoSaved(detail?: { reused?: boolean }) {
  void load();
  if (detail?.reused) {
    showSnack("Подключение с таким базовым URL уже есть — используется существующая запись.", "success");
  } else {
    showSnack("Подключение СДО сохранено", "success");
  }
}

async function sdoPurgeRow(id: string) {
  const k = `sdo-${id}-purge`;
  actingId.value = k;
  try {
    if (!window.confirm("Удалить эту запись СДО из базы безвозвратно? (только для отключённых подключений)")) {
      return;
    }
    await apiFetch(`/api/sdo-connections/${id}/purge`, { method: "DELETE" });
    showSnack("Запись СДО удалена из базы", "success");
    await load();
  } catch (e) {
    showSnack(e instanceof Error ? e.message : "Ошибка удаления", "error");
  } finally {
    actingId.value = "";
  }
}

async function purgeAllInactiveConnections() {
  if (
    !window.confirm(
      "Удалить из базы все отключённые подключения: СДО, ЕСПП (если нет нарядов учёта), АИХ ИТ? Действие необратимо.",
    )
  ) {
    return;
  }
  purgeInactiveLoading.value = true;
  try {
    const r = await apiFetch<{
      sdo_deleted: number;
      espp_deleted: number;
      espp_skipped_with_orders: number;
      aihit_deleted: number;
    }>("/api/admin/connections/purge-all-inactive", { method: "POST" });
    const parts = [
      `СДО: ${r.sdo_deleted}`,
      `ЕСПП: ${r.espp_deleted}`,
      `АИХ ИТ: ${r.aihit_deleted}`,
    ];
    let msg = `Удалено — ${parts.join(", ")}.`;
    if (r.espp_skipped_with_orders > 0) {
      msg += ` Пропущено ЕСПП с нарядами: ${r.espp_skipped_with_orders}.`;
    }
    showSnack(msg, "success");
    await load();
  } catch (e) {
    showSnack(e instanceof Error ? e.message : "Ошибка", "error");
  } finally {
    purgeInactiveLoading.value = false;
  }
}

async function sdoTest(id: string) {
  const k = `sdo-${id}-test`;
  actingId.value = k;
  try {
    const r = await apiFetch<{ ok: boolean; status_code?: number; message?: string }>(
      `/api/sdo-connections/${id}/test`,
      { method: "POST" },
    );
    const okMsg = `СДО тест API: OK (HTTP ${r.status_code ?? "—"}) ${r.message || ""}`.trim();
    const errMsg = `СДО тест API: ошибка ${r.status_code ?? ""} ${r.message || ""}`.trim();
    showSnack(r.ok ? okMsg : errMsg, r.ok ? "success" : "error");
    setConnCheck("sdo", id, r.ok ? "ok" : "error", r.ok ? okMsg : errMsg);
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Ошибка теста СДО";
    showSnack(msg, "error");
    setConnCheck("sdo", id, "error", msg);
  } finally {
    actingId.value = "";
  }
}

async function sdoHealth(id: string) {
  const k = `sdo-${id}-health`;
  actingId.value = k;
  try {
    const r = await apiFetch<{ ok: boolean; status_code?: number; message?: string }>(
      `/api/sdo-connections/${id}/health`,
      { method: "POST" },
    );
    showSnack(
      r.ok
        ? `СДО здоровье записано: OK (HTTP ${r.status_code ?? "—"})`
        : `СДО здоровье: сбой ${r.status_code ?? ""} ${r.message || ""}`.trim(),
      r.ok ? "success" : "warning",
    );
    await load();
  } catch (e) {
    showSnack(e instanceof Error ? e.message : "Ошибка проверки СДО", "error");
  } finally {
    actingId.value = "";
  }
}

async function sdoSetDefault(id: string) {
  const k = `sdo-${id}-def`;
  actingId.value = k;
  try {
    await apiFetch(`/api/sdo-connections/${id}/set-default`, { method: "POST" });
    showSnack("Подключение СДО назначено по умолчанию");
    await load();
  } catch (e) {
    showSnack(e instanceof Error ? e.message : "Ошибка", "error");
  } finally {
    actingId.value = "";
  }
}

async function aihitTest(id: string) {
  const k = `aihit-${id}-test`;
  actingId.value = k;
  try {
    const r = await apiFetch<{ ok: boolean; status_code?: number | null; error?: string | null }>(
      `/api/sco-aihit-connections/${id}/test`,
      { method: "POST" },
    );
    const okMsg = `АИХ ИТ: страница отчёта доступна (HTTP ${r.status_code ?? "—"})`;
    const errMsg = `АИХ ИТ: ${r.error || "ошибка"}`;
    showSnack(r.ok ? okMsg : errMsg, r.ok ? "success" : "error");
    setConnCheck("aihit", id, r.ok ? "ok" : "error", r.ok ? okMsg : errMsg);
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Ошибка теста АИХ ИТ";
    showSnack(msg, "error");
    setConnCheck("aihit", id, "error", msg);
  } finally {
    actingId.value = "";
  }
}

async function aihitSetDefault(id: string) {
  const k = `aihit-${id}-def`;
  actingId.value = k;
  try {
    await apiFetch(`/api/sco-aihit-connections/${id}/set-default`, { method: "POST" });
    showSnack("Подключение АИХ ИТ назначено по умолчанию для СЦО");
    await load();
  } catch (e) {
    showSnack(e instanceof Error ? e.message : "Ошибка", "error");
  } finally {
    actingId.value = "";
  }
}

async function esppTest(id: string) {
  const k = `espp-${id}-test`;
  actingId.value = k;
  try {
    const r = await apiFetch<{ ok: boolean; count?: number; error?: string }>(
      `/api/espp-connections/${id}/test`,
      { method: "POST" },
    );
    const okMsg = `ЕСПП: GetChangeList OK, записей: ${r.count ?? 0}`;
    const errMsg = `ЕСПП: ${r.error || "ошибка"}`;
    if (r.ok) {
      showSnack(okMsg);
      setConnCheck("espp", id, "ok", okMsg);
    } else {
      showSnack(errMsg, "error");
      setConnCheck("espp", id, "error", errMsg);
    }
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Ошибка ЕСПП";
    showSnack(msg, "error");
    setConnCheck("espp", id, "error", msg);
  } finally {
    actingId.value = "";
  }
}

async function esppSyncHello(id: string) {
  if (!confirm("Подставить URL, VIEW_QUERY и учётные данные из hello.py на сервере API? Пароль будет перезаписан.")) {
    return;
  }
  const k = `espp-${id}-sync`;
  actingId.value = k;
  try {
    await apiFetch(`/api/espp-connections/${id}/sync-doc-hello`, { method: "POST" });
    showSnack("ЕСПП обновлён из hello.py");
    await load();
  } catch (e) {
    showSnack(e instanceof Error ? e.message : "Ошибка синхронизации", "error");
  } finally {
    actingId.value = "";
  }
}

onMounted(() => {
  document.title = "Подключения — SmartLMS";
  void load();
});
</script>
