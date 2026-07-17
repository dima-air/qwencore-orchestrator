<!--
  @file SlmsPortalBrand.vue
  @description Логотип РЖД + название SmartLMS (как Logo в EchoReg).
-->
<template>
  <component
    :is="isLink ? 'router-link' : 'div'"
    v-bind="isLink ? { to } : {}"
    class="slms-portal-brand d-flex flex-column text-decoration-none"
    :class="{ 'slms-portal-brand--sidebar': variant === 'sidebar', 'slms-portal-brand--login': variant === 'login' }"
  >
    <div class="d-flex align-center" :class="variant === 'sidebar' ? 'gap-3' : 'gap-3 justify-center'">
      <img
        src="/Logo-RZD.png"
        alt="РЖД"
        class="slms-portal-brand__logo shrink-0"
        :width="logoPx"
        :height="logoPx"
      >
      <span
        class="slms-portal-brand__title font-weight-semibold"
        :class="variant === 'sidebar' ? 'text-body-1 text-white' : 'text-h5 text-high-emphasis'"
      >
        {{ title }}
      </span>
    </div>
    <div
      v-if="subtitle"
      class="text-caption mt-2"
      :class="variant === 'sidebar' ? 'text-white text-opacity-70' : 'text-medium-emphasis text-center'"
    >
      {{ subtitle }}
    </div>
  </component>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    /** Куда ведёт клик (не задано — без ссылки) */
    to?: string;
    title?: string;
    subtitle?: string;
    variant?: "sidebar" | "login";
  }>(),
  {
    to: undefined,
    title: "SmartLMS",
    subtitle: "",
    variant: "sidebar",
  },
);

const isLink = computed(() => typeof props.to === "string" && props.to.length > 0);
const logoPx = computed(() => (props.variant === "login" ? 44 : 40));
</script>

<style scoped>
.slms-portal-brand__logo {
  object-fit: contain;
}
</style>
