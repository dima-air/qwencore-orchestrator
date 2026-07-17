<template>
  <div class="slms-page-header">
    <v-row dense align="center">
      <v-col>
        <h1 v-if="title" class="text-h6 font-weight-bold mb-0">{{ title }}</h1>
        <p v-if="subtitle" class="text-body-2 text-medium-emphasis mt-1 mb-0">{{ subtitle }}</p>
        <slot />
      </v-col>
      <v-col v-if="$slots.actions" cols="auto" class="d-flex gap-2 flex-wrap align-center justify-end">
        <slot name="actions" />
      </v-col>
    </v-row>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  title?: string;
  subtitle?: string;
}>();
</script>

<style scoped>
.slms-page-header {
  margin-bottom: var(--slms-space-3, 12px);
}
</style>
