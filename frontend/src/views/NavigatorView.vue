<template>
  <SlmsAppLayout title="API Navigator" @logout="logout">
    <v-container fluid class="slms-page slms-page--narrow">
      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4 rounded" />
      <v-alert v-if="err" type="error" class="mb-4">
        {{ err }}
      </v-alert>

      <template v-if="catalog && !loading && !err">
        <v-alert v-if="searchErr" type="warning" variant="tonal" density="compact" class="mb-4" closable @click:close="searchErr = ''">
          {{ searchErr }}
        </v-alert>
        <SlmsPageHeader title="API Navigator">
          <p class="text-body-2 text-medium-emphasis mt-1 mb-2">
            Справочник по REST Mirapolis и сценариям SmartLMS <strong>v{{ catalog.smartlms_version }}</strong> (каталог
            API; то же значение, что <code>version</code> в <code>GET /api/health</code> и в OpenAPI). Интерфейс
            <strong>v{{ uiVersion }}</strong>. Без LLM; данные с сервера, пригодно для будущего RAG.
          </p>
          <p class="text-caption text-medium-emphasis mb-0">
            Живая спецификация FastAPI (тот же origin; в dev проксируется из Vite — см.
            <code>smartlms/frontend/README.md</code>):
            <a href="/docs" target="_blank" rel="noopener noreferrer" class="text-primary ms-1">Swagger UI</a>
            ·
            <a href="/redoc" target="_blank" rel="noopener noreferrer" class="text-primary ms-1">ReDoc</a>
            ·
            <a href="/openapi.json" target="_blank" rel="noopener noreferrer" class="text-primary ms-1">openapi.json</a>
          </p>
        </SlmsPageHeader>

        <div class="slms-toolbar mb-6">
          <v-text-field
            v-model="searchQ"
            label="Поиск (все слова должны встретиться в записи)"
            density="compact"
            hide-details
            style="min-width: 240px; flex: 1"
            prepend-inner-icon="mdi-magnify"
            @keyup.enter="doSearch"
          />
          <SlmsBtn color="primary" rounded="lg" :loading="searching" @click="doSearch">
            Найти
          </SlmsBtn>
        </div>

        <v-alert v-if="searchResults.length" type="info" variant="tonal" density="compact" class="mb-6">
          <div class="text-subtitle-2 mb-2">
            Результаты поиска ({{ searchResults.length }})
          </div>
          <v-list density="compact" class="bg-transparent">
            <v-list-item v-for="(m, i) in searchResults" :key="i" :title="matchTitle(m)" :subtitle="matchSubtitle(m)" />
          </v-list>
        </v-alert>

        <v-expansion-panels multiple variant="accordion" class="mb-4">
          <v-expansion-panel title="Mirapolis REST API v2">
            <v-expansion-panel-text>
              <p class="text-body-2 mb-2">
                {{ catalog.mirapolis.signing }}
              </p>
              <p class="text-caption text-medium-emphasis mb-4">
                Шаблон пути: {{ catalog.mirapolis.base_path_pattern }}
              </p>
              <v-list density="compact">
                <v-list-item
                  v-for="mod in catalog.mirapolis.modules"
                  :key="mod.name"
                  :title="mod.name"
                  :subtitle="mod.hint"
                />
              </v-list>
            </v-expansion-panel-text>
          </v-expansion-panel>

          <v-expansion-panel :title="`Сценарии SmartLMS (${catalog.scenarios.length})`">
            <v-expansion-panel-text>
              <div v-for="s in catalog.scenarios" :key="s.slug" class="mb-4">
                <div class="text-subtitle-2">
                  <RouterLink :to="{ name: 'scenario-run', params: { slug: s.slug } }" class="text-primary text-decoration-none">
                    {{ s.title }}
                  </RouterLink>
                </div>
                <div class="text-caption text-medium-emphasis mb-1">
                  {{ s.slug }}
                </div>
                <p class="text-body-2 mb-2">
                  {{ s.description }}
                </p>
                <ul class="text-body-2">
                  <li v-for="(e, j) in s.endpoints" :key="j">
                    <code>{{ e.method }} {{ e.path }}</code>
                    <span v-if="e.note"> — {{ e.note }}</span>
                  </li>
                </ul>
              </div>
            </v-expansion-panel-text>
          </v-expansion-panel>

          <v-expansion-panel title="Эндпоинты оркестратора">
            <v-expansion-panel-text>
              <v-list density="compact">
                <v-list-item
                  v-for="(e, i) in catalog.smartlms_api"
                  :key="i"
                  :title="`${e.method} ${e.path}`"
                  :subtitle="e.summary"
                />
              </v-list>
            </v-expansion-panel-text>
          </v-expansion-panel>

          <v-expansion-panel title="Подсказки">
            <v-expansion-panel-text>
              <ul class="text-body-2">
                <li v-for="(h, i) in catalog.hints" :key="i" class="mb-2">
                  {{ h }}
                </li>
              </ul>
              <p class="text-caption text-medium-emphasis mt-4">
                Документы в репозитории:
                <template v-for="(path, key) in catalog.doc_links" :key="key">
                  <span class="me-2">{{ key }}: <code>{{ path }}</code></span>
                </template>
              </p>
            </v-expansion-panel-text>
          </v-expansion-panel>
        </v-expansion-panels>
      </template>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { apiFetch } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";
