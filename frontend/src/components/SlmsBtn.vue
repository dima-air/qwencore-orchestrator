<template>
  <v-btn v-bind="$attrs" :density="density" :rounded="rounded" class="slms-btn">
    <slot />
  </v-btn>
</template>

<script setup lang="ts">
defineOptions({ inheritAttrs: false });

withDefaults(
  defineProps<{
    density?: "default" | "comfortable" | "compact";
    /** По умолчанию без скругления — для icon-only и text-кнопок тулбара */
    rounded?: string | boolean | number | undefined;
  }>(),
  {
    density: "compact",
    rounded: undefined,
  },
);
</script>
