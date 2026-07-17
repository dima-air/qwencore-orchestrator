<template>
  <SlmsAppLayout title="RAG (ChromaDB)" @logout="logout">
    <v-container fluid class="slms-page slms-page--compact">
      <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-4 rounded" />
      <v-alert v-if="err" type="error" class="mb-4">{{ err }}</v-alert>
      <v-alert v-if="okMsg" type="success" variant="tonal" class="mb-4">{{ okMsg }}</v-alert>

      <template v-if="status && !loading">
        <v-alert v-if="!status.enabled" type="info" variant="tonal" class="mb-4">
          RAG выключен на сервере. Включите <code>RAG_ENABLED=true</code> и при необходимости
          <code>pip install 'smartlms-backend[rag]'</code>.
        </v-alert>
        <v-alert v-else-if="!status.chroma_installed" type="warning" variant="tonal" class="mb-4">
          {{ status.detail || "Пакет chromadb не установлен в образе API." }}
        </v-alert>
        <v-alert v-else-if="status.detail" type="warning" variant="tonal" density="compact" class="mb-6">
          {{ status.detail }}
          <span v-if="status.persist_dir" class="text-caption d-block mt-2">persist: {{ status.persist_dir }}</span>
          <span class="text-caption d-block mt-2 text-medium-emphasis">
            Эмбеддинги:
            {{
              status.chroma_embedding_model
                ? `${status.chroma_embedding_model} (${status.embedding_extra_ready ? "ST готов" : "нужен [rag-embed]"})`
                : "встроенные Chroma (ONNX)"
            }}.
            OCR (pip): {{ status.ocr_extra_installed == null ? "—" : status.ocr_extra_installed ? "да" : "нет" }},
            Tesseract:
            {{ status.tesseract_available == null ? "—" : status.tesseract_available ? "да" : "нет" }}
          </span>
        </v-alert>
        <v-alert v-else type="success" variant="tonal" density="compact" class="mb-6">
          Коллекция <code>{{ status.collection }}</code> — чанков: <strong>{{ status.chunk_count ?? 0 }}</strong>
          <span v-if="status.persist_dir" class="text-caption d-block mt-2">persist: {{ status.persist_dir }}</span>
          <span class="text-caption d-block mt-2 text-medium-emphasis">
            Эмбеддинги:
            {{
              status.chroma_embedding_model
                ? `${status.chroma_embedding_model} (${status.embedding_extra_ready ? "ST готов" : "нужен [rag-embed]"})`
                : "встроенные Chroma (ONNX)"
            }}.
            OCR (pip): {{ status.ocr_extra_installed == null ? "—" : status.ocr_extra_installed ? "да" : "нет" }},
            Tesseract:
            {{ status.tesseract_available == null ? "—" : status.tesseract_available ? "да" : "нет" }}
          </span>
        </v-alert>
      </template>

      <SlmsCard v-if="status?.enabled && status.chroma_installed && status.collection" class="pa-4 mb-6">
        <div class="text-subtitle-1 mb-4">Индексация</div>
        <v-text-field v-model="docId" label="ID документа" density="compact" class="mb-2" />
        <v-textarea v-model="docText" label="Текст" rows="6" density="compact" class="mb-4" />
        <SlmsBtn color="primary" :loading="ingesting" :disabled="!docId.trim() || !docText.trim()" @click="doIngest">
          Добавить в индекс
        </SlmsBtn>
      </SlmsCard>

      <SlmsCard v-if="status?.enabled && status.chroma_installed && status.collection" class="pa-4 mb-6">
        <div class="text-subtitle-1 mb-4">PDF в индекс</div>
        <p class="text-body-2 text-medium-emphasis mb-3">
          Сначала извлекается текстовый слой (<code>pypdf</code>). Для сканов на сервере:
          <code>RAG_PDF_OCR_FALLBACK=true</code>, <code>pip install '.[rag-ocr]'</code>, Tesseract и poppler.
        </p>
        <v-file-input
          v-model="pdfPick"
          label="Файл PDF"
          accept=".pdf,application/pdf"
          density="compact"
          show-size
          prepend-icon="mdi-file-pdf-box"
          class="mb-2"
        />
        <v-text-field
          v-model="pdfDocId"
          label="ID документа (необязательно)"
          density="compact"
          class="mb-4"
        />
        <SlmsBtn
          color="primary"
          :loading="ingestingPdf"
          :disabled="!pdfSingle()"
          @click="doIngestPdf"
        >
          Загрузить PDF
        </SlmsBtn>
      </SlmsCard>

      <SlmsCard v-if="status?.enabled && status.chroma_installed && status.collection" class="pa-4">
        <div class="text-subtitle-1 mb-4">Запрос</div>
        <v-text-field v-model="query" label="Вопрос / фраза" density="compact" class="mb-4" @keyup.enter="doQuery" />
        <SlmsBtn color="primary" class="mb-4" :loading="querying" :disabled="!query.trim()" @click="doQuery">
          Искать
        </SlmsBtn>
        <v-alert
          v-if="queryCompleted && !querying && !hits.length && query.trim()"
          type="info"
          variant="tonal"
          density="compact"
          class="mb-4"
        >
          По запросу ничего не найдено. Попробуйте другую формулировку или добавьте документы в индекс.
        </v-alert>
        <v-list v-if="hits.length" density="compact">
          <v-list-item v-for="(h, i) in hits" :key="i" class="border-b">
            <v-list-item-title class="text-caption text-medium-emphasis">{{ h.id }}</v-list-item-title>
            <v-list-item-subtitle class="text-wrap text-body-2 mt-2" style="white-space: normal">
              {{ h.text }}
            </v-list-item-subtitle>
            <div v-if="h.distance != null" class="text-caption mt-1">distance: {{ h.distance }}</div>
          </v-list-item>
        </v-list>
      </SlmsCard>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { apiFetch, apiUpload } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import { useLogout } from "@/composables/useLogout";

