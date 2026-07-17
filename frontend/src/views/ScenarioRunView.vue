<template>
  <SlmsAppLayout :title="pageTitle" @logout="runner.logout">
    <v-overlay
      :model-value="runner.scenarioSyncBusy"
      persistent
      scrim-opacity="0.55"
      class="align-center justify-center"
      content-class="slms-scenario-sync-overlay"
    >
      <v-card class="pa-6 text-center" max-width="480" rounded="lg" elevation="10">
        <ProgressLoader
          :model-value="runner.progressPct"
          :message="runner.progressMsg || 'Подождите…'"
          size="compact"
          class="mb-3"
        />
        <p class="text-body-2 text-medium-emphasis mt-2 mb-3">
          Не закрывайте вкладку до завершения.
        </p>
        <v-btn
          color="error"
          variant="text"
          size="small"
          @click="runner.cancelRunningScenario()"
        >
          Прервать
        </v-btn>
      </v-card>
    </v-overlay>

    <v-container fluid class="slms-page scenario-run-page">
      <nav
        class="d-flex align-center flex-wrap ga-3 mb-4 text-body-2 justify-space-between"
        aria-label="Навигация по сценариям"
      >
        <div class="d-flex align-center flex-wrap ga-3">
          <RouterLink to="/scenarios" class="text-primary text-decoration-none font-weight-medium">
            Все сценарии
          </RouterLink>
          <span class="text-medium-emphasis" aria-hidden="true">/</span>
          <span class="text-medium-emphasis">{{ scenario?.title ?? "…" }}</span>
        </div>
        <v-menu v-if="isAdmin && slug" location="bottom end">
          <template #activator="{ props: menuProps }">
            <v-btn
              v-bind="menuProps"
              size="small"
              variant="tonal"
              color="primary"
              prepend-icon="mdi-download"
              :loading="exportingKey.startsWith(`${slug}|`)"
            >
              Экспорт .smartscenario
            </v-btn>
          </template>
          <v-list density="compact" min-width="220">
            <v-list-item title="Манифест 1.1 (legacy)" @click="downloadExport('1.1')" />
            <v-list-item title="Манифест 2.0 (Cursor)" @click="downloadExport('2.0')" />
            <v-list-item title="USS 3.0" @click="downloadExport('3.0')" />
          </v-list>
        </v-menu>
      </nav>

      <v-progress-linear v-if="runLoading" indeterminate color="primary" class="mb-4 rounded" />
      <v-alert v-if="runErr" type="error" class="mb-4" density="compact">
        {{ runErr }}
      </v-alert>
      <v-alert
        v-if="!runLoading && !scenario && !runErr"
        type="warning"
        class="mb-4"
        density="compact"
      >
        Сценарий не найден.
        <RouterLink to="/scenarios" class="text-primary">Вернуться в каталог</RouterLink>
      </v-alert>

      <template v-if="scenario">
        <v-alert
          v-if="!runLoading && !connections.length && needsSdo"
          type="warning"
          variant="tonal"
          class="mb-4"
          density="compact"
        >
          Нет активных подключений СДО. Добавьте подключение на странице
          <RouterLink :to="{ name: 'admin-connections' }" class="text-primary font-weight-medium">«Подключения»</RouterLink>.
        </v-alert>

        <v-tabs v-if="mobile" v-model="mobileTab" class="mb-4" color="primary" density="compact">
          <v-tab value="run">Запуск</v-tab>
          <v-tab value="guide">Инструкция</v-tab>
        </v-tabs>

        <v-row v-if="!mobile" class="scenario-run-layout">
          <v-col cols="12" lg="8">
            <SlmsCard class="pa-4 slms-card">
              <ScenarioConnectionSelect />
              <p class="text-body-2 text-medium-emphasis mb-4">
                {{ scenario.description }}
              </p>
              <ScenarioRunForm :scenario="scenario" />
              <ScenarioRunJournalPanel
                v-if="scenario"
                :slug="slug"
                :result="runner.scenarioLastRunResult"
              />
            </SlmsCard>
          </v-col>
          <v-col cols="12" lg="4">
            <div class="scenario-guide-sticky">
              <SlmsCard class="pa-4 slms-card">
                <ScenarioGuidePanel :guide="scenario.guide" />
              </SlmsCard>
            </div>
          </v-col>
        </v-row>

        <template v-else>
          <v-window v-model="mobileTab">
            <v-window-item value="run">
              <SlmsCard class="pa-4 slms-card mb-4">
                <ScenarioConnectionSelect />
                <p class="text-body-2 text-medium-emphasis mb-4">
                  {{ scenario.description }}
                </p>
                <ScenarioRunForm :scenario="scenario" />
                <ScenarioRunJournalPanel
                  v-if="scenario"
                  :slug="slug"
                  :result="runner.scenarioLastRunResult"
                />
              </SlmsCard>
            </v-window-item>
            <v-window-item value="guide">
              <SlmsCard class="pa-4 slms-card mb-4">
                <ScenarioGuidePanel :guide="scenario.guide" />
              </SlmsCard>
            </v-window-item>
          </v-window>
        </template>
      </template>
    </v-container>

    <v-snackbar v-model="snack.open" :color="snack.color" timeout="10000" multi-line>
      <div>
        <div>{{ snack.text }}</div>
        <div v-if="snack.color === 'success' || snack.color === 'info'" class="mt-2 d-flex ga-4 flex-wrap">
          <RouterLink to="/scenario-runs" class="text-white text-decoration-underline font-weight-medium">
            Открыть журнал сценариев
          </RouterLink>
          <RouterLink to="/orchestrator" class="text-white text-decoration-underline font-weight-medium">
            Открыть оркестратор
          </RouterLink>
        </div>
      </div>
    </v-snackbar>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, provide, ref, toRef, toRefs } from "vue";
