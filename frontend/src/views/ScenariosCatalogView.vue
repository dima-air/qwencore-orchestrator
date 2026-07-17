<template>
  <SlmsAppLayout title="Сценарии" @logout="logout">
    <v-container fluid class="slms-page scenarios-catalog">
      <SlmsPageHeader title="Каталог сценариев">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Выберите сценарий для настройки параметров и запуска. Инструкции и требования к подключению — на странице
          сценария.
        </p>
        <template #actions>
          <template v-if="isAdmin">
            <v-btn
              size="small"
              color="primary"
              variant="tonal"
              prepend-icon="mdi-shape-plus"
              :to="{ name: 'scenario-create-hub' }"
            >
              Создание сценария
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-package-down"
              :to="{ name: 'scenario-import' }"
            >
              Импорт сценария
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-language-python"
              :to="{ name: 'scenario-import-python' }"
            >
              Импорт Python
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-record-circle-outline"
              :to="{ name: 'scenario-recorder' }"
            >
              Рекордер
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-puzzle-plus-outline"
              :to="{ name: 'scenario-builder' }"
            >
              Конструктор
            </v-btn>
          </template>
        </template>
      </SlmsPageHeader>

      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4 rounded" />
      <v-alert v-if="err" type="error" class="mb-4" density="compact">
        {{ err }}
      </v-alert>

      <div class="scenarios-catalog-toolbar">
        <SlmsPageFilters>
          <v-row dense align="center">
            <v-col cols="12" md="4">
              <v-select
                v-model="connId"
                :items="connections"
                item-title="name"
                item-value="id"
                label="Подключение СДО (по умолчанию для запуска)"
                density="compact"
                hide-details
                :disabled="!connections.length"
              />
            </v-col>
            <v-col cols="12" md="4">
              <v-select
                v-model="systemFilter"
                :items="systemFilterItems"
                item-title="title"
                item-value="value"
                label="Система"
                density="compact"
                hide-details
                clearable
              />
            </v-col>
            <v-col cols="12" md="4">
              <v-text-field
                v-model="search"
                label="Поиск по названию или описанию"
                density="compact"
                hide-details
                clearable
                prepend-inner-icon="mdi-magnify"
              />
            </v-col>
          </v-row>
          <p class="text-caption text-medium-emphasis mt-2 mb-0">
            Каталог сгруппирован по системам; внутри — по разделам. Подключение СДО подставляется при открытии
            сценария.
          </p>
        </SlmsPageFilters>
      </div>

      <v-alert v-if="!loading && !connections.length" type="warning" variant="tonal" class="mb-6" density="compact">
        Нет активных подключений СДО. Добавьте подключение на странице
        <RouterLink :to="{ name: 'admin-connections' }" class="text-primary font-weight-medium">«Подключения»</RouterLink>.
      </v-alert>

      <div v-if="!loading && !err" class="scenarios-by-system">
        <v-expansion-panels v-model="expandedSystems" multiple variant="accordion" class="mb-2">
          <v-expansion-panel
            v-for="block in groupedBySystemThenCategory"
            :key="block.system"
            :value="block.system"
          >
            <v-expansion-panel-title class="text-subtitle-1 font-weight-medium">
              {{ block.label }}
              <span class="text-medium-emphasis font-weight-regular ms-1">({{ block.totalCount }})</span>
              <template #actions="{ expanded }">
                <v-icon :icon="expanded ? 'mdi-chevron-up' : 'mdi-chevron-down'" />
              </template>
            </v-expansion-panel-title>
            <v-expansion-panel-text class="pa-2">
              <div v-for="cat in block.categories" :key="cat.category" class="mb-6">
                <h3 class="text-subtitle-2 font-weight-medium mb-3 text-medium-emphasis">
                  {{ cat.label }}
                </h3>
                <v-row>
                  <v-col v-for="s in cat.items" :key="s.slug" cols="12" sm="6" lg="4">
                    <v-card
                      :to="{ name: 'scenario-run', params: { slug: s.slug } }"
                      class="scenario-catalog-card h-100 d-flex flex-column slms-card-hover"
                      rounded="lg"
                      elevation="0"
                      hover
                      link
                    >
                      <v-card-item class="pb-0">
                        <div class="d-flex flex-wrap gap-2 mb-2">
                          <v-chip size="small" variant="tonal" color="primary" label>
                            {{ systemShortLabel(s) }}
                          </v-chip>
                          <v-chip
                            size="small"
                            variant="tonal"
                            :color="sdoChipColor(s.sdo_usage)"
                            label
                          >
                            {{ sdoLabel(s.sdo_usage) }}
                          </v-chip>
                          <v-chip
                            v-if="s.catalog_risk !== 'info'"
                            size="small"
                            variant="tonal"
                            :color="riskChipColor(s.catalog_risk)"
                            label
                          >
                            {{ riskLabel(s.catalog_risk) }}
                          </v-chip>
                          <v-chip
                            v-if="s.scenario_type === 'browser'"
                            size="small"
                            variant="tonal"
                            color="secondary"
                            label
                          >
                            Браузер
                          </v-chip>
                          <v-chip
                            v-if="s.scenario_type === 'hybrid'"
                            size="small"
                            variant="tonal"
                            color="deep-purple"
                            label
                          >
                            Гибрид
                          </v-chip>
                          <v-chip
                            v-if="ussConnectionCount(s) > 0"
                            size="small"
                            variant="outlined"
                            color="secondary"
                            label
                          >
                            Подкл. USS: {{ ussConnectionCount(s) }}
                          </v-chip>
                          <v-chip
                            v-if="ussTimeoutLabel(s)"
                            size="small"
                            variant="outlined"
                            label
                          >
                            Таймаут {{ ussTimeoutLabel(s) }}
                          </v-chip>
                          <v-chip
                            v-if="s.compatibility_spec?.smartlms_min"
                            size="small"
                            variant="text"
                            label
                          >
                            SLMS ≥ {{ s.compatibility_spec.smartlms_min }}
                          </v-chip>
                        </div>
                        <v-card-title class="text-subtitle-1 text-wrap pa-0">
                          {{ s.title }}
                        </v-card-title>
                      </v-card-item>
                      <v-card-text class="text-body-2 text-medium-emphasis flex-grow-1">
                        {{ clampDescription(s.description) }}
                      </v-card-text>
                      <v-card-actions class="pt-0 flex-wrap gap-1">
                        <span class="text-caption text-primary font-weight-medium">Открыть</span>
                        <v-spacer />
                        <v-btn
                          v-if="s.source === 'builder'"
                          size="small"
                          variant="text"
                          density="compact"
                          class="text-medium-emphasis"
                          prepend-icon="mdi-puzzle-outline"
                          :to="{ name: 'scenario-builder', query: { slug: s.slug } }"
                          @click.stop
                        >
                          Конструктор
                        </v-btn>
                        <v-icon icon="mdi-chevron-right" color="primary" size="small" />
                      </v-card-actions>
                    </v-card>
                  </v-col>
                </v-row>
              </div>
            </v-expansion-panel-text>
          </v-expansion-panel>
        </v-expansion-panels>
      </div>

      <v-alert
        v-if="!loading && !err && groupedBySystemThenCategory.length === 0"
        type="info"
        variant="tonal"
        density="compact"
      >
        Ничего не найдено. Измените поиск или фильтр по системе.
      </v-alert>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { apiFetch } from "@/api/client";
