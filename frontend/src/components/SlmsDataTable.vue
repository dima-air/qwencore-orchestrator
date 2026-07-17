<template>
  <v-data-table
    v-bind="$attrs"
    :headers="headers"
    :items="items"
    :items-per-page="itemsPerPage"
    :no-data-text="noDataText"
    class="slms-data-table elevation-0"
  >
    <template v-for="(_, name) in $slots" #[name]="scope">
      <slot :name="name" v-bind="scope ?? {}" />
    </template>
  </v-data-table>
</template>

<script setup lang="ts">
export type SlmsTableHeader = { title: string; key: string; sortable?: boolean; width?: string };

withDefaults(
  defineProps<{
    headers: readonly SlmsTableHeader[];
    items: readonly unknown[];
    itemsPerPage?: number;
    noDataText?: string;
  }>(),
  {
    itemsPerPage: 25,
    noDataText: "Нет данных",
  },
);

</script>
