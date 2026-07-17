<template>
  <SlmsAppLayout title="Списание трудозатрат" @logout="logout">
    <v-container fluid class="labor-writeoff slms-page slms-page--wide">
      <p class="labor-writeoff__lede text-body-2 text-medium-emphasis mb-2 mb-md-3">
        Выберите сценарий (СДО или модификация ППО), изменение, исполнителя и план нарядов — затем запустите
        создание в фоне.
      </p>

      <v-card class="labor-writeoff__card" flat rounded="lg">
        <div class="labor-writeoff__block labor-writeoff__block--tabs">
          <v-tabs
            v-model="laborTab"
            color="primary"
            density="compact"
            class="labor-writeoff__tabs"
            @update:model-value="onTabChange"
          >
            <v-tab value="sdo" class="text-none">СДО</v-tab>
            <v-tab value="ppo" class="text-none">Модификация ППО</v-tab>
          </v-tabs>
        </div>

        <!-- Подключение и изменение -->
        <section class="labor-writeoff__block" aria-labelledby="lw-h1">
          <h2 id="lw-h1" class="labor-writeoff__h">Подключение и изменение</h2>
          <v-alert
            v-if="esppList.length === 0"
            type="warning"
            variant="tonal"
            density="compact"
            class="mt-2"
          >
            Нет настроенных подключений ЕСПП — добавьте их в разделе администрирования.
          </v-alert>
          <v-row dense class="mt-2">
            <v-col v-if="esppList.length > 1" cols="12" md="4">
              <v-select
                v-model="esppId"
                :items="esppItems"
                item-title="title"
                item-value="value"
                label="Подключение ЕСПП"
                density="compact"
                variant="outlined"
                hide-details="auto"
                @update:model-value="onEsppChange"
              />
            </v-col>
            <v-col cols="12" :md="esppList.length > 1 ? 4 : 6">
              <v-select
                v-model="executorId"
                :items="executorItems"
                item-title="title"
                item-value="value"
                label="Исполнитель (учётка SM9)"
                density="compact"
                variant="outlined"
                hide-details="auto"
              />
            </v-col>
          </v-row>

          <v-window v-model="laborTab" class="labor-writeoff__tab-window mt-3">
            <v-window-item value="sdo">
              <div class="labor-writeoff__change-row d-flex flex-wrap align-end ga-3">
                <v-autocomplete
                  v-model="changeId"
                  class="labor-writeoff__change-autocomplete"
                  :items="changeItems"
                  item-title="title"
                  item-value="value"
                  label="Номер изменения (из кеша ЕСПП)"
                  placeholder="Выберите из списка или начните ввод"
                  density="compact"
                  variant="outlined"
                  :disabled="changeItems.length === 0"
                  clearable
                  hide-details
                />
                <SlmsBtn
                  class="labor-writeoff__change-refresh flex-shrink-0"
                  color="primary"
                  variant="tonal"
                  size="small"
                  :loading="refreshingChanges"
                  :disabled="!esppId"
                  prepend-icon="mdi-cloud-download-outline"
                  @click="refreshChangesFromEspp"
                >
                  Обновить изменения
                </SlmsBtn>
              </div>
              <p class="text-caption text-medium-emphasis mt-2 mb-0">
                Список берётся из кеша в БД; без кнопки «Обновить изменения» данные из ЕСПП не подгружаются.
              </p>
              <p
                v-if="lastFetchedAtFormatted"
                class="text-caption text-medium-emphasis mt-1 mb-0"
              >
                Последнее обновление списка из ЕСПП: {{ lastFetchedAtFormatted }}
              </p>
              <p
                v-else-if="esppId && changeItems.length === 0"
                class="text-caption text-warning mt-1 mb-0"
              >
                Кеш пуст — нажмите «Обновить изменения», чтобы загрузить список из ЕСПП.
              </p>
            </v-window-item>
            <v-window-item value="ppo">
              <v-text-field
                v-model="manualChangeId"
                label="Номер изменения (ИЗМ)"
                placeholder="Введите recordid / номер вручную"
                density="compact"
                variant="outlined"
                hide-details="auto"
                class="max-w-form"
                hint="Для модификации ППО список из ЕСПП не используется — укажите номер вручную."
                persistent-hint
              />
            </v-window-item>
          </v-window>
        </section>

        <v-divider class="labor-writeoff__divider" />

        <!-- План нарядов -->
        <section class="labor-writeoff__block" aria-labelledby="lw-h2">
          <h2 id="lw-h2" class="labor-writeoff__h">План нарядов и количества</h2>

          <v-window v-model="laborTab" class="labor-writeoff__tab-window mt-2">
            <v-window-item value="sdo">
              <p class="text-caption text-medium-emphasis mb-3">
                План нарядов привязан к процессам <strong>«Дистанционное обучение»</strong> в ТНК. Список
                <strong>«Вид работ»</strong> — как в
                <router-link :to="{ name: 'labor-tnk' }">каталоге ТНК</router-link>. Объёмы указываются в блоке
                сразу под полем «Вид работ»; при выбранном фильтре ниже для сверки показываются те же строки
                каталога, что и в разделе «Каталог ТНК» (запрос с work_kind_contains).
              </p>
              <v-alert
                v-if="tnkCatalogEmpty"
                type="warning"
                variant="tonal"
                density="compact"
                class="mt-1"
              >
                Каталог ТНК пуст —
                <router-link :to="{ name: 'labor-tnk' }">каталог ТНК</router-link>.
              </v-alert>
              <template v-else>
                <v-alert
                  v-if="sdoCatalogResolveError"
                  type="warning"
                  variant="tonal"
                  density="compact"
                  class="mt-1 mb-2"
                  border="start"
                >
                  {{ sdoCatalogResolveError }}
                </v-alert>
                <v-progress-linear
                  v-if="loadingSdoBinding"
                  indeterminate
                  color="primary"
                  class="mb-3 rounded"
                  height="4"
                />
                <p
                  v-if="!loadingSdoBinding && !workKinds.length"
                  class="text-caption text-medium-emphasis mt-2 mb-0"
                >
                  В каталоге ТНК нет ни одного вида работ (проверьте импорт).
                </p>
                <template v-else-if="workKinds.length">
                  <v-autocomplete
                    v-model="workKindFilter"
                    class="mt-1 mb-2 max-w-form"
                    :items="workKinds"
                    label="Вид работ"
                    placeholder="Все виды"
                    density="compact"
                    variant="outlined"
                    hide-details
                    clearable
                    :menu-props="{ maxHeight: 320 }"
                  />
                  <p class="text-caption text-medium-emphasis mb-2 mt-1">
                    Объёмы по видам работ (количество операций в плане):
                  </p>
                  <p
                    v-if="filteredWorkKinds.length === 0"
                    class="text-caption text-medium-emphasis mb-0"
                  >
                    Нет совпадений по фильтру.
                  </p>
                  <div v-else class="labor-writeoff__counts-flow mt-1 mb-3">
                    <div v-for="kind in filteredWorkKinds" :key="kind" class="labor-writeoff__count-row">
                      <span class="labor-writeoff__count-name" :title="kind">{{ kind }}</span>
                      <v-text-field
                        :model-value="workKindCounts[kind] ?? 0"
                        type="number"
                        min="0"
                        max="500"
                        step="1"
                        density="compact"
                        hide-details
                        variant="outlined"
                        class="labor-writeoff__count-input"
                        @update:model-value="(v) => setWorkKindCount(kind, v)"
                      />
                    </div>
                  </div>
                  <template v-if="workKindFilter?.trim()">
                    <p class="text-caption text-medium-emphasis mb-2 mt-1">
                      Справочно — строки каталога ТНК (тип sdo, тот же фильтр по виду работ, что в каталоге):
                    </p>
                    <v-progress-linear
                      v-if="loadingSdoMirror"
                      indeterminate
                      color="primary"
                      class="mb-2 rounded"
                      height="4"
                    />
                    <v-alert
                      v-else-if="sdoMirrorLoadErr"
                      type="error"
                      variant="tonal"
                      density="compact"
                      class="mb-2"
                    >
                      {{ sdoMirrorLoadErr }}
                    </v-alert>
                    <p
                      v-else-if="!sdoMirrorRows.length"
                      class="text-caption text-medium-emphasis mb-2"
                    >
                      Нет строк с таким видом работ (проверьте каталог ТНК).
                    </p>
                    <div v-else class="labor-writeoff__tnk-mirror-wrap mb-1">
                      <v-data-table
                        class="slms-data-table labor-writeoff__tnk-mirror-table elevation-0 border rounded"
                        density="compact"
                        :headers="sdoMirrorHeaders"
                        :items="sdoMirrorTableItems"
                        :items-per-page="-1"
                        hide-default-footer
                        fixed-header
                        height="420"
                      />
                    </div>
                  </template>
                </template>
              </template>
            </v-window-item>

            <v-window-item value="ppo">
              <p class="text-caption text-medium-emphasis mb-3">
                Каталог для этой вкладки зафиксирован на процесс <strong>«Модификация ППО»</strong>. Номер ИЗМ вводится
                вручную выше; виды работ — объединение по всем вариантам названия процесса в импорте ТНК.
              </p>
              <v-alert
                v-if="tnkCatalogEmpty"
                type="warning"
                variant="tonal"
                density="compact"
                class="mt-1"
              >
                Каталог ТНК пуст —
                <router-link :to="{ name: 'labor-tnk' }">каталог ТНК</router-link>.
              </v-alert>
              <v-alert
                v-else-if="ppoCatalogResolveError"
                type="warning"
                variant="tonal"
                density="compact"
                class="mt-1"
                border="start"
              >
                {{ ppoCatalogResolveError }}
              </v-alert>
              <template v-else>
                <v-progress-linear
                  v-if="loadingPpoBinding || loadingPpoWorkKinds"
                  indeterminate
                  color="primary"
                  class="mb-3 rounded"
                  height="4"
                />
                <p
                  v-if="
                    ppoCatalogProcessNames.length &&
                    !loadingPpoBinding &&
                    !loadingPpoWorkKinds &&
                    !ppoWorkKinds.length
                  "
                  class="text-caption text-medium-emphasis mt-2 mb-0"
                >
                  Нет строк ТНК для модификации ППО в каталоге.
                </p>
                <template v-else-if="ppoWorkKinds.length">
                  <v-autocomplete
                    v-model="ppoWorkKindFilter"
                    class="mt-1 mb-2 max-w-form"
                    :items="ppoWorkKinds"
                    label="Вид работ"
                    placeholder="Все виды"
                    density="compact"
                    variant="outlined"
                    hide-details
                    clearable
                    :menu-props="{ maxHeight: 320 }"
                  />
                  <p
                    v-if="filteredPpoWorkKinds.length === 0"
                    class="text-caption text-medium-emphasis mb-0"
                  >
                    Нет совпадений по фильтру.
                  </p>
                  <div v-else class="labor-writeoff__counts-flow mt-1">
                    <div v-for="kind in filteredPpoWorkKinds" :key="kind" class="labor-writeoff__count-row">
                      <span class="labor-writeoff__count-name" :title="kind">{{ kind }}</span>
                      <v-text-field
                        :model-value="ppoWorkKindCounts[kind] ?? 0"
                        type="number"
                        min="0"
                        max="500"
                        step="1"
                        density="compact"
                        hide-details
                        variant="outlined"
                        class="labor-writeoff__count-input"
                        @update:model-value="(v) => setPpoKindCount(kind, v)"
                      />
                    </div>
                  </div>
                </template>
              </template>
            </v-window-item>
          </v-window>
        </section>

        <footer class="labor-writeoff__footer">
          <div class="labor-writeoff__footer-summary text-body-2">
            <template v-if="footerKind === 'need_cred'">
              <span class="text-medium-emphasis">Укажите изменение (ИЗМ) и исполнителя.</span>
            </template>
            <template v-else-if="footerKind === 'need_sdo_catalog'">
              <span class="text-medium-emphasis">
                Не удалось привязать каталог к процессу «Дистанционное обучение» — проверьте ТНК или каталог.
              </span>
            </template>
            <template v-else-if="footerKind === 'need_ppo_catalog'">
              <span class="text-medium-emphasis">
                Не удалось привязать каталог к процессу «Модификация ППО» — проверьте ТНК.
              </span>
            </template>
            <template v-else-if="footerKind === 'need_counts'">
              <span class="text-medium-emphasis">Задайте количества по видам работ.</span>
            </template>
            <template v-else-if="footerKind === 'preview_pending'">
              <span class="text-medium-emphasis">Считаем план…</span>
            </template>
            <template v-else-if="footerKind === 'preview_empty'">
              <span class="text-warning">План пуст — нет подходящих ТНК для выбранных количеств.</span>
            </template>
            <template v-else>
              Готово к запуску:
              <strong class="text-high-emphasis">{{ previewTotal }}</strong>
              нарядов по
              <strong class="text-high-emphasis">{{ effectiveChangeId }}</strong>
            </template>
          </div>
          <div class="labor-writeoff__footer-actions d-flex flex-wrap align-center ga-2">
            <SlmsBtn
              color="primary"
              :loading="loading"
              :disabled="!canRun"
              prepend-icon="mdi-play"
              @click="runExecute"
            >
              Запустить в фоне
            </SlmsBtn>
            <SlmsBtn variant="text" :to="{ name: 'labor-orders' }">Журнал нарядов</SlmsBtn>
          </div>
          <div v-if="lastTaskId" class="labor-writeoff__footer-progress mt-3 w-100">
            <p class="text-caption text-medium-emphasis mb-1">Задача: {{ lastTaskId }}</p>
            <v-progress-linear
              :model-value="progressPct"
              color="primary"
              class="rounded"
              height="6"
            />
            <p class="text-caption mt-1">{{ progressMsg }}</p>
          </div>
        </footer>
      </v-card>

      <v-alert v-if="err" type="error" class="mt-4" density="compact">{{ err }}</v-alert>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { apiFetch } from "@/api/client";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import { useLaborRunner } from "@/composables/useLaborRunner";
