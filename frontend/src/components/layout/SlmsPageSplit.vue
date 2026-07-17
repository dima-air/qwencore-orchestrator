<template>
  <v-row dense class="slms-page-split">
    <v-col :cols="12" :md="mainMd">
      <slot name="main" />
    </v-col>
    <v-col :cols="12" :md="sideMd">
      <slot name="side" />
    </v-col>
  </v-row>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    /** Vuetify cols для основной колонки (md и выше) */
    mainMd?: number | string;
    /** Vuetify cols для боковой колонки */
    sideMd?: number | string;
  }>(),
  {
    mainMd: 7,
    sideMd: 5,
  },
);
</script>