import { RouterLink, useRoute } from "vue-router";
import { useDisplay } from "vuetify";

import { apiDownloadBlob } from "@/api/client";
import ProgressLoader from "@/components/ProgressLoader.vue";
import ScenarioConnectionSelect from "@/components/scenarios/ScenarioConnectionSelect.vue";
import ScenarioGuidePanel from "@/components/scenarios/ScenarioGuidePanel.vue";
import ScenarioRunForm from "@/components/scenarios/ScenarioRunForm.vue";
import ScenarioRunJournalPanel from "@/components/scenarios/ScenarioRunJournalPanel.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import { scenarioRunnerInjectionKey } from "@/composables/scenarioRunnerInjection";
import { useScenarioRunner } from "@/composables/useScenarioRunner";
import { currentUserIsAdmin } from "@/utils/jwtPayload";

const route = useRoute();
const { mdAndDown } = useDisplay();
const mobile = mdAndDown;
const mobileTab = ref<"run" | "guide">("run");

const slug = computed(() => {
  const p = route.params.slug;
  return typeof p === "string" ? p : "";
});

const runner = useScenarioRunner(slug);
provide(scenarioRunnerInjectionKey, runner);

const { loading: runLoading, err: runErr, snack, connections } = toRefs(runner);

const scenario = toRef(runner, "scenario");

const pageTitle = computed(() => scenario.value?.title ?? "Сценарий");

const isAdmin = computed(() => currentUserIsAdmin());
const exportingKey = ref("");

const needsSdo = computed(() => scenario.value?.sdo_usage === "required");

type ManifestFormat = "1.1" | "2.0" | "3.0";

async function downloadExport(manifestFormat: ManifestFormat) {
  const s = slug.value;
  if (!s) return;
  exportingKey.value = `${s}|${manifestFormat}`;
  try {
    const q = new URLSearchParams({ manifest_format: manifestFormat });
    const blob = await apiDownloadBlob(`/api/scenarios/export/${encodeURIComponent(s)}?${q}`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${s}.smartscenario`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    snack.value = {
      open: true,
      text: e instanceof Error ? e.message : "Не удалось скачать пакет",
      color: "error",
    };
  } finally {
    exportingKey.value = "";
  }
}
</script>

<style scoped>
.scenario-guide-sticky {
  position: sticky;
  top: 88px;
}

@media (max-width: 1279px) {
  .scenario-guide-sticky {
    position: static;
  }
}
</style>
