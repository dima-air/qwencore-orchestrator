<template>
  <v-card
    v-bind="$attrs"
    :rounded="rounded"
    :elevation="elevation"
    class="slms-card"
    :class="{ 'slms-card--flat': isFlat }"
  >
    <slot />
  </v-card>
</template>

<script setup lang="ts">
import { computed } from "vue";

defineOptions({ inheritAttrs: false });

const props = withDefaults(
  defineProps<{
    rounded?: string | boolean | number;
    elevation?: string | number;
  }>(),
  {
    rounded: "lg",
    elevation: 0,
  },
);

const isFlat = computed(() => Number(props.elevation) === 0);
</script>

<style scoped>
/* Enterprise dense: без тени, тонкая граница; при elevation > 0 — как в Vuetify */
.slms-card--flat {
  border: 1px solid var(--sdo-border);
  box-shadow: none !important;
}
</style>
