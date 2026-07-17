<template>
  <v-dialog :model-value="modelValue" max-width="720" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <SlmsCard>
      <v-card-title class="text-h6" style="font-family: var(--slms-font-display)">
        {{ isEdit ? "Изменить подключение ЕСПП" : "Новое подключение ЕСПП" }}
      </v-card-title>
      <v-card-text>
        <v-form ref="formRef" v-model="valid">
          <v-text-field v-model="fields.name" label="Имя" :rules="[rules.required]" density="compact" class="mb-2" />
          <v-text-field
            v-model="fields.rest_base_url"
            label="REST base URL (OperationExecutor)"
            placeholder="https://espp.example/.../"
            :rules="[rules.required]"
            density="compact"
            class="mb-2"
          />
          <v-text-field
            v-model="fields.web_base_url"
            label="Web base URL (SM9)"
            placeholder="https://espp.example/..."
            :rules="[rules.required]"
            density="compact"
            class="mb-2"
          />
          <v-text-field
            v-model="fields.rest_user"
            :label="isEdit ? 'EsppUser (пусто — не менять)' : 'EsppUser (REST)'"
            :rules="isEdit ? [] : [rules.required]"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-text-field
            v-model="fields.rest_password"
            :label="isEdit ? 'EsppPassword (пусто — не менять)' : 'EsppPassword'"
            type="password"
            :rules="isEdit ? [] : [rules.required]"
            density="compact"
            class="mb-2"
            autocomplete="off"
          />
          <v-textarea
            v-model="fields.default_view_query"
            label="VIEW_QUERY (JSON для GetChangeList)"
            rows="4"
            :rules="[rules.required]"
            density="compact"
            class="mb-2"
          />
          <v-switch v-model="fields.verify_tls" label="Проверять TLS-сертификат" color="primary" class="mb-1" />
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
  rest_base_url: string;
  web_base_url: string;
  default_view_query: string;
  is_active: boolean;
  verify_tls: boolean;
  notes: string | null;
  rest_user_hint?: string | null;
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
  rest_base_url: "",
  web_base_url: "",
  rest_user: "",
  rest_password: "",
  default_view_query: "{}",
  verify_tls: true,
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
    const c = await apiFetch<ConnRead>(`/api/espp-connections/${props.connectionId}`);
    fields.value = {
      name: c.name,
      rest_base_url: c.rest_base_url,
      web_base_url: c.web_base_url,
      rest_user: "",
      rest_password: "",
      default_view_query: c.default_view_query,
      is_active: c.is_active,
      verify_tls: c.verify_tls,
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
        rest_base_url: "",
        web_base_url: "",
        rest_user: "",
        rest_password: "",
        default_view_query: "{}",
        verify_tls: true,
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
        rest_base_url: f.rest_base_url,
        web_base_url: f.web_base_url,
        default_view_query: f.default_view_query,
        is_active: f.is_active,
        verify_tls: f.verify_tls,
        notes: f.notes || null,
      };
      if (f.rest_user.trim()) patch.rest_user = f.rest_user.trim();
      if (f.rest_password.trim()) patch.rest_password = f.rest_password;
      await apiFetch(`/api/espp-connections/${props.connectionId}`, { method: "PATCH", json: patch });
    } else {
      await apiFetch("/api/espp-connections", {
        method: "POST",
        json: {
          name: f.name,
          rest_base_url: f.rest_base_url,
          web_base_url: f.web_base_url,
          rest_user: f.rest_user.trim(),
          rest_password: f.rest_password,
          default_view_query: f.default_view_query,
          verify_tls: f.verify_tls,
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