import { useLogout } from "@/composables/useLogout";

type LaborTab = "sdo" | "ppo";

/** Строка ответа GET /api/tnk-catalog (для зеркала таблицы на вкладке СДО). */
type TnkCatalogMirrorRow = {
  id: string;
  catalog_type: string;
  system_name: string | null;
  system_type: string | null;
  process_name: string;
  subprocess_name: string;
  work_kind: string;
  tnk_name: string;
  assignment: string;
  pack_quantity: number;
};

const { logout } = useLogout();
const {
  loading,
  err,
  progressPct,
  progressMsg,
  fetchChanges,
  refreshChanges,
  preview,
  execute,
  streamTask,
} = useLaborRunner();

const laborTab = ref<LaborTab>("sdo");
const esppId = ref<string | null>(null);
const executorId = ref<string | null>(null);
const changeId = ref<string | null>(null);
const manualChangeId = ref("");
const changes = ref<{ recordid: string; title: string }[]>([]);
const lastFetchedAt = ref<string | null>(null);
const refreshingChanges = ref(false);

const processNames = ref<string[]>([]);
/** Как в каталоге ТНК: distinct work_kinds по catalog_type=sdo (GET /tnk-catalog/distinct-fields). */
const catalogDistinctWorkKinds = ref<string[]>([]);
const loadingDistinct = ref(false);

