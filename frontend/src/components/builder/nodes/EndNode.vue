<template>
  <div class="end-node">
    <Handle type="target" :position="Position.Top" />
    <v-icon size="18" color="error">mdi-stop-circle</v-icon>
    <span class="text-caption ml-1 font-weight-bold">Конец</span>
  </div>
</template>
<script setup lang="ts">
import { Handle, Position } from "@vue-flow/core";
</script>
<style scoped>
.end-node {
  display: flex;
  align-items: center;
  background: rgb(var(--v-theme-surface));
  border: 1.5px solid rgba(var(--v-border-color), 0.5);
  border-left: 4px solid rgb(var(--v-theme-error));
  border-radius: 20px;
  padding: 6px 14px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
</style>
