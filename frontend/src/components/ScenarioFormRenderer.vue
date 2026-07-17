<template>
  <div class="scenario-form-fields">
    <template v-for="key in keys" :key="key">
      <v-text-field
        v-if="fieldKind(key) === 'integer'"
        :model-value="intModel(key)"
        :label="label(key)"
        type="number"
        density="compact"
        class="mb-2"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="setInt(key, $event)"
      />
      <div v-else-if="fieldKind(key) === 'boolean'" class="mb-2">
        <v-checkbox
          :model-value="booleanModel(key)"
          :label="label(key)"
          density="compact"
          color="primary"
          hide-details
          @update:model-value="patch(key, Boolean($event))"
        />
        <p v-if="hint(key)" class="text-caption text-medium-emphasis ms-10 mt-n2">
          {{ hint(key) }}
        </p>
      </div>
      <v-select
        v-else-if="fieldKind(key) === 'enum_string'"
        :model-value="stringModel(key)"
        :items="enumLabeledItems(specFor(key))"
        item-title="title"
        item-value="value"
        :label="label(key)"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        density="compact"
        class="mb-2"
        @update:model-value="setString(key, $event as string | null)"
      />
      <v-textarea
        v-else-if="fieldKind(key) === 'textarea_string'"
        :model-value="stringModel(key)"
        :label="label(key)"
        rows="8"
        auto-grow
        density="compact"
        class="mb-4"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="setString(key, $event as string | null)"
      />
      <v-text-field
        v-else-if="fieldKind(key) === 'password_string'"
        :model-value="stringModel(key)"
        :label="label(key)"
        type="password"
        autocomplete="off"
        density="compact"
        class="mb-2"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="setString(key, $event)"
      />
      <v-text-field
        v-else-if="fieldKind(key) === 'date_string'"
        :model-value="stringModel(key)"
        :label="label(key)"
        type="date"
        density="compact"
        class="mb-2"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="setString(key, $event as string | null)"
      />
      <v-combobox
        v-else-if="fieldKind(key) === 'preset_string'"
        :model-value="stringModel(key)"
        :items="presetComboItems(specFor(key))"
        item-title="title"
        item-value="value"
        :label="label(key)"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        density="compact"
        class="mb-2"
        clearable
        :rules="fieldRules(key)"
        @update:model-value="onPresetString(key, $event)"
      />
      <v-text-field
        v-else-if="fieldKind(key) === 'string'"
        :model-value="stringModel(key)"
        :label="label(key)"
        density="compact"
        class="mb-2"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="setString(key, $event)"
      />
      <v-textarea
        v-else-if="fieldKind(key) === 'int_array'"
        :model-value="intArrayToMultiline(model[key])"
        :label="label(key)"
        rows="5"
        density="compact"
        class="mb-4"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="patch(key, parseIdsText(String($event ?? '')))"
      />
      <v-textarea
        v-else-if="fieldKind(key) === 'rows'"
        :model-value="prodlenieRowsToText(model[key])"
        :label="label(key)"
        placeholder="12345 2025-12-31&#10;12346 2026-01-15"
        rows="8"
        density="compact"
        class="mb-4"
        :hint="hint(key)"
        :persistent-hint="!!hint(key)"
        :rules="fieldRules(key)"
        @update:model-value="patch(key, parseProdlenieLines(String($event ?? '')))"
      />
      <v-alert
        v-else-if="fieldKind(key) === 'skip'"
        type="warning"
        variant="tonal"
        density="compact"
        class="mb-2"
      >
        Поле <code>{{ key }}</code> ({{ label(key) }}) не поддерживается виджетом формы — проверьте
        <code>parameters_schema</code>.
      </v-alert>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import {
  enumLabeledItems,
  fieldLabel,
  intArrayToMultiline,
  isArrayOfIntegers,
  isDateString,
  isEnumString,
  isPasswordString,
  isPresetString,
  isRowsField,
  isTextareaString,
  orderedPropertyKeys,
  parseIdsText,
  parseProdlenieLines,
  presetComboItems,
  prodlenieRowsToText,
  type JsonSchemaProperty,
  type ParametersSchema,
} from "@/utils/scenarioSchema";

const props = defineProps<{
  schema: Record<string, unknown>;
  modelValue: Record<string, unknown>;
}>();

const emit = defineEmits<{
  (e: "update:modelValue", v: Record<string, unknown>): void;
}>();

const schema = computed(() => props.schema as ParametersSchema);

const keys = computed(() => orderedPropertyKeys(schema.value));

function specFor(key: string): JsonSchemaProperty {
  return (schema.value.properties ?? {})[key] ?? {};
}

function label(key: string): string {
  return fieldLabel(key, specFor(key));
}

function hint(key: string): string {
  const d = specFor(key).description;
  return typeof d === "string" && d.trim() ? d.trim() : "";
}

const model = computed(() => props.modelValue ?? {});

function patch(key: string, value: unknown) {
  emit("update:modelValue", { ...model.value, [key]: value });
}

