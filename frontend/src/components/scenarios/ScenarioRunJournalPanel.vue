<template>
  <div v-if="result" class="scenario-run-journal mt-6">
    <p class="text-subtitle-1 font-weight-medium mb-2">
      Итог выполнения
    </p>
    <ul class="text-body-2 mb-4 pl-4">
      <li v-for="(line, i) in outcomeLines" :key="i">
        {{ line }}
      </li>
    </ul>

    <v-expansion-panels v-if="journalRows.length" class="mb-3" variant="accordion" :model-value="[0]">
      <v-expansion-panel>
        <v-expansion-panel-title>
          Журнал шагов ({{ journalRows.length }})
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <v-table density="compact" class="slms-install-folder-audit-table">
            <thead>
              <tr>
                <th class="text-left" scope="col">
                  Строка
                </th>
                <th class="text-left" scope="col">
                  Шаг
                </th>
                <th class="text-left" scope="col">
                  Статус
                </th>
                <th class="text-end" scope="col">
                  мс
                </th>
                <th class="text-left" scope="col">
                  Детали
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(entry, idx) in journalRows" :key="idx">
                <td>{{ entry.row }}</td>
                <td>{{ entry.step }}</td>
                <td>
                  <v-chip
                    size="small"
                    :color="entry.statusColor === 'default' ? 'grey' : entry.statusColor"
                    variant="flat"
                  >
                    {{ entry.status }}
                  </v-chip>
                </td>
                <td class="text-end">
                  {{ entry.elapsed }}
                </td>
                <td class="text-body-2 text-wrap">
                  {{ entry.detail }}
                </td>
              </tr>
            </tbody>
          </v-table>
        </v-expansion-panel-text>
      </v-expansion-panel>
    </v-expansion-panels>

    <v-expansion-panels variant="accordion">
      <v-expansion-panel>
        <v-expansion-panel-title>
          Технические данные (JSON)
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <pre class="text-body-2 slms-json-pre">{{ jsonPretty }}</pre>
        </v-expansion-panel-text>
      </v-expansion-panel>
    </v-expansion-panels>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { buildJournalRows, buildOutcomeLines, type JournalTableRow } from "@/utils/scenarioRunJournal";

const props = defineProps<{
  slug: string;
  result: Record<string, unknown> | null;
}>();

const outcomeLines = computed(() => buildOutcomeLines(props.result));

const journalRows = computed((): JournalTableRow[] => buildJournalRows(props.slug, props.result));

const jsonPretty = computed(() => {
  if (!props.result) return "";
  try {
    return JSON.stringify(props.result, null, 2);
  } catch {
    return String(props.result);
  }
});

</script>

<style scoped>
.slms-json-pre {
  max-height: 320px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: ui-monospace, monospace;
  font-size: 0.8rem;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(var(--v-theme-surface-variant), 0.35);
}
</style>