/** Все варианты колонки «Процесс» в ТНК для СДО (подстрока «Дистанционное обучение»). */
const sdoCatalogProcessNames = ref<string[]>([]);
const sdoCatalogResolveError = ref("");
const loadingSdoBinding = ref(false);
const workKinds = ref<string[]>([]);
const workKindCounts = ref<Record<string, number>>({});
const workKindFilter = ref<string | null>(null);

const sdoMirrorRows = ref<TnkCatalogMirrorRow[]>([]);
const loadingSdoMirror = ref(false);
const sdoMirrorLoadErr = ref("");

const sdoMirrorHeaders = [
  { title: "Тип", key: "catalog_type", width: 52, minWidth: "52px", maxWidth: "64px" },
  {
    title: "Процесс / подпроцесс",
    key: "process_scope",
    sortable: false,
    minWidth: "200px",
    maxWidth: "280px",
  },
  { title: "Система", key: "system", sortable: false, minWidth: "120px", maxWidth: "200px" },
  { title: "Вид работ", key: "work_kind", sortable: false, minWidth: "140px", maxWidth: "220px" },
  { title: "ТНК", key: "tnk_name", sortable: false, minWidth: "180px" },
  { title: "Группа", key: "assignment", minWidth: "100px", maxWidth: "140px" },
  { title: "Упак.", key: "pack_quantity", width: 56, minWidth: "56px", align: "end" as const },
];

