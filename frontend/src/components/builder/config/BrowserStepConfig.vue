<template>
  <div>
    <!-- goto: URL + режим -->
    <template v-if="stepType === 'browser.goto'">
      <v-select
        v-model="urlMode"
        :items="urlModeItems"
        label="Источник URL"
        variant="outlined"
        density="compact"
        hide-details
        class="mb-2"
      />
      <v-text-field
        v-if="urlMode === 'literal'"
        v-model="url"
        label="URL"
        hint="Адрес страницы входа (https://…)"
        persistent-hint
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <template v-else-if="urlMode === 'variable'">
        <v-text-field
          v-model="urlVariable"
          label="Имя переменной сценария"
          hint="Должна быть задана в «Переменные»"
          persistent-hint
          variant="outlined"
          density="compact"
          class="mb-2"
        />
        <div class="d-flex flex-wrap align-center gap-1 mb-2">
          <span class="text-caption text-medium-emphasis">Типовое имя:</span>
          <v-chip size="x-small" variant="tonal" color="primary" @click="applyGotoUrlVarPreset('start_url')">
            start_url
          </v-chip>
        </div>
      </template>
      <v-text-field
        v-else
        v-model="urlKwargKey"
        label="Ключ в kwargs"
        hint="Тот же ключ в JSON на вкладке «Параметры» отладки"
        persistent-hint
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <div v-if="urlMode === 'kwarg'" class="d-flex flex-wrap align-center gap-1 mb-2">
        <span class="text-caption text-medium-emphasis">Типовой ключ:</span>
        <v-chip size="x-small" variant="tonal" color="secondary" @click="applyGotoUrlKwargPreset('start_url')">
          start_url
        </v-chip>
      </div>
    </template>

    <!-- click, wait, get_text: селектор -->
    <v-text-field
      v-if="['browser.click', 'browser.wait', 'browser.get_text'].includes(stepType)"
      v-model="url"
      label="CSS или текстовый селектор"
      hint="Напр. #login, [name=password], text=Войти"
      persistent-hint
      variant="outlined"
      density="compact"
      class="mb-2"
    />

    <!-- fill: селектор + значение с режимом -->
    <template v-if="stepType === 'browser.fill'">
      <v-text-field
        v-model="url"
        label="Селектор поля"
        hint="Напр. #username, input[name=email]"
        persistent-hint
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <div class="d-flex flex-wrap align-center gap-1 mb-2">
        <span class="text-caption text-medium-emphasis">Частые селекторы:</span>
        <v-chip
          v-for="h in fillSelectorHints"
          :key="h.value"
          size="x-small"
          variant="outlined"
          @click="applyUrlHint(h.value)"
        >
          {{ h.label }}
        </v-chip>
      </div>
      <v-select
        v-model="valueMode"
        :items="valueModeItems"
        label="Источник значения"
        variant="outlined"
        density="compact"
        hide-details
        class="mb-2"
      />
      <v-text-field
        v-if="valueMode === 'literal'"
        v-model="valueStr"
        label="Текст"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <template v-else-if="valueMode === 'variable'">
        <v-text-field
          v-model="valueVariable"
          label="Имя переменной сценария"
          hint="Из диалога «Переменные»"
          persistent-hint
          variant="outlined"
          density="compact"
          class="mb-2"
        />
        <div class="d-flex flex-wrap align-center gap-1 mb-2">
          <span class="text-caption text-medium-emphasis">Типовые имена:</span>
          <v-chip size="x-small" variant="tonal" color="primary" @click="applyValueVarPreset('username')">
            username
          </v-chip>
          <v-chip size="x-small" variant="tonal" color="primary" @click="applyValueVarPreset('password')">
            password
          </v-chip>
        </div>
      </template>
      <v-text-field
        v-else
        v-model="valueKwargKey"
        label="Ключ в kwargs"
        hint="Параметр запуска (JSON kwargs)"
        persistent-hint
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <div v-if="valueMode === 'kwarg'" class="d-flex flex-wrap align-center gap-1 mb-2">
        <span class="text-caption text-medium-emphasis">Типовые ключи:</span>
        <v-chip
          v-for="key in authKwargKeys"
          :key="key"
          size="x-small"
          variant="tonal"
          color="secondary"
          @click="applyValueKwargPreset(key)"
        >
          {{ key }}
        </v-chip>
      </div>
    </template>

    <v-text-field
      v-if="stepType === 'browser.press'"
      v-model="keyStr"
      label="Клавиша"
      hint="Enter, Tab, Escape или сочетание: Control+Enter"
      persistent-hint
      variant="outlined"
      density="compact"
      class="mb-2"
    />

    <template v-if="stepType === 'browser.select_option'">
      <v-text-field
        v-model="url"
        label="Селектор элемента select"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <v-select
        v-model="optionMode"
        :items="optionModeItems"
        label="По значению или подписи"
        variant="outlined"
        density="compact"
        hide-details
        class="mb-2"
      />
      <v-text-field
        v-model="optionValueStr"
        label="Значение или label"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
    </template>

    <template v-if="stepType === 'browser.upload'">
      <v-text-field
        v-model="url"
        label="Селектор input[type=file]"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <v-text-field
        v-model="pathStr"
        label="Путь к файлу на сервере"
        hint="Файл должен быть доступен процессу Celery"
        persistent-hint
        variant="outlined"
        density="compact"
        class="mb-2"
      />
    </template>

    <template v-if="stepType === 'browser.download'">
      <v-text-field
        v-model="url"
        label="Селектор элемента, открывающего загрузку"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <v-text-field
        v-model="pathStr"
        label="Сохранить как (путь)"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
    </template>

    <v-text-field
      v-if="stepType === 'browser.get_text'"
      v-model="variable"
      label="Имя переменной (результат)"
      variant="outlined"
      density="compact"
      class="mb-2"
    />
    <v-text-field
      v-if="stepType === 'browser.wait'"
      v-model.number="timeout"
      label="Таймаут (мс)"
      type="number"
      variant="outlined"
      density="compact"
      class="mb-2"
    />

    <template v-if="stepType === 'browser.screenshot'">
      <v-text-field
        v-model="pathStr"
        label="Путь файла"
        variant="outlined"
        density="compact"
        class="mb-2"
      />
      <v-switch v-model="fullPage" label="Полная страница" density="compact" color="primary" />
    </template>
  </div>