type RagStatus = {
  enabled: boolean;
  chroma_installed: boolean;
  persist_dir?: string | null;
  collection?: string | null;
  chunk_count?: number | null;
  detail?: string | null;
  ocr_extra_installed?: boolean | null;
  tesseract_available?: boolean | null;
  chroma_embedding_model?: string | null;
  embedding_extra_ready?: boolean | null;
};

type RagHit = { id: string; text: string; distance?: number | null };

const { logout } = useLogout();
const loading = ref(true);
const err = ref("");
const status = ref<RagStatus | null>(null);
const docId = ref("doc-local-1");
const docText = ref("");
const query = ref("");
const hits = ref<RagHit[]>([]);
const okMsg = ref("");
const ingesting = ref(false);
const ingestingPdf = ref(false);
const querying = ref(false);
const queryCompleted = ref(false);
const pdfDocId = ref("");
const pdfPick = ref<File | File[] | null>(null);

function pdfSingle(): File | null {
  const v = pdfPick.value;
  if (v == null) return null;
  return Array.isArray(v) ? (v[0] ?? null) : v;
}

async function loadStatus() {
  loading.value = true;
  err.value = "";
  okMsg.value = "";
  try {
    status.value = await apiFetch<RagStatus>("/api/rag/status");
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка";
    status.value = null;
  } finally {
    loading.value = false;
  }
}

async function doIngest() {
  if (!docId.value.trim() || !docText.value.trim()) return;
  ingesting.value = true;
  err.value = "";
  try {
    await apiFetch("/api/rag/ingest", {
      method: "POST",
      json: { documents: [{ id: docId.value.trim(), text: docText.value }] },
    });
    await loadStatus();
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка индексации";
  } finally {
    ingesting.value = false;
  }
}

async function doQuery() {
  if (!query.value.trim()) return;
  querying.value = true;
  err.value = "";
  okMsg.value = "";
  hits.value = [];
  queryCompleted.value = false;
  try {
    const r = await apiFetch<{ hits: RagHit[] }>("/api/rag/query", {
      method: "POST",
      json: { query: query.value.trim(), top_k: 8 },
    });
    hits.value = r.hits;
    queryCompleted.value = true;
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка запроса";
  } finally {
    querying.value = false;
  }
}

async function doIngestPdf() {
  const f = pdfSingle();
  if (!f) return;
  ingestingPdf.value = true;
  err.value = "";
  okMsg.value = "";
  try {
    const fd = new FormData();
    fd.append("file", f);
    if (pdfDocId.value.trim()) fd.append("document_id", pdfDocId.value.trim());
    const j = await apiUpload<{
      chunks_added: number;
      pages_read: number;
      chars_extracted: number;
      document_id: string;
      extraction_method?: string;
    }>("/api/rag/ingest-pdf", fd);
    const how = j.extraction_method ? `, способ: ${j.extraction_method}` : "";
    const msg = `PDF «${j.document_id}»: чанков ${j.chunks_added}, страниц ${j.pages_read}, символов ${j.chars_extracted}${how}.`;
    await loadStatus();
    okMsg.value = msg;
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки PDF";
  } finally {
    ingestingPdf.value = false;
  }
}

onMounted(loadStatus);
</script>
