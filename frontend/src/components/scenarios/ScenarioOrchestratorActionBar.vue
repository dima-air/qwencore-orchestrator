<template>
  <ScenarioOrchestratorBar
    :scenario-slug="scenarioSlug"
    :schedule-payload="schedulePayload"
    :menu-disabled="menuDisabled"
    @orchestrator="$emit('orchestrator')"
    @schedule-created="$emit('schedule-created')"
  >
    <slot />
  </ScenarioOrchestratorBar>
</template>

<script setup lang="ts">
import ScenarioOrchestratorBar from "@/components/scenarios/ScenarioOrchestratorBar.vue";

defineProps<{
  scenarioSlug: string;
  schedulePayload: Record<string, unknown>;
  menuDisabled: boolean;
}>();

defineEmits<{
  orchestrator: [];
  "schedule-created": [];
}>();
</script>