import SlmsPageFilters from "@/components/layout/SlmsPageFilters.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import { useLogout } from "@/composables/useLogout";
import type { Scenario, ScenarioCategory, ScenarioTargetSystem } from "@/types/scenario";
import { currentUserIsAdmin } from "@/utils/jwtPayload";

type Conn = { id: string; name: string; is_default?: boolean };

const CATEGORY_ORDER: ScenarioCategory[] = [
  "content",
  "measures",
  "users",
  "reports",
  "infra",
  "orchestrator",
];

const CATEGORY_LABELS: Record<ScenarioCategory, string> = {
  content: "Контент и курсы",
  measures: "Мероприятия",
  users: "Пользователи и роли",
  reports: "Отчёты и выгрузки",
  infra: "Инфраструктура",
  orchestrator: "РПА / оркестратор",
};

const SYSTEM_ORDER: ScenarioTargetSystem[] = ["mirapolis", "multi", "espp", "rd_web", "files"];

const SYSTEM_LABELS: Record<ScenarioTargetSystem, string> = {
  mirapolis: "Mirapolis (СДО)",
  multi: "Несколько систем (СДО и внешние сервисы)",
  espp: "ЕСПП",
  rd_web: "RD Web",
  files: "Файлы и отчёты (без прямого API СДО)",
};

const SYSTEM_CHIP: Record<ScenarioTargetSystem, string> = {
  mirapolis: "СДО",
  multi: "Смешанный",
  espp: "ЕСПП",
  rd_web: "RD Web",
  files: "Файлы",
};

const { logout } = useLogout();
const isAdmin = computed(() => currentUserIsAdmin());
const loading = ref(true);
const err = ref("");
const scenarios = ref<Scenario[]>([]);
const connections = ref<Conn[]>([]);
const connId = ref<string | null>(null);
const search = ref("");
const systemFilter = ref<ScenarioTargetSystem | null>(null);