function formatMirrorSystem(item: TnkCatalogMirrorRow): string {
  const a = (item.system_name || "").trim();
  const b = (item.system_type || "").trim();
  if (!a && !b) return "—";
  if (a && b) return `${a} (${b})`;
  return a || b;
}

function formatMirrorProcessScope(item: TnkCatalogMirrorRow): string {
  const p = (item.process_name || "").trim();
  const s = (item.subprocess_name || "").trim();
  if (!p && !s) return "—";
  if (p === s) return s || p;
  if (!p) return s;
  if (!s) return p;
  return `${p} → ${s}`;
}

const sdoMirrorTableItems = computed(() =>
  sdoMirrorRows.value.map((row) => ({
    id: row.id,
    catalog_type: row.catalog_type,
    process_scope: formatMirrorProcessScope(row),
    system: formatMirrorSystem(row),
    work_kind: row.work_kind,
    tnk_name: row.tnk_name,
    assignment: row.assignment,
    pack_quantity: row.pack_quantity,
  })),
);

/** Все варианты «Процесс» для ППО (подстрока «Модификация ППО») — объединяются для списка видов работ. */
const ppoCatalogProcessNames = ref<string[]>([]);
const ppoCatalogResolveError = ref("");
const loadingPpoBinding = ref(false);
const ppoWorkKinds = ref<string[]>([]);
const loadingPpoWorkKinds = ref(false);
const ppoWorkKindCounts = ref<Record<string, number>>({});
const ppoWorkKindFilter = ref<string | null>(null);

