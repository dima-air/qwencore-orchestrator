<template>
  <v-dialog
    :model-value="modelValue"
    :max-width="maxWidth"
    @update:model-value="$emit('update:modelValue', $event)"
  >
    <SlmsCard>
      <v-card-title>{{ title }}</v-card-title>
      <v-card-text v-if="$slots.default">
        <slot />
      </v-card-text>
      <v-card-actions class="px-4 pb-4 ga-2">
        <v-spacer />
        <SlmsBtn variant="text" @click="onCancel">
          {{ cancelText }}
        </SlmsBtn>
        <SlmsBtn :color="confirmColor" :loading="loading" @click="$emit('confirm')">
          {{ confirmText }}
        </SlmsBtn>
      </v-card-actions>
    </SlmsCard>
  </v-dialog>
</template>

<script setup lang="ts">
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";

withDefaults(
  defineProps<{
    modelValue: boolean;
    title: string;
    maxWidth?: number | string;
    loading?: boolean;
    confirmColor?: string;
    cancelText?: string;
    confirmText?: string;
  }>(),
  {
    maxWidth: 420,
    confirmColor: "error",
    cancelText: "Отмена",
    confirmText: "Подтвердить",
  },
);

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  confirm: [];
  cancel: [];
}>();

function onCancel() {
  emit("update:modelValue", false);
  emit("cancel");
}
</script>
