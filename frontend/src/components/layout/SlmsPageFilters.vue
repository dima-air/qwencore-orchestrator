<template>
  <div class="slms-page-filters">
    <div class="pa-3 slms-surface-panel rounded-lg">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts"></script>

<style scoped>
.slms-page-filters {
  margin-bottom: var(--slms-space-3, 12px);
}
</style>