const previewTotal = ref(-1);
const lastTaskId = ref("");
const esppList = ref<{ id: string; name: string }[]>([]);
const executorList = ref<{ id: string; display_name: string }[]>([]);

const tnkCatalogEmpty = computed(() => !loadingDistinct.value && processNames.value.length === 0);

/** Как в каталоге ТНК: без выбора — все строки; выбран вид — только он. */
function filterWorkKindsByPick(all: string[], pick: string | null | undefined): string[] {
  const q = (pick ?? "").trim();
  if (!q) return all;
  return all.filter((k) => k === q);
}

const filteredWorkKinds = computed(() =>
  filterWorkKindsByPick(workKinds.value, workKindFilter.value),
);

const filteredPpoWorkKinds = computed(() =>
  filterWorkKindsByPick(ppoWorkKinds.value, ppoWorkKindFilter.value),
);

const esppItems = computed(() => esppList.value.map((x) => ({ title: x.name, value: x.id })));
const executorItems = computed(() =>
  executorList.value.map((x) => ({ title: x.display_name, value: x.id })),
);
const changeItems = computed(() =>
  changes.value.map((c) => ({
    title: `${c.recordid} — ${c.title || "без названия"}`,
    value: c.recordid,
  })),
);

const lastFetchedAtFormatted = computed(() => formatFetchedAt(lastFetchedAt.value));

const effectiveChangeId = computed(() => {
  if (laborTab.value === "sdo") return changeId.value?.trim() || "";
  return manualChangeId.value.trim();
});

function sumCounts(kinds: string[], counts: Record<string, number>): number {
  let t = 0;
  for (const k of kinds) {
    const n = Math.floor(Number(counts[k] ?? 0));
    if (n > 0) t += n;
  }
  return t;
}

const totalOperationsSumSdo = computed(() => sumCounts(workKinds.value, workKindCounts.value));
const totalOperationsSumPpo = computed(() => sumCounts(ppoWorkKinds.value, ppoWorkKindCounts.value));

const activeOperationsSum = computed(() =>
  laborTab.value === "sdo" ? totalOperationsSumSdo.value : totalOperationsSumPpo.value,
);

type FooterKind =
  | "need_cred"
  | "need_sdo_catalog"
  | "need_ppo_catalog"
  | "need_counts"
  | "preview_pending"
  | "preview_empty"
  | "ready";

const footerKind = computed((): FooterKind => {
  if (!effectiveChangeId.value || !executorId.value) return "need_cred";
  if (laborTab.value === "sdo") {
    if (sdoCatalogProcessNames.value.length === 0) return "need_sdo_catalog";
    if (totalOperationsSumSdo.value <= 0) return "need_counts";
  } else {
    if (ppoCatalogProcessNames.value.length === 0) return "need_ppo_catalog";
    if (totalOperationsSumPpo.value <= 0) return "need_counts";
  }
  if (previewTotal.value < 0) return "preview_pending";
  if (previewTotal.value === 0) return "preview_empty";
  return "ready";
});

const canRun = computed(() => footerKind.value === "ready");

function formatFetchedAt(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

function setWorkKindCount(kind: string, v: string | number | null | undefined) {
  const n = parseInt(String(v ?? "0"), 10);
  const safe = Number.isFinite(n) ? Math.min(500, Math.max(0, n)) : 0;
  workKindCounts.value = { ...workKindCounts.value, [kind]: safe };
}

function setPpoKindCount(kind: string, v: string | number | null | undefined) {
  const n = parseInt(String(v ?? "0"), 10);
  const safe = Number.isFinite(n) ? Math.min(500, Math.max(0, n)) : 0;
  ppoWorkKindCounts.value = { ...ppoWorkKindCounts.value, [kind]: safe };
}

function buildWorkCounts(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const k of workKinds.value) {
    const n = Math.floor(Number(workKindCounts.value[k] ?? 0));
    if (n > 0) out[k] = n;
  }
  return out;
}

