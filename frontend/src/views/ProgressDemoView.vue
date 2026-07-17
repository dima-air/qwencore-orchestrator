<template>
  <SlmsAppLayout title="Демо ProgressLoader + SSE" @logout="logout">
    <v-container fluid class="slms-page d-flex flex-column align-center">
      <div class="d-flex flex-wrap align-center justify-center ga-4 mb-6">
        <v-btn-toggle v-model="mode" mandatory divided color="primary" density="compact">
          <v-btn value="local" size="small">
            Локальный SSE
          </v-btn>
          <v-btn value="celery" size="small">
            Celery + Redis
          </v-btn>
        </v-btn-toggle>
        <v-select
          v-model="loaderVariant"
          :items="loaderVariantItems"
          item-title="title"
          item-value="value"
          label="Вариант ProgressLoader"
          density="compact"
          hide-details
          class="slms-progress-variant-select"
          max-width="320"
          @update:model-value="onVariantChange"
        />
      </div>
      <p class="text-body-2 text-medium-emphasis mb-6 text-center" style="max-width: 560px">
        <template v-if="mode === 'local'">
          Поток <code>/api/progress/demo</code> внутри процесса API (без очереди).
        </template>
        <template v-else>
          <code>POST /api/tasks/demo-progress</code> ставит задачу воркеру;
          <code>GET /api/tasks/{task_id}/stream</code> опрашивает meta в Redis. Нужны запущенные
          <strong>redis</strong> и <strong>worker</strong>.
        </template>
      </p>
      <ProgressLoader :model-value="pct" :message="msg" :variant="loaderVariant" />
      <div class="mt-8 d-flex gap-3 flex-wrap justify-center">
        <SlmsBtn color="primary" rounded="lg" :loading="running" :disabled="running" @click="start">
          Запустить
        </SlmsBtn>
        <SlmsBtn variant="text" :disabled="running" @click="reset">
          Сброс
        </SlmsBtn>
      </div>
      <v-alert v-if="err" type="error" class="mt-6" max-width="560">
        {{ err }}
      </v-alert>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { apiFetch, openAuthorizedEventStream } from "@/api/client";
import ProgressLoader from "@/components/ProgressLoader.vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import { useLogout } from "@/composables/useLogout";
import {
  getProgressLoaderVariant,
  setProgressLoaderVariant,
  type ProgressLoaderVariant,
} from "@/composables/useProgressLoaderPreference";

const { logout: authLogout } = useLogout();
const mode = ref<"local" | "celery">("local");

const loaderVariantItems = [
  { value: "grid" as const, title: "Сетка (классика ADT)" },
  { value: "rzd-wheel" as const, title: "РЖД: колесо и круговой прогресс" },
  { value: "rzd-gears" as const, title: "РЖД: шестерни и полоса" },
];
const loaderVariant = ref<ProgressLoaderVariant>(getProgressLoaderVariant());

function onVariantChange(v: ProgressLoaderVariant) {
  setProgressLoaderVariant(v);
}
const pct = ref(0);
const msg = ref("");
const running = ref(false);
const err = ref("");
let abort: AbortController | null = null;

function reset() {
  pct.value = 0;
  msg.value = "";
  err.value = "";
}

function handleSseData(data: string) {
  try {
    const j = JSON.parse(data) as {
      pct?: number;
      message?: string;
      done?: boolean;
      error?: string;
    };
    if (j.error) {
      err.value = j.error;
      abort?.abort();
      return;
    }
    if (typeof j.pct === "number") pct.value = j.pct;
    if (j.message) msg.value = j.message;
    if (j.done) abort?.abort();
  } catch {
    /* ignore */
  }
}

async function start() {
  err.value = "";
  reset();
  running.value = true;
  abort = new AbortController();
  try {
    if (mode.value === "local") {
      await openAuthorizedEventStream("/api/progress/demo", handleSseData, abort.signal);
    } else {
      const { task_id } = await apiFetch<{ task_id: string }>("/api/tasks/demo-progress", {
        method: "POST",
      });
      msg.value = `task_id: ${task_id.slice(0, 8)}…`;
      await openAuthorizedEventStream(
        `/api/tasks/${encodeURIComponent(task_id)}/stream`,
        handleSseData,
        abort.signal,
      );
    }
  } catch (e) {
    if ((e as Error).name !== "AbortError") err.value = e instanceof Error ? e.message : "Ошибка потока";
  } finally {
    running.value = false;
    abort = null;
  }
}

function logout() {
  abort?.abort();
  authLogout();
}

onBeforeUnmount(() => abort?.abort());
</script>
