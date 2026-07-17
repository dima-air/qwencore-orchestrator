<template>
  <SlmsAppLayout title="Импорт сценария">
    <v-container fluid class="slms-page">
      <SlmsPageHeader title="Импорт и экспорт .smartscenario">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Пакет сценария: импорт из ZIP и экспорт из таблиц ниже. Пакеты в БД —
          <code class="text-caption">GET /api/scenarios/marketplace</code>
          (Robin / конструктор / рекордер).
        </p>
        <template #actions>
          <v-btn
            variant="tonal"
            prepend-icon="mdi-puzzle-plus-outline"
            :to="{ name: 'scenario-builder' }"
          >
            Конструктор
          </v-btn>
          <v-btn color="primary" prepend-icon="mdi-upload" @click="showImportDialog = true">
            Импорт
          </v-btn>
        </template>
      </SlmsPageHeader>

      <v-alert type="info" variant="tonal" density="compact" class="mb-4" border="start">
        <strong>Форматы:</strong> USS <code class="text-caption">3.0</code> (универсальный стандарт) —
        <code class="text-caption">docs/universal-scenario-standard.md</code>; v2 (Cursor) —
        <code class="text-caption">docs/cursor-smartscenario-template.md</code>. Импорт:
        <code class="text-caption">format_version: &quot;2.0&quot;</code> или
        <code class="text-caption">&quot;3.0&quot;</code>. Экспорт: меню «скачать» или
        <code class="text-caption">GET /api/scenarios/export/{slug}?manifest_format=1.1|2.0|3.0</code>.
        В архив подмешиваются связанные модули <code class="text-caption">app.scenarios.*</code> (папка
        <code class="text-caption">scenario/...</code>), поэтому размер может быть заметно больше одного
        <code class="text-caption">scenario.py</code>.
      </v-alert>

      <h2 class="text-subtitle-1 font-weight-medium mb-2">Каталог (все сценарии)</h2>
      <v-data-table
        :headers="headers"
        :items="scenarios"
        :loading="loading"
        density="compact"
        class="slms-data-table elevation-0 rounded-lg border mb-6"
      >
        <template #[`item.actions`]="{ item }">
          <v-menu location="bottom">
            <template #activator="{ props: menuProps }">
              <v-btn
                v-bind="menuProps"
                icon="mdi-download"
                size="small"
                variant="text"
                :loading="exportingKey.startsWith(`${item.slug}|`)"
              />
            </template>
            <v-list density="compact">
              <v-list-item title="Манифест 1.1 (legacy)" @click="exportScenario(item.slug, '1.1')" />
              <v-list-item title="Манифест 2.0 (Cursor)" @click="exportScenario(item.slug, '2.0')" />
              <v-list-item title="USS 3.0" @click="exportScenario(item.slug, '3.0')" />
            </v-list>
          </v-menu>
        </template>
      </v-data-table>

      <h2 class="text-subtitle-1 font-weight-medium mb-2">Пакеты в базе (marketplace)</h2>
      <p class="text-caption text-medium-emphasis mb-3">
        Записи <strong>scenario_definitions</strong> — экспорт .smartscenario тем же действием «скачать».
      </p>
      <v-data-table
        :headers="marketplaceHeaders"
        :items="marketplace"
        :loading="marketplaceLoading"
        density="compact"
        class="slms-data-table elevation-0 rounded-lg border"
      >
        <template #[`item.actions`]="{ item }">
          <v-menu location="bottom">
            <template #activator="{ props: menuProps }">
              <v-btn
                v-bind="menuProps"
                icon="mdi-download"
                size="small"
                variant="text"
                :loading="exportingKey.startsWith(`${item.slug}|`)"
              />
            </template>
            <v-list density="compact">
              <v-list-item title="Манифест 1.1 (legacy)" @click="exportScenario(item.slug, '1.1')" />
              <v-list-item title="Манифест 2.0 (Cursor)" @click="exportScenario(item.slug, '2.0')" />
              <v-list-item title="USS 3.0" @click="exportScenario(item.slug, '3.0')" />
            </v-list>
          </v-menu>
        </template>
      </v-data-table>

      <v-dialog v-model="showImportDialog" max-width="640" scrollable>
        <v-card>
          <v-card-title>Импорт .smartscenario</v-card-title>
          <v-card-text>
            <v-file-input
              v-model="importFile"
              accept=".smartscenario"
              label="Файл .smartscenario"
              variant="outlined"
              density="compact"
              @update:model-value="clearManifestPreview"
            />
            <v-checkbox
              v-model="overwrite"
              label="Заменить сценарий с тем же slug (рекомендуется при повторном импорте)"
              hint="Без этой опции импорт отклонится, если сценарий уже есть в каталоге."
              persistent-hint
            />
            <v-checkbox
              v-model="dryRun"
              label="Только валидация (dry-run) — без записи в БД"
              hint="После успешной проверки покажем манифест SemVer и хеши"
              persistent-hint
            />
            <v-alert
              v-if="importWarnings.length"
              type="warning"
              density="compact"
              variant="tonal"
              class="mt-3 text-body-2"
            >
              <div class="font-weight-medium mb-1">Предупреждения</div>
              <ul class="pl-4 mb-0">
                <li v-for="(w, i) in importWarnings" :key="i">{{ w }}</li>
              </ul>
            </v-alert>
            <v-sheet
              v-if="manifestPreview"
              rounded="lg"
              variant="outlined"
              class="pa-3 mt-3 bg-surface-variant"
            >
              <div class="text-caption text-medium-emphasis mb-1">
                Предпросмотр <strong>manifest.json</strong> (SemVer {{ manifestVersion }})
              </div>
              <pre class="text-caption font-mono text-wrap mb-0" style="white-space: pre-wrap">{{
                manifestJsonFormatted
              }}</pre>
            </v-sheet>
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn variant="text" @click="showImportDialog = false">Отмена</v-btn>
            <v-btn
              color="primary"
              :loading="importLoading"
              :disabled="!importFile"
              @click="doImport"
            >
              {{ dryRun ? "Проверить" : "Импортировать" }}
            </v-btn>
          </v-card-actions>
        </v-card>
      </v-dialog>

      <v-snackbar v-model="snack.show" :color="snack.color" timeout="4000">
        {{ snack.text }}
      </v-snackbar>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { apiDownloadBlob, apiFetch } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";