function buildPpoWorkCounts(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const k of ppoWorkKinds.value) {
    const n = Math.floor(Number(ppoWorkKindCounts.value[k] ?? 0));
    if (n > 0) out[k] = n;
  }
  return out;
}

async function loadSdoTnkMirrorRows() {
  const fk = (workKindFilter.value ?? "").trim();
  sdoMirrorLoadErr.value = "";
  if (!fk || laborTab.value !== "sdo") {
    sdoMirrorRows.value = [];
    return;
  }
  loadingSdoMirror.value = true;
  try {
    const q = new URLSearchParams();
    q.set("catalog_type", "sdo");
    q.set("work_kind_contains", fk);
    const rows = await apiFetch<TnkCatalogMirrorRow[]>(`/api/tnk-catalog?${q.toString()}`);
    sdoMirrorRows.value = rows ?? [];
  } catch {
    sdoMirrorLoadErr.value = "Не удалось загрузить строки каталога ТНК.";
    sdoMirrorRows.value = [];
  } finally {
    loadingSdoMirror.value = false;
  }
}

async function loadDistinctFields() {
  loadingDistinct.value = true;
  try {
    const d = await apiFetch<{ process_names: string[]; work_kinds: string[] }>(
      "/api/tnk-catalog/distinct-fields?catalog_type=sdo",
    );
    processNames.value = d.process_names ?? [];
    catalogDistinctWorkKinds.value = d.work_kinds ?? [];
  } catch {
    processNames.value = [];
    catalogDistinctWorkKinds.value = [];
  } finally {
    loadingDistinct.value = false;
  }
  await applySdoDistanceLearningBinding();
  await applyPpoModificationBinding();
}

/** Все точные имена процессов каталога, относящиеся к «Дистанционное обучение». */
function pickAllSdoDistanceLearningProcessNames(): string[] {
  const re = /дистанционное\s+обучение/i;
  return processNames.value.filter((p) => re.test(p));
}

async function applySdoDistanceLearningBinding() {
  sdoCatalogProcessNames.value = [];
  sdoCatalogResolveError.value = "";
  workKindFilter.value = null;
  previewTotal.value = -1;
  /** Список видов работ — всегда как в каталоге ТНК (distinct-fields), независимо от привязки к процессу СДО. */
  const kinds = [...catalogDistinctWorkKinds.value];
  workKinds.value = kinds;
  workKindCounts.value = Object.fromEntries(kinds.map((k) => [k, 0]));

  if (processNames.value.length === 0) return;

  const group = pickAllSdoDistanceLearningProcessNames();
  if (group.length === 0) {
    sdoCatalogResolveError.value =
      "В колонке «Процесс» нет названия с «Дистанционное обучение» — превью и запуск нарядов для этой вкладки недоступны. Список «Вид работ» совпадает с каталогом ТНК; при необходимости используйте вкладку «Модификация ППО» или поправьте справочник.";
    return;
  }

  loadingSdoBinding.value = true;
  try {
    sdoCatalogProcessNames.value = group;
  } finally {
    loadingSdoBinding.value = false;
  }
}

/** Все точные имена процессов каталога для «Модификация ППО» (в справочнике часто несколько строк). */
function pickAllPpoModificationProcessNames(): string[] {
  const re = /модификация\s+ппо/i;
  return processNames.value.filter((p) => re.test(p));
}

async function applyPpoModificationBinding() {
  ppoCatalogProcessNames.value = [];
  ppoCatalogResolveError.value = "";
  ppoWorkKinds.value = [];
  ppoWorkKindCounts.value = {};
  ppoWorkKindFilter.value = null;
  if (processNames.value.length === 0) return;
  const group = pickAllPpoModificationProcessNames();
  if (group.length === 0) {
    ppoCatalogResolveError.value =
      "В каталоге ТНК нет процесса «Модификация ППО». Добавьте или импортируйте справочник.";
    return;
  }
  loadingPpoBinding.value = true;
  try {
    ppoCatalogProcessNames.value = group;
    await loadWorkKindsForCatalogProcesses(group);
    if (ppoWorkKinds.value.length === 0) {
      ppoCatalogProcessNames.value = [];
      ppoCatalogResolveError.value =
        "Для процесса «Модификация ППО» в каталоге нет строк ТНК (проверьте импорт).";
    }
  } catch {
    ppoCatalogProcessNames.value = [];
    ppoCatalogResolveError.value = "Ошибка загрузки видов работ из каталога ТНК для ППО.";
  } finally {
    loadingPpoBinding.value = false;
  }
}