</template>
<script setup lang="ts">
import { computed } from "vue";

import { useBuilderConfigModel } from "@/composables/useBuilderConfigModel";
import { AUTH_KWARG_KEYS, FILL_SELECTOR_HINTS } from "@/constants/scenarioVariablePresets";

const props = defineProps<{ modelValue: Record<string, unknown>; variables?: unknown[] }>();
const emit = defineEmits<{ "update:modelValue": [v: Record<string, unknown>] }>();

const { configStringField, configNumberField, configBoolField } = useBuilderConfigModel(props, emit);

const url = configStringField("url");
const valueStr = configStringField("value");
const variable = configStringField("variable");
const timeout = configNumberField("timeout");
const fullPage = configBoolField("full_page");
const pathStr = configStringField("path");
const keyStr = configStringField("key");
const urlVariable = configStringField("url_variable");
const urlKwargKey = configStringField("url_kwarg_key");
const valueVariable = configStringField("value_variable");
const valueKwargKey = configStringField("value_kwarg_key");
const optionValueStr = configStringField("option_value");

const stepType = computed(() => String(props.modelValue._stepType ?? ""));

const fillSelectorHints = FILL_SELECTOR_HINTS;
const authKwargKeys = [...AUTH_KWARG_KEYS];

function applyUrlHint(sel: string) {
  patch({ url: sel });
}

function applyValueVarPreset(name: string) {
  patch({ value_mode: "variable", value_variable: name });
}

function applyValueKwargPreset(key: string) {
  patch({ value_mode: "kwarg", value_kwarg_key: key });
}

function applyGotoUrlVarPreset(name: string) {
  patch({ url_mode: "variable", url_variable: name });
}

function applyGotoUrlKwargPreset(key: string) {
  patch({ url_mode: "kwarg", url_kwarg_key: key });
}

const urlModeItems = [
  { title: "Указать в шаге (URL)", value: "literal" },
  { title: "Переменная сценария", value: "variable" },
  { title: "Параметр запуска (kwargs)", value: "kwarg" },
];

const valueModeItems = [
  { title: "Текст в шаге", value: "literal" },
  { title: "Переменная сценария", value: "variable" },
  { title: "Параметр запуска (kwargs)", value: "kwarg" },
];

const optionModeItems = [
  { title: "Атрибут value", value: "value" },
  { title: "По видимой подписи (label)", value: "label" },
];

function patch(partial: Record<string, unknown>) {
  emit("update:modelValue", { ...props.modelValue, ...partial });
}

const urlMode = computed({
  get: () => {
    const v = props.modelValue.url_mode;
    if (v === null || v === undefined || v === "") return "literal";
    return String(v);
  },
  set: (val: string) => patch({ url_mode: val }),
});

const valueMode = computed({
  get: () => {
    const v = props.modelValue.value_mode;
    if (v === null || v === undefined || v === "") return "literal";
    return String(v);
  },
  set: (val: string) => patch({ value_mode: val }),
});

const optionMode = computed({
  get: () => {
    const v = props.modelValue.option_mode;
    if (v === null || v === undefined || v === "") return "value";
    return String(v);
  },
  set: (val: string) => patch({ option_mode: val }),
});
</script>
