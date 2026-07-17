<template>
  <v-dialog :model-value="modelValue" max-width="640" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <SlmsCard>
      <v-card-title class="text-h6" style="font-family: var(--slms-font-display)">
        {{ isEdit ? "Изменить АИХ ИТ (отчёты СЦО)" : "Новое подключение АИХ ИТ" }}
      </v-card-title>
      <v-card-text>
        <p class="text-body-2 text-medium-emphasis mb-3">
          Сервер SSRS (NTLM), например <code class="text-body-2">http://awhit.gvc.oao.rzd</code> — путь к отчётам задаётся в
          настройках модуля СЦО.
        </p>
        <v-form ref="formRef" v-model="valid">
          <v-text-field v-model="fields.name" label="Имя" :rules="[rules.required]" density="compact" class="mb-2" />
          <v-text-field
            v-model="fields.base_url"
            label="Base URL"
            placeholder="http://awhit.gvc.oao.rzd"
            :rules="[rules.required]"
            density="compact"
            class="mb-2"
          />
          <v-text-field
            v-model="fields.username"
            label="Имя пользователя (домен\\user)"
            :rules="[rules.required]"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-text-field
            v-model="fields.password"
            :label="isEdit ? 'Пароль (пусто — не менять)' : 'Пароль'"
            type="password"
            :rules="isEdit ? [] : [rules.required]"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-switch v-model="fields.verify_tls" label="Проверять TLS-сертификат" color="primary" class="mb-1" />
          <v-switch v-model="fields.is_default" label="По умолчанию для выгрузки отчётов СЦО" color="primary" class="mb-1" />
          <v-switch v-model="fields.is_active" label="Активно" color="primary" class="mb-2" />
          <v-textarea v-model="fields.notes" label="Заметки" rows="2" density="compact" />
        </v-form>
        <v-alert v-if="formError" type="error" density="compact" class="mt-2">
          {{ formError }}
        </v-alert>
      </v-card-text>
      <v-card-actions class="px-4 pb-4 ga-2">
        <v-spacer />
        <SlmsBtn variant="text" @click="close">Отмена</SlmsBtn>
        <SlmsBtn color="primary" :loading="saving" @click="save">Сохранить</SlmsBtn>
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
  username: string;
  password_set: boolean;
  is_default: boolean;
  is_active: boolean;
  verify_tls: boolean;
  notes: string | null;
};

const props = defineProps<{
  modelValue: boolean;
  connectionId: string | null;
}>();

const emit = defineEmits<{
  "update:modelValue": [boolean];
  saved: [];
}>();

const isEdit = computed(() => !!props.connectionId);
const formRef = ref<{
  validate: () => Promise<{ valid: boolean }>;
  resetValidation: () => Promise<void> | void;
} | null>(null);
const valid = ref(false);
const saving = ref(false);
const formError = ref("");

const fields = ref({
  name: "",
  base_url: "",
  username: "",
  password: "",
  verify_tls: true,
  is_default: false,
  is_active: true,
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
    const c = await apiFetch<ConnRead>(`/api/sco-aihit-connections/${props.connectionId}`);
    fields.value = {
      name: c.name,
      base_url: c.base_url,
      username: c.username,
      password: "",
      verify_tls: c.verify_tls,
      is_default: c.is_default,
      is_active: c.is_active,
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
        username: "",
        password: "",
        verify_tls: true,
        is_default: false,
        is_active: true,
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
        username: f.username,
        verify_tls: f.verify_tls,
        is_default: f.is_default,
        is_active: f.is_active,
        notes: f.notes || null,
      };
      if (f.password.trim()) patch.password = f.password;
      await apiFetch(`/api/sco-aihit-connections/${props.connectionId}`, { method: "PATCH", json: patch });
    } else {
      await apiFetch("/api/sco-aihit-connections", {
        method: "POST",
        json: {
          name: f.name,
          base_url: f.base_url,
          username: f.username,
          password: f.password,
          verify_tls: f.verify_tls,
          is_default: f.is_default,
          is_active: f.is_active,
          notes: f.notes || null,
        },
      });
    }
    emit("saved");
    close();
  } catch (e) {
    formError.value = e instanceof Error ? e.message : "Ошибка сохранения";
  } finally {
    saving.value = false;
  }
}
</script>