/** Вкладка ППО: виды работ по объединению процессов (GET /work-kinds). СДО — см. catalogDistinctWorkKinds. */
async function loadWorkKindsForCatalogProcesses(names: string[]) {
  loadingPpoWorkKinds.value = true;
  try {
    const uniq = [...new Set(names.map((n) => n.trim()).filter(Boolean))];
    const q = new URLSearchParams({ catalog_type: "sdo" });
    for (const n of uniq) q.append("process_name", n);
    const kinds = await apiFetch<string[]>(`/api/tnk-catalog/work-kinds?${q.toString()}`);
    ppoWorkKinds.value = kinds;
    ppoWorkKindCounts.value = Object.fromEntries(kinds.map((k) => [k, 0]));
  } catch {
    ppoWorkKinds.value = [];
    ppoWorkKindCounts.value = {};
  } finally {
    loadingPpoWorkKinds.value = false;
  }
}

function onEsppChange() {
  changeId.value = null;
  void loadChangesFromDb();
}

function onTabChange() {
  previewTotal.value = -1;
  err.value = "";
  workKindFilter.value = null;
  ppoWorkKindFilter.value = null;
}

async function loadChangesFromDb() {
  if (!esppId.value) return;
  const pay = await fetchChanges(esppId.value, { silent: true });
  changes.value = pay.items;
  lastFetchedAt.value = pay.last_fetched_at;
  const ids = new Set(pay.items.map((c) => c.recordid));
  if (changeId.value && !ids.has(changeId.value)) changeId.value = null;
}

async function refreshChangesFromEspp() {
  if (!esppId.value) return;
  refreshingChanges.value = true;
  err.value = "";
  try {
    const pay = await refreshChanges(esppId.value);
    changes.value = pay.items;
    lastFetchedAt.value = pay.last_fetched_at;
    const ids = new Set(pay.items.map((c) => c.recordid));
    if (changeId.value && !ids.has(changeId.value)) changeId.value = null;
  } finally {
    refreshingChanges.value = false;
  }
}

let previewDebounce: ReturnType<typeof setTimeout> | null = null;
let sdoMirrorDebounce: ReturnType<typeof setTimeout> | null = null;

watch(workKindFilter, () => {
  if (laborTab.value !== "sdo") return;
  if (sdoMirrorDebounce) clearTimeout(sdoMirrorDebounce);
  sdoMirrorDebounce = setTimeout(() => void loadSdoTnkMirrorRows(), 350);
});

watch(laborTab, (t) => {
  if (t !== "sdo") {
    sdoMirrorRows.value = [];
    sdoMirrorLoadErr.value = "";
    loadingSdoMirror.value = false;
  }
});

watch(
  [activeOperationsSum, sdoCatalogProcessNames, ppoCatalogProcessNames, laborTab],
  () => {
    previewTotal.value = -1;
    if (previewDebounce) clearTimeout(previewDebounce);
    if (activeOperationsSum.value <= 0) return;
    previewDebounce = setTimeout(() => void runAutoPreview(), 400);
  },
);

async function runAutoPreview() {
  if (laborTab.value === "sdo") {
    const grp = sdoCatalogProcessNames.value.filter((x) => x.trim());
    if (grp.length === 0) return;
    const wc = buildWorkCounts();
    if (Object.keys(wc).length === 0) return;
    const res = await preview({
      catalog_type: "sdo",
      process_names: grp,
      work_counts: wc,
    });
    previewTotal.value = res?.total_orders ?? 0;
    return;
  }
  const grp = ppoCatalogProcessNames.value.filter((x) => x.trim());
  if (grp.length === 0) return;
  const wc = buildPpoWorkCounts();
  if (Object.keys(wc).length === 0) return;
  const res = await preview({
    catalog_type: "sdo",
    process_names: grp,
    work_counts: wc,
  });
  previewTotal.value = res?.total_orders ?? 0;
}

async function loadMeta() {
  const [e, x] = await Promise.all([
    apiFetch<{ id: string; name: string }[]>("/api/espp-connections"),
    apiFetch<{ id: string; display_name: string }[]>("/api/executors"),
  ]);
  esppList.value = e;
  executorList.value = x;
  if (e.length && !esppId.value) esppId.value = e[0]!.id;
  if (x.length && !executorId.value) executorId.value = x[0]!.id;
}