import { useLogout } from "@/composables/useLogout";
import { UI_VERSION } from "@/constants/uiVersion";

type NavEndpoint = { method: string; path: string; note: string | null };
type NavScenario = { slug: string; title: string; description: string; endpoints: NavEndpoint[] };
type NavModule = { name: string; hint: string };
type NavMirapolis = {
  version: string;
  base_path_pattern: string;
  signing: string;
  modules: NavModule[];
};
type NavCore = { method: string; path: string; summary: string };
type NavigatorCatalog = {
  smartlms_version: string;
  mirapolis: NavMirapolis;
  scenarios: NavScenario[];
  smartlms_api: NavCore[];
  hints: string[];
  doc_links: Record<string, string>;
};

const { logout } = useLogout();
const uiVersion = UI_VERSION;
const loading = ref(true);
const searching = ref(false);
const err = ref("");
const searchErr = ref("");
const catalog = ref<NavigatorCatalog | null>(null);
const searchQ = ref("");
const searchResults = ref<Record<string, unknown>[]>([]);

function matchTitle(m: Record<string, unknown>): string {
  if (m.kind === "scenario") return String(m.title ?? "");
  if (m.kind === "mirapolis_module") return String(m.name ?? "");
  if (m.kind === "smartlms_endpoint") return `${m.method} ${m.path}`;
  if (m.kind === "hint") return "Подсказка";
  return String(m.kind ?? "запись");
}

function matchSubtitle(m: Record<string, unknown>): string {
  if (m.kind === "scenario") return String(m.slug ?? "");
  if (m.kind === "mirapolis_module") return String(m.hint ?? "");
  if (m.kind === "smartlms_endpoint") return String(m.summary ?? "");
  if (m.kind === "hint") return String(m.text ?? "");
  return "";
}

async function loadCatalog() {
  loading.value = true;
  err.value = "";
  try {
    catalog.value = await apiFetch<NavigatorCatalog>("/api/navigator/catalog");
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки";
  } finally {
    loading.value = false;
  }
}

async function doSearch() {
  const q = searchQ.value.trim();
  if (!q) {
    searchResults.value = [];
    searchErr.value = "";
    return;
  }
  searching.value = true;
  searchErr.value = "";
  try {
    const res = await apiFetch<{ matches: Record<string, unknown>[] }>(
      `/api/navigator/search?q=${encodeURIComponent(q)}`,
    );
    searchResults.value = res.matches;
  } catch (e) {
    searchErr.value = e instanceof Error ? e.message : "Ошибка поиска";
    searchResults.value = [];
  } finally {
    searching.value = false;
  }
}

onMounted(loadCatalog);
</script>
