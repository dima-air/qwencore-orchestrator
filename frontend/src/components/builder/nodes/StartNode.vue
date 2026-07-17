<template>
  <div class="start-node">
    <v-icon size="18" color="success">mdi-play-circle</v-icon>
    <span class="text-caption ml-1 font-weight-bold">Начало</span>
    <Handle type="source" :position="Position.Bottom" />
  </div>
</template>
<script setup lang="ts">
import { Handle, Position } from "@vue-flow/core";
</script>
<style scoped>
.start-node {
  display: flex;
  align-items: center;
  background: rgb(var(--v-theme-surface));
  border: 1.5px solid rgba(var(--v-border-color), 0.5);
  border-left: 4px solid rgb(var(--v-theme-success));
  border-radius: 20px;
  padding: 6px 14px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
</style>