async function runExecute() {
  if (!esppId.value || !executorId.value || !effectiveChangeId.value) return;
  if (laborTab.value === "sdo") {
    const grp = sdoCatalogProcessNames.value.filter((x) => x.trim());
    if (grp.length === 0) return;
    const wc = buildWorkCounts();
    if (Object.keys(wc).length === 0) return;
    const res = await execute({
      espp_connection_id: esppId.value,
      executor_id: executorId.value,
      change_recordid: effectiveChangeId.value,
      catalog_type: "sdo",
      process_names: grp,
      work_counts: wc,
    });
    if (!res) return;
    lastTaskId.value = res.task_id;
    const ac = new AbortController();
    void streamTask(res.task_id, () => ac.abort(), ac.signal);
    return;
  }
  const grp = ppoCatalogProcessNames.value.filter((x) => x.trim());
  if (grp.length === 0) return;
  const wc = buildPpoWorkCounts();
  if (Object.keys(wc).length === 0) return;
  const res = await execute({
    espp_connection_id: esppId.value,
    executor_id: executorId.value,
    change_recordid: effectiveChangeId.value,
    catalog_type: "sdo",
    process_names: grp,
    work_counts: wc,
  });
  if (!res) return;
  lastTaskId.value = res.task_id;
  const ac = new AbortController();
  void streamTask(res.task_id, () => ac.abort(), ac.signal);
}

onMounted(async () => {
  await loadMeta();
  void loadDistinctFields();
  if (esppId.value) void loadChangesFromDb();
});
</script>

<style scoped>
.labor-writeoff__lede {
  max-width: 52rem;
}

.labor-writeoff__card {
  border: 1px solid var(--sdo-border);
  background: var(--sdo-surface);
  box-shadow: none;
}

.labor-writeoff__block {
  padding: 12px 16px;
}

.labor-writeoff__block--tabs {
  padding-bottom: 0;
}

.labor-writeoff__tabs {
  border-bottom: 1px solid var(--sdo-border);
}

.labor-writeoff__tab-window {
  overflow: visible;
}

.labor-writeoff__divider {
  border-color: var(--sdo-border);
  opacity: 1;
}

.labor-writeoff__h {
  margin: 0;
  font-size: 0.8125rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--sdo-text-secondary);
  font-family: var(--slms-font-body);
}

.max-w-form {
  max-width: min(100%, 36rem);
}

.labor-writeoff__change-row {
  align-items: flex-end;
}

.labor-writeoff__change-autocomplete {
  flex: 1 1 280px;
  min-width: min(100%, 260px);
}

.labor-writeoff__change-refresh {
  margin-bottom: 2px;
}

.labor-writeoff__counts-flow {
  display: grid;
  grid-template-columns: 1fr;
  gap: 8px 16px;
  max-height: min(50vh, 420px);
  overflow-y: auto;
  padding-right: 4px;
}

@media (min-width: 600px) {
  .labor-writeoff__counts-flow {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 1280px) {
  .labor-writeoff__counts-flow {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

.labor-writeoff__count-row {
  display: grid;
  grid-template-columns: 1fr 88px;
  gap: 8px;
  align-items: center;
  min-height: 40px;
}

.labor-writeoff__count-name {
  font-size: 0.8125rem;
  line-height: 1.25;
  color: var(--sdo-text);
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
}

.labor-writeoff__count-input {
  max-width: 88px;
}

.labor-writeoff__tnk-mirror-wrap {
  overflow-x: auto;
  border-radius: 8px;
  border: 1px solid var(--sdo-border);
  background: var(--sdo-surface-alt);
}

.labor-writeoff__tnk-mirror-table {
  min-width: 720px;
  background: var(--sdo-surface);
}

.labor-writeoff__footer {
  position: sticky;
  bottom: 0;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  margin-top: 0;
  border-top: 1px solid var(--sdo-border);
  background: linear-gradient(
    to bottom,
    color-mix(in srgb, var(--sdo-surface-alt) 88%, transparent),
    var(--sdo-surface) 40%
  );
  backdrop-filter: blur(6px);
}

.labor-writeoff__footer-summary {
  flex: 1 1 200px;
  min-width: min(100%, 200px);
}

.labor-writeoff__footer-actions {
  flex-shrink: 0;
}

.labor-writeoff__footer-progress {
  flex-basis: 100%;
}
</style>
