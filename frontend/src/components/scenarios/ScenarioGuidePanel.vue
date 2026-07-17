<template>
  <div class="scenario-guide-panel" aria-label="Инструкция по сценарию">
    <h2 class="text-subtitle-1 font-weight-bold mb-3 slms-guide-title">Как запустить</h2>
    <v-expansion-panels v-model="openPanels" multiple variant="accordion" class="slms-guide-panels">
      <v-expansion-panel v-if="guide.summary" value="summary">
        <v-expansion-panel-title class="text-body-2 font-weight-medium">
          Кратко
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <div class="slms-md text-body-2" v-html="md(guide.summary)" />
        </v-expansion-panel-text>
      </v-expansion-panel>
      <v-expansion-panel v-if="guide.prerequisites.trim()" value="pre">
        <v-expansion-panel-title class="text-body-2 font-weight-medium">
          Требования
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <div class="slms-md text-body-2" v-html="md(guide.prerequisites)" />
        </v-expansion-panel-text>
      </v-expansion-panel>
      <v-expansion-panel v-if="guide.steps.trim()" value="steps">
        <v-expansion-panel-title class="text-body-2 font-weight-medium">
          Шаги
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <div class="slms-md text-body-2" v-html="md(guide.steps)" />
        </v-expansion-panel-text>
      </v-expansion-panel>
      <v-expansion-panel v-if="guide.warnings.trim()" value="warn">
        <v-expansion-panel-title class="text-body-2 font-weight-medium text-warning">
          Важно
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <div class="slms-md text-body-2" v-html="md(guide.warnings)" />
        </v-expansion-panel-text>
      </v-expansion-panel>
    </v-expansion-panels>
  </div>
</template>

<script setup lang="ts">
import { marked } from "marked";
import { ref, watch } from "vue";

import type { ScenarioGuide } from "@/types/scenario";

const props = defineProps<{
  guide: ScenarioGuide;
}>();

marked.setOptions({ gfm: true, breaks: true });

function md(s: string): string {
  if (!s.trim()) return "";
  return marked.parse(s, { async: false }) as string;
}

/** По умолчанию открыт только блок «Кратко». */
const openPanels = ref<string[]>([]);

watch(
  () => props.guide,
  (g) => {
    openPanels.value = g.summary?.trim() ? ["summary"] : [];
  },
  { immediate: true, deep: true },
);
</script>

<style scoped>
.slms-guide-title {
  font-family: var(--slms-font-display, inherit);
  color: var(--slms-color-text, inherit);
}

.slms-guide-panels :deep(.v-expansion-panel) {
  border-radius: var(--slms-radius-md, 8px) !important;
  margin-bottom: 8px;
  overflow: hidden;
  box-shadow: var(--slms-shadow-soft, none);
}

.slms-md :deep(p) {
  margin: 0 0 0.5rem;
}

.slms-md :deep(ul),
.slms-md :deep(ol) {
  margin: 0 0 0.5rem;
  padding-left: 1.25rem;
}

.slms-md :deep(code) {
  font-size: 0.9em;
  background: rgba(30, 58, 95, 0.08);
  padding: 0.1em 0.35em;
  border-radius: 4px;
}

.slms-md :deep(strong) {
  font-weight: 600;
}
</style>
