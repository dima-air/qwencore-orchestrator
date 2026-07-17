<template>
  <SlmsAppLayout title="Дашборд СЦО" @logout="logout">
    <v-container fluid class="slms-page slms-page--wide sco-shell">
      <v-tabs :model-value="route.name" class="sco-tabs mb-4" color="primary" density="compact">
        <v-tab v-for="l in tabs" :key="l.to" :to="l.to" :value="l.name">
          {{ l.title }}
        </v-tab>
      </v-tabs>
      <router-view />
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { provide, ref, watch } from "vue";
import { useRoute } from "vue-router";

import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import { useLogout } from "@/composables/useLogout";
import {
  readGranularityFromStorage,
  readIncludeEmptyPeriodsFromStorage,
  scoShellPeriodPrefsKey,
  writeGranularityToStorage,
  writeIncludeEmptyPeriodsToStorage,
} from "@/composables/scoShellPeriodPrefs";

const { logout } = useLogout();
const route = useRoute();

const includePeriodsWithoutData = ref(readIncludeEmptyPeriodsFromStorage());
watch(includePeriodsWithoutData, (v) => {
  writeIncludeEmptyPeriodsToStorage(v);
});

const granularity = ref(readGranularityFromStorage());
watch(granularity, (v) => {
  writeGranularityToStorage(v);
});

provide(scoShellPeriodPrefsKey, { includePeriodsWithoutData, granularity });

const tabs = [
  { name: "sco-overview", to: "/sco/overview", title: "Обзор" },
  { name: "sco-quality", to: "/sco/quality", title: "Качество" },
  { name: "sco-quantity", to: "/sco/quantity", title: "Объёмы" },
  { name: "sco-digital", to: "/sco/digital-services", title: "Цифровые сервисы" },
  { name: "sco-ai", to: "/sco/ai", title: "ИИ-помощник" },
  { name: "sco-sync", to: "/sco/sync", title: "Синхронизация" },
  { name: "sco-settings", to: "/sco/settings", title: "Настройки СЦО" },
] as const;
</script>

<style>
.sco-shell .slms-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.sco-shell .slms-toolbar--spread {
  justify-content: space-between;
}

.sco-shell .sco-toolbar-period {
  max-width: 260px;
}

.sco-tabs .v-tab {
  font-size: 13px !important;
  text-transform: none !important;
  letter-spacing: 0 !important;
  min-width: 0 !important;
  padding: 0 14px !important;
}

.sco-shell .sco-dash-card {
  padding: 10px 12px;
}
.sco-shell .sco-dash-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
  gap: 8px;
  flex-wrap: wrap;
}
.sco-shell .sco-dash-card__title {
  font-size: 13px;
  font-weight: 600;
  color: #374151;
}
.sco-shell .sco-dash-card__empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 200px;
  color: #9ca3af;
  font-size: 13px;
}

.sco-shell .sco-switch-empty .v-label {
  font-size: 12px !important;
}
</style>
