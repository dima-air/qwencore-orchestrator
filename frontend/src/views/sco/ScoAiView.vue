<template>
  <div>
    <v-textarea
      v-model="message"
      label="Вопрос по данным СЦО"
      rows="4"
      density="compact"
      class="mb-3"
      hide-details
    />
    <div class="slms-toolbar">
      <SlmsBtn color="primary" :loading="loading" :disabled="!message.trim()" @click="send">Отправить</SlmsBtn>
      <SlmsBtn variant="tonal" :loading="sumLoading" @click="loadSummary">Сводка за период</SlmsBtn>
    </div>
    <v-alert v-if="err" type="error" class="mb-3" density="compact" closable @click:close="err = ''">
      {{ err }}
    </v-alert>
    <v-card v-if="replyHtml" variant="outlined" class="pa-4 sco-ai-reply" rounded="lg">
      <div class="text-caption text-medium-emphasis mb-2">Ответ</div>
      <div class="text-body-1 sco-md" v-html="replyHtml" />
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { marked } from "marked";
import { onMounted, ref } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import { scoChat, scoSummary } from "@/api/sco";

const message = ref("");
const loading = ref(false);
const sumLoading = ref(false);
const err = ref("");
const replyHtml = ref("");

onMounted(() => {
  document.title = "СЦО — ИИ — SmartLMS";
});

async function send() {
  err.value = "";
  replyHtml.value = "";
  loading.value = true;
  try {
    const r = await scoChat(message.value.trim());
    replyHtml.value = await marked.parse(r.reply || "", { async: true });
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    loading.value = false;
  }
}

async function loadSummary() {
  err.value = "";
  replyHtml.value = "";
  sumLoading.value = true;
  try {
    const r = await scoSummary(null);
    replyHtml.value = await marked.parse(r.summary || "", { async: true });
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
  } finally {
    sumLoading.value = false;
  }
}
</script>

<style scoped>
.sco-md :deep(h2) {
  font-size: 1.1rem;
  margin: 0.75rem 0 0.35rem;
}
.sco-md :deep(ul) {
  padding-left: 1.25rem;
}
</style>
