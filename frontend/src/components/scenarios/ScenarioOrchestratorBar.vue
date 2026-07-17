<template>
  <div>
    <div class="d-flex flex-wrap align-center ga-2">
      <slot />
      <v-menu location="bottom">
        <template #activator="{ props: menuProps }">
          <SlmsBtn v-bind="menuProps" variant="tonal" :disabled="menuDisabled" icon="mdi-menu-down" />
        </template>
        <v-list density="compact">
          <v-list-item title="Запустить в фон (оркестратор)" @click="$emit('orchestrator')" />
          <v-list-item title="Запуск по расписанию…" @click="scheduleOpen = true" />
        </v-list>
      </v-menu>
    </div>
    <ScenarioScheduleDialog
      v-model="scheduleOpen"
      :scenario-slug="scenarioSlug"
      :payload-template="schedulePayload"
      @created="$emit('schedule-created')"
    />
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import ScenarioScheduleDialog from "@/components/scenarios/ScenarioScheduleDialog.vue";

defineProps<{
  scenarioSlug: string;
  schedulePayload: Record<string, unknown>;
  menuDisabled: boolean;
}>();

defineEmits<{
  orchestrator: [];
  "schedule-created": [];
}>();

const scheduleOpen = ref(false);
</script>