interface ScenarioRow {
  slug: string;
  title: string;
  category?: string;
  scenario_type?: string;
}

interface MarketplaceRow {
  slug: string;
  title: string;
  version: string;
  scenario_type: string;
  category: string;
  source: string;
  updated_at: string;
}

const scenarios = ref<ScenarioRow[]>([]);
const marketplace = ref<MarketplaceRow[]>([]);
const loading = ref(false);
const marketplaceLoading = ref(false);
/** `slug|1.1` — пока идёт скачивание выбранного формата */
const exportingKey = ref("");
const showImportDialog = ref(false);
const importFile = ref<File | null>(null);
const overwrite = ref(true);
const dryRun = ref(false);
const importLoading = ref(false);
const manifestPreview = ref<Record<string, unknown> | null>(null);
const importWarnings = ref<string[]>([]);
const snack = reactive({ show: false, text: "", color: "success" });

const manifestJsonFormatted = computed(() =>
  manifestPreview.value ? JSON.stringify(manifestPreview.value, null, 2) : "",
);

const manifestVersion = computed(() => {
  const v = manifestPreview.value?.version;
  return typeof v === "string" ? v : "—";
});

const headers = [
  { title: "Slug", key: "slug" },
  { title: "Название", key: "title" },
  { title: "Категория", key: "category" },
  { title: "Тип", key: "scenario_type", value: (r: ScenarioRow) => r.scenario_type ?? "api" },
  { title: "", key: "actions", sortable: false, width: 60 },
];

const marketplaceHeaders = [
  { title: "Slug", key: "slug" },
  { title: "Название", key: "title" },
  { title: "Версия", key: "version" },
  { title: "Источник", key: "source" },
  { title: "Обновлено", key: "updated_at" },
  { title: "", key: "actions", sortable: false, width: 60 },
];

async function loadScenarios() {
  loading.value = true;
  try {
    scenarios.value = await apiFetch<ScenarioRow[]>("/api/scenarios/");
  } finally {
    loading.value = false;
  }
}

async function loadMarketplace() {
  marketplaceLoading.value = true;
  try {
    marketplace.value = await apiFetch<MarketplaceRow[]>("/api/scenarios/marketplace");
  } finally {
    marketplaceLoading.value = false;
  }
}

type ManifestFormat = "1.1" | "2.0" | "3.0";

async function exportScenario(slug: string, manifestFormat: ManifestFormat = "1.1") {
  exportingKey.value = `${slug}|${manifestFormat}`;
  try {
    const q = new URLSearchParams({ manifest_format: manifestFormat });
    const blob = await apiDownloadBlob(`/api/scenarios/export/${encodeURIComponent(slug)}?${q}`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${slug}.smartscenario`;
    a.click();
    URL.revokeObjectURL(url);
  } catch {
    snack.text = "Ошибка экспорта";
    snack.color = "error";
    snack.show = true;
  } finally {
    exportingKey.value = "";
  }
}

function clearManifestPreview() {
  manifestPreview.value = null;
  importWarnings.value = [];
}

function resetImportDialog() {
  clearManifestPreview();
  importFile.value = null;
  overwrite.value = false;
  dryRun.value = false;
}

interface ImportResponse {
  message?: string;
  dry_run?: boolean;
  manifest?: Record<string, unknown> | null;
  warnings?: string[];
}

async function doImport() {
  if (!importFile.value) return;
  importLoading.value = true;
  try {
    const fd = new FormData();
    fd.append("file", importFile.value);
    const data = await apiFetch<ImportResponse>(
      `/api/scenarios/import?overwrite=${overwrite.value}&dry_run=${dryRun.value}`,
      { method: "POST", body: fd },
    );
    importWarnings.value = data.warnings ?? [];
    if (data.manifest) {
      manifestPreview.value = data.manifest;
    }
    snack.text = data.message || "Импорт выполнен";
    snack.color = "success";
    snack.show = true;
    if (data.dry_run) {
      return;
    }
    showImportDialog.value = false;
    clearManifestPreview();
    await Promise.all([loadScenarios(), loadMarketplace()]);
  } catch (e) {
    snack.text = e instanceof Error ? e.message : "Ошибка импорта";
    snack.color = "error";
    snack.show = true;
  } finally {
    importLoading.value = false;
  }
}

watch(showImportDialog, (open) => {
  if (open) {
    clearManifestPreview();
  } else {
    resetImportDialog();
  }
});

onMounted(async () => {
  await Promise.all([loadScenarios(), loadMarketplace()]);
});
</script>
