<template>
  <div>
    <v-text-field v-if="needVar" v-model="variable" label="Переменная" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-if="needVal" v-model="valueStr" label="Значение" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-if="needMsg" v-model="message" label="Сообщение" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-if="needProgress" v-model.number="progress" label="Прогресс (%)" type="number" variant="outlined" density="compact" class="mb-2" />
    <v-text-field v-if="needSeconds" v-model.number="seconds" label="Секунды" type="number" variant="outlined" density="compact" class="mb-2" />
    <template v-if="needCondition">
      <v-text-field
        v-model="expression"
        label="Условие (выражение Python)"
        placeholder="например: body.get('ok') is True"
        variant="outlined"
        density="compact"
        class="mb-2"
        hint="Нижние ручки узла: «да» / «нет»"
        persistent-hint
      />
    </template>
    <template v-if="needLoop">
      <v-text-field
        v-model="itemsVariable"
        label="Итерируемая переменная (имя)"
        placeholder="items"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <v-text-field
        v-model="itemVariable"
        label="Элемент цикла (имя)"
        placeholder="item"
        variant="outlined"
        density="compact"
        class="mb-2"
        hint="Тело цикла — узлы, соединённые с нижней ручкой"
        persistent-hint
      />
    </template>
  </div>
</template>
<script setup lang="ts">
import { computed } from "vue";

import { useBuilderConfigModel } from "@/composables/useBuilderConfigModel";

const props = defineProps<{ modelValue: Record<string, unknown>; variables?: unknown[] }>();
const emit = defineEmits<{ "update:modelValue": [v: Record<string, unknown>] }>();

const { configStringField, configNumberField } = useBuilderConfigModel(props, emit);

const variable = configStringField("variable");
const valueStr = configStringField("value");
const message = configStringField("message");
const expression = configStringField("expression");
const itemsVariable = configStringField("items_variable");
const itemVariable = configStringField("item_variable");
const progress = configNumberField("progress");
const seconds = configNumberField("seconds");

const st = computed(() => String(props.modelValue._stepType || ""));
const needVar = computed(() => st.value === "control.set_var");
const needVal = computed(() => st.value === "control.set_var");
const needMsg = computed(() => st.value === "control.log");
const needProgress = computed(() => st.value === "control.log");
const needSeconds = computed(() => st.value === "control.delay");
const needCondition = computed(() => st.value === "control.condition");
const needLoop = computed(() => st.value === "control.loop");
</script>
