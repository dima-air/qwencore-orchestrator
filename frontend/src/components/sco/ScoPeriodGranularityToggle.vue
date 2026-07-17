<template>
  <v-btn-toggle
    v-model="granularity"
    class="sco-granularity-toggle flex-wrap"
    color="primary"
    density="compact"
    divided
    mandatory
    variant="outlined"
  >
    <v-btn value="week" size="small">Неделя</v-btn>
    <v-btn value="month" size="small">Месяц</v-btn>
    <v-btn value="quarter" size="small">Квартал</v-btn>
    <v-btn value="year" size="small">Год</v-btn>
  </v-btn-toggle>
</template>

<script setup lang="ts">
import { inject, type Ref } from "vue";

import type { ScoPeriodGranularity } from "@/api/sco";
import { scoShellPeriodPrefsKey } from "@/composables/scoShellPeriodPrefs";

const prefs = inject(scoShellPeriodPrefsKey);
if (!prefs) {
  throw new Error("ScoPeriodGranularityToggle: используйте внутри ScoShellView");
}

const granularity: Ref<ScoPeriodGranularity> = prefs.granularity;
</script>

<style scoped>
.sco-granularity-toggle :deep(.v-btn) {
  text-transform: none;
}
</style>
