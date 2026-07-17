<template>
  <div class="cond-node">
    <Handle type="target" :position="Position.Top" />
    <div class="cond-node__body">
      <v-icon size="16" color="orange" class="mr-1">mdi-call-split</v-icon>
      <span class="text-caption font-weight-medium">{{ data.label }}</span>
    </div>
    <Handle id="true" type="source" :position="Position.Bottom" :style="{ left: '30%' }" />
    <Handle id="false" type="source" :position="Position.Bottom" :style="{ left: '70%' }" />
    <div class="cond-node__labels text-caption text-medium-emphasis">
      <span>да</span><span>нет</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Handle, Position } from "@vue-flow/core";
defineProps<{ data: Record<string, unknown> }>();
</script>

<style scoped>
.cond-node {
  background: rgb(var(--v-theme-surface));
  border: 1.5px solid rgba(var(--v-border-color), 0.5);
  border-left: 4px solid rgb(var(--v-theme-warning));
  border-radius: 8px;
  padding: 8px 12px;
  min-width: 160px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
.cond-node__body {
  display: flex;
  align-items: center;
}
.cond-node__labels {
  display: flex;
  justify-content: space-between;
  font-size: 10px;
  margin-top: 4px;
}
</style>
