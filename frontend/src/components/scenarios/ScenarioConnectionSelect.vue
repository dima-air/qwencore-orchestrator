<template>
  <div v-if="scenario" class="mb-4">
    <p v-if="usage === 'none'" class="text-caption text-medium-emphasis">
      Этот сценарий <strong>не использует</strong> подключение СДО Mirapolis.
    </p>
    <template v-else>
      <v-select
        :model-value="r.connId"
        :items="r.connections"
        item-title="name"
        item-value="id"
        label="Подключение СДО"
        density="compact"
        :disabled="!r.connections.length"
        @update:model-value="setConn"
      />
      <p class="text-caption text-medium-emphasis mt-2">
        <template v-if="usage === 'optional'">
          Подключение может не понадобиться для всех шагов — см. инструкцию.
        </template>
        <template v-else>
          Учётные данные берутся из выбранного подключения (см. инструкцию).
        </template>
      </p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, inject } from "vue";

import { scenarioRunnerInjectionKey } from "@/composables/scenarioRunnerInjection";

const r = inject(scenarioRunnerInjectionKey)!;

const scenario = computed(() => r.scenario);
const usage = computed(() => scenario.value?.sdo_usage ?? "required");

function setConn(v: string | null) {
  r.connId = v;
}
</script>
