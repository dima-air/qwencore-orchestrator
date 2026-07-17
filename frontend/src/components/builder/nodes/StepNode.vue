<template>
  <div class="step-node" :class="[`step-node--${stepGroup}`]">
    <Handle type="target" :position="Position.Top" />
    <div class="step-node__body">
      <v-icon size="16" :color="iconColor" class="mr-1">{{ icon }}</v-icon>
      <span class="step-node__label text-caption">{{ data.label }}</span>
    </div>
    <Handle type="source" :position="Position.Bottom" />
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { Handle, Position } from "@vue-flow/core";

const props = defineProps<{ data: Record<string, unknown> }>();

const stepGroup = computed(() => {
  const t = String(props.data.stepType ?? "");
  if (t.startsWith("browser.")) return "browser";
  if (t.startsWith("api.")) return "api";
  if (t.startsWith("file.")) return "file";
  if (t.startsWith("ai.")) return "ai";
  return "control";
});

const iconColor = computed(() => {
  const m: Record<string, string> = {
    browser: "blue", api: "green", file: "orange", ai: "purple", control: "grey",
  };
  return m[stepGroup.value] || "grey";
});

const icon = computed(() => props.data.icon || "mdi-puzzle");
</script>

<style scoped>
.step-node {
  background: rgb(var(--v-theme-surface));
  border: 1.5px solid rgba(var(--v-border-color), 0.6);
  border-radius: 8px;
  padding: 8px 12px;
  min-width: 160px;
  max-width: 240px;
  box-shadow: 0 1px 4px rgba(0,0,0,.08);
}
.step-node--browser { border-color: rgba(33,150,243,.4); }
.step-node--api     { border-color: rgba(76,175,80,.4); }
.step-node--file    { border-color: rgba(255,152,0,.4); }
.step-node--ai      { border-color: rgba(156,39,176,.4); }
.step-node__body { display: flex; align-items: center; }
.step-node__label { font-size: 12px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
