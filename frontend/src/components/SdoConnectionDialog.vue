<template>
  <v-dialog :model-value="modelValue" max-width="640" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <SlmsCard>
      <v-card-title class="text-h6" style="font-family: var(--slms-font-display)">
        {{ isEdit ? "Изменить подключение" : "Новое подключение СДО" }}
      </v-card-title>
      <v-card-text>
        <v-form ref="formRef" v-model="valid">
          <v-text-field v-model="fields.name" label="Имя" :rules="[rules.required]" density="compact" class="mb-2" />
          <v-text-field
            v-model="fields.base_url"
            label="Базовый URL"
            placeholder="https://sdo.example.com"
            :rules="[rules.required]"
            density="compact"
            class="mb-2"
          />
          <v-text-field v-model="fields.appid" label="App ID (API)" :rules="[rules.required]" density="compact" class="mb-2" />
          <v-text-field
            v-model="fields.secretkey"
            :label="isEdit ? 'Новый secret key (оставьте пустым, чтобы не менять)' : 'Secret key'"
            type="password"
            :rules="isEdit ? [] : [rules.required]"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-select
            v-model="fields.environment"
            :items="envItems"
            label="Среда"
            density="compact"
            class="mb-2"
          />
          <v-text-field v-model="fields.api_version" label="Версия API" density="compact" class="mb-2" />
          <v-switch v-model="fields.verify_tls" label="Проверять TLS-сертификат" color="primary" class="mb-1" />
          <v-switch v-model="fields.is_active" label="Активно" color="primary" class="mb-1" />
          <v-switch v-model="fields.is_default" label="Подключение по умолчанию" color="accent" class="mb-2" />
          <v-text-field
            v-model="fields.web_login"
            label="Веб-логин (опционально)"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-text-field
            v-model="fields.web_password"
            label="Веб-пароль (опционально)"
            type="password"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-textarea v-model="fields.notes" label="Заметки" rows="2" density="compact" />
        </v-form>
        <v-alert v-if="formError" type="error" density="compact" class="mt-2">
          {{ formError }}
        </v-alert>
      </v-card-text>
      <v-card-actions class="px-4 pb-4 ga-2">
        <v-spacer />
        <SlmsBtn variant="text" @click="close">
          Отмена
        </SlmsBtn>
        <SlmsBtn color="primary" :loading="saving" @click="save">
          Сохранить
        </SlmsBtn>
      </v-card-actions>
    </SlmsCard>
  </v-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { apiFetch } from "@/api/client";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";

type ConnRead = {
  id: string;
  name: string;
  base_url: string;
  appid: string;
  environment: string;
  api_version: string;
  is_default: boolean;
  is_active: boolean;
  verify_tls: boolean;
  notes: string | null;
  has_web_credentials: boolean;
  reused_existing?: boolean;
};

const props = defineProps<{
  modelValue: boolean;
  connectionId: string | null;
}>();

const emit = defineEmits<{
  "update:modelValue": [boolean];
  saved: [detail?: { reused?: boolean }];
}>();

const isEdit = computed(() => !!props.connectionId);
const formRef = ref<{
  validate: () => Promise<{ valid: boolean }>;
  resetValidation: () => Promise<void> | void;
} | null>(null);
const valid = ref(false);
const saving = ref(false);
const formError = ref("");

const envItems = [
  { title: "production", value: "production" },
  { title: "staging", value: "staging" },
  { title: "test", value: "test" },
];

const fields = ref({
  name: "",
  base_url: "",
  appid: "",
  secretkey: "",
  environment: "production",
  api_version: "v2",
  is_default: false,
  is_active: true,
  verify_tls: true,
  web_login: "",
  web_password: "",
  notes: "",
});

const rules = {
  required: (v: string) => (v != null && String(v).trim().length > 0 ? true : "Обязательное поле"),
};

function close() {
  emit("update:modelValue", false);
}

async function loadOne() {
  if (!props.connectionId) return;
  formError.value = "";
  try {
    const c = await apiFetch<ConnRead>(`/api/sdo-connections/${props.connectionId}`);
    fields.value = {
      name: c.name,
      base_url: c.base_url,
      appid: c.appid,
      secretkey: "",
      environment: c.environment,
      api_version: c.api_version,
      is_default: c.is_default,
      is_active: c.is_active,
      verify_tls: c.verify_tls,
      web_login: "",
      web_password: "",
      notes: c.notes ?? "",
    };
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Ошибка загрузки";
  }
}

watch(
  () => [props.modelValue, props.connectionId] as const,
  async ([open, id]) => {
    if (!open) return;
    formError.value = "";
    if (id) await loadOne();
    else {
      fields.value = {
        name: "",
        base_url: "",
        appid: "",
        secretkey: "",
        environment: "production",
        api_version: "v2",
        is_default: false,
        is_active: true,
        verify_tls: true,
        web_login: "",
        web_password: "",
        notes: "",
      };
    }
    await formRef.value?.resetValidation();
  },
);

async function save() {
  const r = await formRef.value?.validate();
  if (r && !r.valid) return;
  saving.value = true;
  formError.value = "";
  try {
    const f = fields.value;
    if (isEdit.value && props.connectionId) {
      const patch: Record<string, unknown> = {
        name: f.name,
        base_url: f.base_url,
        appid: f.appid,
        environment: f.environment,
        api_version: f.api_version,
        is_default: f.is_default,
        is_active: f.is_active,
        verify_tls: f.verify_tls,
        notes: f.notes || null,
      };
      if (f.secretkey.trim()) patch.secretkey = f.secretkey;
      if (f.web_login.trim()) patch.web_login = f.web_login.trim();
      if (f.web_password.trim()) patch.web_password = f.web_password;
      await apiFetch(`/api/sdo-connections/${props.connectionId}`, { method: "PATCH", json: patch });
      emit("saved");
    } else {
      const created = await apiFetch<ConnRead>("/api/sdo-connections", {
        method: "POST",
        json: {
          name: f.name,
          base_url: f.base_url,
          appid: f.appid,
          secretkey: f.secretkey,
          environment: f.environment,
          api_version: f.api_version,
          is_default: f.is_default,
          is_active: f.is_active,
          verify_tls: f.verify_tls,
          notes: f.notes || null,
          web_login: f.web_login.trim() || null,
          web_password: f.web_password.trim() || null,
        },
      });
      emit("saved", { reused: !!created.reused_existing });
    }
    close();
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Ошибка сохранения";
  } finally {
    saving.value = false;
  }
}
</script>
