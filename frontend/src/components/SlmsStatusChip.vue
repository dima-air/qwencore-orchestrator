<template>
  <v-chip :color="color" :size="size" variant="flat">
    {{ text }}
  </v-chip>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    /** Активно / выключено */
    mode?: "on-off" | "health";
    /** Только для mode=on-off */
    on?: boolean;
    onText?: string;
    offText?: string;
    /** Для mode=health: ok | error | прочее | null */
    health?: string | null;
    size?: "small" | "default";
  }>(),
  {
    mode: "on-off",
    on: false,
    onText: "Активно",
    offText: "Выкл.",
    health: null,
    size: "small",
  },
);

const color = computed(() => {
  if (props.mode === "health") {
    if (!props.health) return "default";
    if (props.health === "ok") return "success";
    return "error";
  }
  return props.on ? "success" : "default";
});

const text = computed(() => {
  if (props.mode === "health") {
    if (!props.health) return "—";
    return props.health;
  }
  return props.on ? props.onText : props.offText;
});
</script>