function fieldKind(
  key: string,
):
  | "integer"
  | "boolean"
  | "enum_string"
  | "textarea_string"
  | "password_string"
  | "date_string"
  | "preset_string"
  | "string"
  | "int_array"
  | "rows"
  | "skip" {
  const s = specFor(key);
  if (s.type === "integer" || s.type === "number") return "integer";
  if (s.type === "boolean") return "boolean";
  if (isEnumString(s)) return "enum_string";
  if (isTextareaString(s)) return "textarea_string";
  if (isPasswordString(s)) return "password_string";
  if (s.type === "string" && isDateString(s)) return "date_string";
  if (s.type === "string" && isPresetString(s)) return "preset_string";
  if (s.type === "string") return "string";
  if (isArrayOfIntegers(s)) return "int_array";
  if (isRowsField(s)) return "rows";
  return "skip";
}

function onPresetString(key: string, raw: unknown) {
  if (raw === null || raw === undefined || raw === "") {
    patch(key, "");
    return;
  }
  if (typeof raw === "object" && raw !== null && "value" in raw) {
    patch(key, String((raw as { value: string }).value));
    return;
  }
  patch(key, String(raw));
}

function intModel(key: string): number | string {
  const v = model.value[key];
  if (v === null || v === undefined) return "";
  if (typeof v === "number" && Number.isFinite(v)) return v;
  if (typeof v === "string" && v !== "") {
    const n = Number(v);
    if (Number.isFinite(n)) return n;
  }
  return "";
}

function setInt(key: string, raw: string | number | null) {
  if (raw === "" || raw === null) {
    patch(key, null);
    return;
  }
  const n = typeof raw === "number" ? raw : Number(raw);
  patch(key, Number.isFinite(n) ? Math.trunc(n) : 0);
}

function stringModel(key: string): string {
  const v = model.value[key];
  return typeof v === "string" ? v : v == null ? "" : String(v);
}

function setString(key: string, raw: string | null) {
  patch(key, raw ?? "");
}

function booleanModel(key: string): boolean {
  return model.value[key] === true;
}

function isFieldRequired(key: string): boolean {
  return (schema.value.required ?? []).includes(key);
}

/** Правила Vuetify для полей по required и ограничениям JSON Schema. */
function fieldRules(key: string): Array<(v: unknown) => true | string> {
  const spec = specFor(key);
  const kind = fieldKind(key);
  const rules: Array<(v: unknown) => true | string> = [];

  if (isFieldRequired(key)) {
    if (kind === "integer") {
      rules.push((v) => {
        if (v === "" || v === null || v === undefined) return "Обязательное поле";
        const n = typeof v === "number" ? v : Number(v);
        return Number.isFinite(n) ? true : "Укажите целое число";
      });
    } else if (kind === "enum_string") {
      rules.push((v) => (v != null && String(v) !== "") || "Выберите значение");
    } else if (
      kind === "string" ||
      kind === "password_string" ||
      kind === "textarea_string" ||
      kind === "preset_string"
    ) {
      rules.push((v) => (v != null && String(v).trim() !== "") || "Обязательное поле");
    } else if (kind === "int_array") {
      rules.push(
        (v) => parseIdsText(String(v ?? "")).length > 0 || "Укажите хотя бы один идентификатор",
      );
    } else if (kind === "rows") {
      rules.push(
        (v) =>
          parseProdlenieLines(String(v ?? "")).length > 0 ||
          "Укажите строки: measure_id и дата YYYY-MM-DD",
      );
    } else if (kind === "date_string") {
      rules.push((v) => {
        const s = String(v ?? "").trim();
        if (!s) return isFieldRequired(key) ? "Укажите дату" : true;
        return /^\d{4}-\d{2}-\d{2}$/.test(s) || "Формат: YYYY-MM-DD";
      });
    }
  }

  if (typeof spec.minLength === "number" && spec.minLength > 0) {
    const min = spec.minLength;
    rules.push((v) => String(v ?? "").length >= min || `Минимум ${min} символов`);
  }
  if (typeof spec.maxLength === "number" && spec.maxLength >= 0) {
    const max = spec.maxLength;
    rules.push((v) => String(v ?? "").length <= max || `Не более ${max} символов`);
  }
  if (kind === "integer") {
    if (typeof spec.minimum === "number") {
      const lo = spec.minimum;
      rules.push((v) => {
        if (v === "" || v === null || v === undefined) return true;
        const n = typeof v === "number" ? v : Number(v);
        return (Number.isFinite(n) && n >= lo) || `Не меньше ${lo}`;
      });
    }
    if (typeof spec.maximum === "number") {
      const hi = spec.maximum;
      rules.push((v) => {
        if (v === "" || v === null || v === undefined) return true;
        const n = typeof v === "number" ? v : Number(v);
        return (Number.isFinite(n) && n <= hi) || `Не больше ${hi}`;
      });
    }
  }

  return rules;
}
</script>
