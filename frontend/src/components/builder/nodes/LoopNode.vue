<template>
  <div class="loop-node">
    <Handle type="target" :position="Position.Top" />
    <div class="d-flex align-center">
      <v-icon size="16" color="purple" class="mr-1">mdi-repeat</v-icon>
      <span class="text-caption font-weight-medium">{{ data.label }}</span>
    </div>
    <Handle type="source" :position="Position.Bottom" />
  </div>
</template>
<script setup lang="ts">
import { Handle, Position } from "@vue-flow/core";
defineProps<{ data: Record<string, unknown> }>();
</script>
<style scoped>
.loop-node {
  background: rgb(var(--v-theme-surface));
  border: 1.5px solid rgba(var(--v-border-color), 0.5);
  border-left: 4px solid rgb(var(--v-theme-secondary));
  border-radius: 8px;
  padding: 8px 12px;
  min-width: 160px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
</style>