const q = computed(() => search.value.trim().toLowerCase());

const systemFilterItems = computed(() =>
  SYSTEM_ORDER.map((value) => ({ title: SYSTEM_LABELS[value], value })),
);

function targetSys(s: Scenario): ScenarioTargetSystem {
  return s.target_system ?? "mirapolis";
}

function systemShortLabel(s: Scenario): string {
  return SYSTEM_CHIP[targetSys(s)];
}

const filtered = computed(() => {
  let list = scenarios.value;
  if (q.value) {
    list = list.filter((s) => {
      const hay = `${s.title} ${s.description} ${s.slug}`.toLowerCase();
      return hay.includes(q.value);
    });
  }
  if (systemFilter.value) {
    list = list.filter((s) => targetSys(s) === systemFilter.value);
  }
  return list;
});

type SystemBlock = {
  system: ScenarioTargetSystem;
  label: string;
  totalCount: number;
  categories: { category: ScenarioCategory; label: string; items: Scenario[] }[];
};

const groupedBySystemThenCategory = computed((): SystemBlock[] => {
  const items = filtered.value;
  const out: SystemBlock[] = [];
  for (const sys of SYSTEM_ORDER) {
    const inSys = items.filter((s) => targetSys(s) === sys);
    if (!inSys.length) continue;
    const categories = CATEGORY_ORDER.filter((c) =>
      inSys.some((s) => (s.category ?? "content") === c),
    ).map((category) => ({
      category,
      label: CATEGORY_LABELS[category],
      items: inSys.filter((s) => (s.category ?? "content") === category),
    }));
    out.push({
      system: sys,
      label: SYSTEM_LABELS[sys],
      totalCount: inSys.length,
      categories,
    });
  }
  return out;
});

const expandedSystems = ref<string[]>([]);

watch(
  groupedBySystemThenCategory,
  (blocks) => {
    expandedSystems.value = blocks.length ? blocks.map((b) => b.system) : [];
  },
  { immediate: true },
);

function sdoLabel(u: Scenario["sdo_usage"]): string {
  if (u === "none") return "Без СДО";
  if (u === "optional") return "СДО опционально";
  return "Нужен СДО";
}

function sdoChipColor(u: Scenario["sdo_usage"]): string {
  if (u === "none") return "secondary";
  if (u === "optional") return "info";
  return "primary";
}

function riskLabel(r: Scenario["catalog_risk"]): string {
  if (r === "high") return "Повышенное внимание";
  if (r === "warning") return "Предупреждение";
  return "";
}

function riskChipColor(r: Scenario["catalog_risk"]): string {
  if (r === "high") return "error";
  if (r === "warning") return "warning";
  return "info";
}

function ussConnectionCount(s: Scenario): number {
  const c = s.connection_requirements;
  return Array.isArray(c) ? c.length : 0;
}

function ussTimeoutLabel(s: Scenario): string | null {
  const t = s.execution_config?.timeout_seconds;
  if (typeof t === "number" && t > 0) return `${t} с`;
  return null;
}

function clampDescription(s: string, max = 220): string {
  const t = s.trim();
  if (t.length <= max) return t;
  return `${t.slice(0, max - 1)}…`;
}

async function load() {
  loading.value = true;
  err.value = "";
  try {
    const [sc, cn] = await Promise.all([
      apiFetch<Scenario[]>("/api/scenarios/"),
      apiFetch<Conn[]>("/api/sdo-connections"),
    ]);
    scenarios.value = sc;
    connections.value = cn;
    const def = cn.find((c) => c.is_default);
    connId.value = def?.id ?? cn[0]?.id ?? null;
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки";
  } finally {
    loading.value = false;
  }
}

const PREF_CONN_KEY = "smartlms_pref_sdo_connection_id";

watch(
  connId,
  (id) => {
    if (id) sessionStorage.setItem(PREF_CONN_KEY, id);
  },
  { immediate: true },
);

onMounted(load);
</script>

<style scoped>
.scenarios-catalog-toolbar {
  position: sticky;
  top: calc(var(--slms-header-height, 3rem) + 8px);
  z-index: 3;
}

.scenario-catalog-card {
  transition: box-shadow var(--slms-duration-fast, 0.18s) var(--slms-ease-standard, ease);
  border: 1px solid rgba(30, 58, 95, 0.08);
}

.scenario-catalog-card:hover {
  box-shadow: var(--slms-shadow-soft, 0 4px 24px rgba(30, 58, 95, 0.12)) !important;
}
</style>
