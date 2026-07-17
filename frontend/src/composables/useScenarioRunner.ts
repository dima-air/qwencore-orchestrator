/**
 * Состояние и действия запуска сценариев (один slug с маршрута).
 */
import {
  computed,
  onBeforeUnmount,
  reactive,
  ref,
  watch,
  type ComputedRef,
  type Ref,
} from "vue";

import { apiFetch, apiUpload, apiUploadWithProgress, openAuthorizedEventStream } from "@/api/client";
import { useLogout } from "@/composables/useLogout";
import { useNotifications } from "@/composables/useNotifications";
import type { Scenario } from "@/types/scenario";
import {
  defaultsFromSchema,
  getIntArray,
  getProdlenieRows,
  type ParametersSchema,
} from "@/utils/scenarioSchema";

type Conn = { id: string; name: string; is_default?: boolean };

export function useScenarioRunner(slugRef: Ref<string> | ComputedRef<string>) {

const { logout: authLogout } = useLogout();
const { addNotification } = useNotifications();
const loading = ref(true);
const err = ref("");
const scenario = ref<Scenario | null>(null);
const connections = ref<Conn[]>([]);
const connId = ref<string | null>(null);
const formState = reactive<Record<string, Record<string, unknown>>>({});


const runningSlug = ref<string | null>(null);
const lastUploadedDeleteFileId = ref<string | null>(null);
const lastUploadedContentFileId = ref<string | null>(null);
const lastUploadedPersonsImportFileId = ref<string | null>(null);
const lastUploadedRolesImportFileId = ref<string | null>(null);
const lastUploadedInstallSimpleExcelId = ref<string | null>(null);
const lastUploadedInstallSimpleZipId = ref<string | null>(null);
const lastUploadedInstallFullExcelId = ref<string | null>(null);
const lastUploadedInstallFullZipId = ref<string | null>(null);
const lastUploadedUploadBrowserExcelId = ref<string | null>(null);
/** Файлы пакетов с локального ПК (выбор папки); загрузка на API — при запуске сценария. */
const uploadBrowserPackageFiles = ref<File[]>([]);
const uploadBrowserFolderSummary = ref("");
/** Robin INSTALL: загруженная папка (UUID набора) и список Excel для выбора. */
const installFolderBundleSummary = ref("");
const installFolderExcelPaths = ref<string[]>([]);
/** Последний результат Celery по текущему slug (журнал на странице сценария). */
const scenarioLastRunResult = ref<Record<string, unknown> | null>(null);
/** Унифицированный UI для динамических/Robin-сценариев (когда нет отдельного шаблона формы). */
const dynamicBundleSummary = ref("");
const dynamicExcelPaths = ref<string[]>([]);
const progressPct = ref(0);
const progressMsg = ref("");
const snack = ref({ open: false, text: "", color: "primary" as string });

let uploadBrowserAbort: AbortController | null = null;
let activeAbort: AbortController | null = null;
let activeTaskId: string | null = null;

type ResultFormatter = (result: Record<string, unknown>) => { text: string; color: string };

function severityFromColor(color: string): "info" | "success" | "warning" | "error" {
  if (color === "error") return "error";
  if (color === "warning") return "warning";
  if (color === "success") return "success";
  return "info";
}

async function startAndStreamScenario(
  slug: string,
  body: Record<string, unknown>,
  formatResult: ResultFormatter,
): Promise<void> {
  scenarioLastRunResult.value = null;
  activeAbort?.abort();
  activeAbort = new AbortController();
  activeTaskId = null;
  progressPct.value = 0;
  progressMsg.value = "Постановка в очередь…";
  const { task_id } = await apiFetch<{ task_id: string }>(
    `/api/scenarios/${encodeURIComponent(slug)}/start`,
    { method: "POST", json: body },
  );
  activeTaskId = task_id;
  snack.value = { open: true, text: `Сценарий поставлен в выполнение (task_id: ${task_id})`, color: "info" };
  addNotification({
    kind: "scenario",
    severity: "info",
    title: `Сценарий поставлен в очередь: ${slug}`,
    message: `task_id: ${task_id}`,
    to: "/scenario-runs",
  });
  progressMsg.value = "Выполнение…";
  await openAuthorizedEventStream(
    `/api/tasks/${encodeURIComponent(task_id)}/stream`,
    (data) => {
      try {
        const j = JSON.parse(data) as {
          pct?: number;
          message?: string;
          done?: boolean;
          error?: string;
          result?: Record<string, unknown>;
        };
        if (j.error) {
          scenarioLastRunResult.value = { ok: false, message: j.error };
          snack.value = { open: true, text: j.error, color: "error" };
          addNotification({
            kind: "scenario",
            severity: "error",
            title: `Ошибка сценария: ${slug}`,
            message: j.error,
            to: "/scenario-runs",
          });
          activeAbort?.abort();
          return;
        }
        if (typeof j.pct === "number") progressPct.value = j.pct;
        if (j.message) progressMsg.value = j.message;
        if (j.done && j.result) {
          scenarioLastRunResult.value = j.result;
          const fmt = formatResult(j.result);
          snack.value = { open: true, text: fmt.text, color: fmt.color };
          addNotification({
            kind: "scenario",
            severity: severityFromColor(fmt.color),
            title: `Сценарий завершён: ${slug}`,
            message: fmt.text,
            to: "/scenario-runs",
          });
        }
      } catch {
        /* ignore */
      }
    },
    activeAbort.signal,
  );
}

async function runStreaming(
  slug: string,
  body: Record<string, unknown>,
  formatResult: ResultFormatter,
): Promise<void> {
  runningSlug.value = slug;
  try {
    await startAndStreamScenario(slug, body, formatResult);
  } catch (e) {
    if ((e as Error).name !== "AbortError") {
      const msg = e instanceof Error ? e.message : "Ошибка";
      scenarioLastRunResult.value = { ok: false, message: msg };
      snack.value = { open: true, text: msg, color: "error" };
      addNotification({
        kind: "scenario",
        severity: "error",
        title: `Ошибка запуска: ${slug}`,
        message: msg,
        to: "/scenario-runs",
      });
    }
  } finally {
    runningSlug.value = null;
    activeAbort = null; activeTaskId = null; progressPct.value = 0; progressMsg.value = "";
  }
}

async function revokeAndAbort() {
  activeAbort?.abort();
  uploadBrowserAbort?.abort();
  const tid = activeTaskId;
  if (tid) {
    try {
      await apiFetch<{ ok: boolean }>(`/api/tasks/${encodeURIComponent(tid)}/revoke`, { method: "POST" });
    } catch {
      /* ignore */
    }
  }
}

async function cancelRunningScenario() {
  await revokeAndAbort();
  snack.value = { open: true, text: "Остановка сценария запрошена.", color: "info" };
}

function formFor(slug: string): Record<string, unknown> {
  return formState[slug] ?? {};
}

function setForm(slug: string, v: Record<string, unknown>) {
  formState[slug] = v;
}

function ensureForms(sc: Scenario[]) {
  for (const s of sc) {
    const d = defaultsFromSchema(s.parameters_schema as ParametersSchema);
    if (!formState[s.slug]) {
      formState[s.slug] = d;
    } else {
      const cur = formState[s.slug];
      for (const [k, v] of Object.entries(d)) {
        if (!(k in cur)) cur[k] = v;
      }
      if (s.slug === "upload-courses-browser") {
        const u = cur.content_root_url;
        if (typeof u !== "string" || u.trim() === "") {
          cur.content_root_url = d.content_root_url;
        }
      }
    }
    if (s.slug === "install-courses-folder") {
      const cur = formState[s.slug];
      if (typeof cur.content_folder !== "string") cur.content_folder = "";
      if (typeof cur.excel_filename !== "string") {
        cur.excel_filename = "Шаблон для загрузки курсов.xlsx";
      }
      if (typeof cur.scorm_directory_bundle_id !== "string") cur.scorm_directory_bundle_id = "";
    }
    if (s.scenario_type === "browser") {
      const cur = formState[s.slug];
      if (typeof cur.dry_run !== "boolean") cur.dry_run = true;
      if (typeof cur.debug_screenshots !== "boolean") cur.debug_screenshots = false;
      const mode = String(cur.execution_mode ?? "");
      if (mode !== "auto" && mode !== "headless" && mode !== "headed") cur.execution_mode = "auto";
      if (typeof cur.content_folder !== "string") cur.content_folder = "";
      if (typeof cur.scorm_directory_bundle_id !== "string") cur.scorm_directory_bundle_id = "";
      if (typeof cur.excel_filename !== "string") cur.excel_filename = "";
    }
  }
}

const delForm = computed(() => formState["delete-loaded-files"] ?? {});
const setFormRef = computed(() => formState["set-content-current"] ?? {});
const groupsForm = computed(() => formState["user-groups-change"] ?? {});
const ucpkForm = computed(() => formState["ucpk-measure-tests"] ?? {});
const arhanForm = computed(() => formState["assign-arhan-roles"] ?? {});
const extendForm = computed(() => formState["extend-measure-end"] ?? {});
const logAnalyzeForm = computed(() => formState["analyze-login-export"] ?? {});
const rdPwForm = computed(() => formState["change-rd-web-password"] ?? {});
const archiveForm = computed(() => formState["archive-persons-from-report"] ?? {});
const robinForm = computed(() => formState["rpa-robin-run"] ?? {});
const enrollForm = computed(() => formState["measure-enroll"] ?? {});
const reportFetchForm = computed(() => formState["report-fetch"] ?? {});
const personsImportForm = computed(() => formState["persons-import-from-file"] ?? {});
const certExportForm = computed(() => formState["certificates-export"] ?? {});
const pgExportForm = computed(() => formState["person-groups-export"] ?? {});
const mpExportForm = computed(() => formState["measure-progress-export"] ?? {});
const rolesImportForm = computed(() => formState["roles-import-from-file"] ?? {});
const installSimpleForm = computed(() => formState["install-courses-simple"] ?? {});
const installFolderForm = computed(() => formState["install-courses-folder"] ?? {});
const installFullForm = computed(() => formState["install-courses-full"] ?? {});
const uploadBrowserForm = computed(() => formState["upload-courses-browser"] ?? {});

function isUuidString(x: unknown): boolean {
  return (
    typeof x === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(x.trim())
  );
}

const canRunDelete = computed(
  () =>
    !!connId.value &&
    getIntArray(delForm.value, "file_ids").length > 0 &&
    delForm.value.confirm_irreversible === true &&
    !runningSlug.value,
);

const canRunSet = computed(
  () => !!connId.value && getIntArray(setFormRef.value, "content_ids").length > 0 && !runningSlug.value,
);

const canRunGroups = computed(
  () => !!connId.value && getIntArray(groupsForm.value, "group_ids").length > 0 && !runningSlug.value,
);

const canRunUcpk = computed(() => {
  const m = ucpkForm.value;
  if (!connId.value || !isUuidString(String(m.reestr_stored_file_id ?? "").trim()) || runningSlug.value) {
    return false;
  }
  const keys = [
    "robot_person_id",
    "user_group_id",
    "user_group_id_itog",
    "user_measure_group_id",
    "reestr_resource_id",
  ] as const;
  for (const k of keys) {
    const v = typeof m[k] === "number" ? m[k] : Number(m[k]);
    if (!Number.isFinite(v) || Math.trunc(v) < 1) return false;
  }
  return true;
});

const canRunArhan = computed(() => {
  const m = arhanForm.value;
  const ra = m.role_add_id;
  const rr = m.role_remove_id;
  const addOk = typeof ra === "number" && Number.isInteger(ra) && ra >= 1;
  const remOk = typeof rr === "number" && Number.isInteger(rr) && rr >= 1;
  return (
    !!connId.value &&
    getIntArray(m, "person_ids").length > 0 &&
    !runningSlug.value &&
    addOk &&
    remOk
  );
});

const canRunExtend = computed(
  () =>
    !!connId.value &&
    getProdlenieRows(extendForm.value, "rows").length > 0 &&
    !runningSlug.value,
);

const canRunAnalyze = computed(
  () => isUuidString(logAnalyzeForm.value.stored_file_id) && !runningSlug.value,
);

const canRunRdPw = computed(() => {
  const url = String(rdPwForm.value.rd_password_page_url ?? "").trim();
  const mult = String(rdPwForm.value.accounts_multiline ?? "");
  const hasTabRow = mult
    .split("\n")
    .some((ln) => ln.includes("\t") && ln.trim().length > 0 && !ln.trim().startsWith("#"));
  return url.length > 12 && hasTabRow && !runningSlug.value;
});

const canRunArchive = computed(() => {
  const m = archiveForm.value;
  const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
  const okId = Number.isFinite(tid) && Math.trunc(tid) >= 1;
  return !!connId.value && okId && !runningSlug.value;
});

const canRunRobin = computed(() => {
  const m = robinForm.value;
  const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
  const okId = Number.isFinite(tid) && Math.trunc(tid) >= 1;
  return !!connId.value && okId && !runningSlug.value;
});

const canRunEnroll = computed(() => {
  const m = enrollForm.value;
  const mid = typeof m.measure_id === "number" ? m.measure_id : Number(m.measure_id);
  const okMid = Number.isFinite(mid) && Math.trunc(mid) >= 1;
  return !!connId.value && okMid && getIntArray(m, "person_ids").length > 0 && !runningSlug.value;
});

const canRunReportFetch = computed(() => {
  const m = reportFetchForm.value;
  const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
  return !!connId.value && Number.isFinite(tid) && Math.trunc(tid) >= 1 && !runningSlug.value;
});

const canRunPersonsImport = computed(
  () => !!connId.value && !!lastUploadedPersonsImportFileId.value && !runningSlug.value,
);

const canRunConnOnly = computed(() => !!connId.value && !runningSlug.value);
const canRunCertExport = canRunConnOnly;
const canRunPgExport = canRunConnOnly;
const canRunMpExport = canRunConnOnly;
const canRunRolesImport = computed(
  () => !!connId.value && !!lastUploadedRolesImportFileId.value && !runningSlug.value,
);

const canRunInstallSimple = computed(() => {
  const dir = String(installSimpleForm.value.course_assets_directory ?? "").trim();
  const hasAssets = dir.length > 0 || !!lastUploadedInstallSimpleZipId.value;
  return (
    !!connId.value &&
    !!lastUploadedInstallSimpleExcelId.value &&
    hasAssets &&
    !runningSlug.value
  );
});

const canRunInstallFolder = computed(() => {
  const m = installFolderForm.value;
  const dir = String(m.content_folder ?? "").trim();
  const bundle = String(m.scorm_directory_bundle_id ?? "").trim();
  const excel = String(m.excel_filename ?? "").trim();
  const hasSource = dir.length > 0 || isUuidString(bundle);
  return !!connId.value && hasSource && excel.length > 0 && !runningSlug.value;
});

const canRunInstallFull = computed(
  () =>
    !!connId.value &&
    !!lastUploadedInstallFullExcelId.value &&
    !!lastUploadedInstallFullZipId.value &&
    !runningSlug.value,
);

const canRunUploadBrowser = computed(() => {
  const m = uploadBrowserForm.value;
  const url = String(m.content_root_url ?? "").trim();
  const scormDir = String(m.scorm_files_directory ?? "").trim();
  const hasLocal = uploadBrowserPackageFiles.value.length > 0;
  const hasServerPath = scormDir.length > 0;
  return (
    !!connId.value &&
    !!lastUploadedUploadBrowserExcelId.value &&
    (hasLocal || hasServerPath) &&
    url.length > 8 &&
    !runningSlug.value
  );
});

const canRunDynamic = computed(() => {
  // Универсальный fallback для динамических/новых сценариев,
  // которые не имеют отдельной кнопки в ScenarioRunForm.
  const slug = scenario.value?.slug;
  if (!slug || runningSlug.value) return false;
  const u = scenario.value?.sdo_usage ?? "required";
  if (u === "none") return true;
  return !!connId.value;
});

async function uploadFile(f: File): Promise<string | null> {
  const fd = new FormData();
  fd.append("file", f);
  try {
    const row = await apiUpload<{ id: string }>("/api/files", fd);
    return row.id;
  } catch (e) {
    snack.value = { open: true, text: e instanceof Error ? e.message : "Ошибка загрузки", color: "error" };
    return null;
  }
}

async function onFileDelete(v: File | File[] | null) {
  lastUploadedDeleteFileId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedDeleteFileId.value = id;
    snack.value = { open: true, text: "Файл загружен", color: "success" };
  }
}

async function onFileContent(v: File | File[] | null) {
  lastUploadedContentFileId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedContentFileId.value = id;
    snack.value = { open: true, text: "Файл загружен", color: "success" };
  }
}

async function onFileLoginLog(v: File | File[] | null) {
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    if (scenario.value) ensureForms([scenario.value]);
    setForm("analyze-login-export", { ...formFor("analyze-login-export"), stored_file_id: id });
    snack.value = { open: true, text: "Файл загружен, UUID подставлен в форму", color: "success" };
  }
}

async function onFileUcpkReestr(v: File | File[] | null) {
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    if (scenario.value) ensureForms([scenario.value]);
    setForm("ucpk-measure-tests", { ...formFor("ucpk-measure-tests"), reestr_stored_file_id: id });
    snack.value = { open: true, text: "Реестр загружен, UUID подставлен в форму", color: "success" };
  }
}

async function onFilePersonsImport(v: File | File[] | null) {
  lastUploadedPersonsImportFileId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedPersonsImportFileId.value = id;
    snack.value = { open: true, text: "Excel загружен. Нажмите «Dry-run» для проверки.", color: "success" };
  }
}

async function onFileRolesImport(v: File | File[] | null) {
  lastUploadedRolesImportFileId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedRolesImportFileId.value = id;
    snack.value = { open: true, text: "Excel для ролей загружен.", color: "success" };
  }
}

async function onFileInstallSimpleExcel(v: File | File[] | null) {
  lastUploadedInstallSimpleExcelId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedInstallSimpleExcelId.value = id;
    snack.value = { open: true, text: "Excel для установки курсов загружен.", color: "success" };
  }
}

async function onFileInstallSimpleZip(v: File | File[] | null) {
  lastUploadedInstallSimpleZipId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedInstallSimpleZipId.value = id;
    snack.value = { open: true, text: "Zip с пакетами SCORM загружен.", color: "success" };
  }
}

async function onFileInstallFullExcel(v: File | File[] | null) {
  lastUploadedInstallFullExcelId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedInstallFullExcelId.value = id;
    snack.value = { open: true, text: "Excel (расширенный) загружен.", color: "success" };
  }
}

async function onFileUploadBrowserExcel(v: File | File[] | null) {
  lastUploadedUploadBrowserExcelId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (!id) return;
  lastUploadedUploadBrowserExcelId.value = id;
  const sheet = String(formFor("upload-courses-browser").excel_sheet_name ?? "").trim();
  const qs = sheet ? `?${new URLSearchParams({ sheet_name: sheet }).toString()}` : "";
  let text = "Excel для эталона Playwright загружен.";
  let color: string = "success";
  try {
    const det = await apiFetch<{
      suggested_layout: string;
      confidence: string;
      hints?: string[];
    }>(`/api/files/${encodeURIComponent(id)}/detect-upload-browser-layout${qs}`);
    const lay = det.suggested_layout;
    if (lay === "install_simple" || lay === "interface_rpa" || lay === "install_simple_by_filename") {
      patchUploadBrowserForm({ excel_layout: lay });
    }
    const lbl =
      lay === "interface_rpa"
        ? "Интерфейсный RPA"
        : lay === "install_simple_by_filename"
          ? "Техучеба (строка по D)"
          : "Техучеба / INSTALL";
    const hint0 = det.hints?.[0] ? ` ${det.hints[0]}` : "";
    text = `Excel загружен. Раскладка подобрана: ${lbl} (уверенность: ${det.confidence}).${hint0}`;
    color = "info";
  } catch {
    text = "Excel загружен. Автоанализ раскладки не выполнен — при необходимости выберите вручную.";
  }
  snack.value = { open: true, text, color };
}

function patchUploadBrowserForm(partial: Record<string, unknown>) {
  setForm("upload-courses-browser", { ...formFor("upload-courses-browser"), ...partial });
}

function onUploadBrowserPackagesFolder(files: FileList | null) {
  uploadBrowserPackageFiles.value = [];
  uploadBrowserFolderSummary.value = "";
  if (!files?.length) return;
  const list: File[] = [];
  for (let i = 0; i < files.length; i++) {
    const f = files.item(i);
    if (f) list.push(f);
  }
  uploadBrowserPackageFiles.value = list;
  let total = 0;
  for (const f of list) total += f.size;
  const mb = (total / (1024 * 1024)).toFixed(1);
  uploadBrowserFolderSummary.value = `Файлов: ${list.length}, ~${mb} МБ (будут отправлены на API при запуске)`;
}

async function onFileInstallFullZip(v: File | File[] | null) {
  lastUploadedInstallFullZipId.value = null;
  const f = v == null ? null : Array.isArray(v) ? v[0] : v;
  if (!f) return;
  const id = await uploadFile(f);
  if (id) {
    lastUploadedInstallFullZipId.value = id;
    snack.value = { open: true, text: "Zip с файлами для сценария загружен.", color: "success" };
  }
}

async function extractDeleteIds() {
  if (!lastUploadedDeleteFileId.value) return;
  try {
    const r = await apiFetch<{ ids: number[]; count: number }>(
      `/api/files/${lastUploadedDeleteFileId.value}/extract-ids`,
      { method: "POST" },
    );
    if (scenario.value) ensureForms([scenario.value]);
    setForm("delete-loaded-files", { ...formFor("delete-loaded-files"), file_ids: r.ids });
    snack.value = { open: true, text: `Извлечено ID: ${r.count}`, color: "success" };
  } catch (e) {
    snack.value = {
      open: true,
      text: e instanceof Error ? e.message : "Ошибка",
      color: "error",
    };
  }
}

async function extractContentIds() {
  if (!lastUploadedContentFileId.value) return;
  try {
    const r = await apiFetch<{ ids: number[]; count: number }>(
      `/api/files/${lastUploadedContentFileId.value}/extract-ids`,
      { method: "POST" },
    );
    if (scenario.value) ensureForms([scenario.value]);
    setForm("set-content-current", { ...formFor("set-content-current"), content_ids: r.ids });
    snack.value = { open: true, text: `Извлечено ID: ${r.count}`, color: "success" };
  } catch (e) {
    snack.value = {
      open: true,
      text: e instanceof Error ? e.message : "Ошибка",
      color: "error",
    };
  }
}

async function loadScenario() {
  loading.value = true;
  err.value = "";
  scenario.value = null;
  dynamicBundleSummary.value = "";
  dynamicExcelPaths.value = [];
  scenarioLastRunResult.value = null;
  const sl = slugRef.value;
  if (!sl) {
    loading.value = false;
    return;
  }
  try {
    const [s, cn] = await Promise.all([
      apiFetch<Scenario>(`/api/scenarios/${encodeURIComponent(sl)}`),
      apiFetch<Conn[]>("/api/sdo-connections"),
    ]);
    scenario.value = s;
    connections.value = cn;
    ensureForms([s]);
    const def = cn.find((c) => c.is_default);
    let nextConn = def?.id ?? cn[0]?.id ?? null;
    try {
      const saved = sessionStorage.getItem("smartlms_pref_sdo_connection_id");
      if (saved && cn.some((c) => c.id === saved)) nextConn = saved;
    } catch {
      /* ignore */
    }
    connId.value = nextConn;
  } catch (e) {
    err.value = e instanceof Error ? e.message : "Ошибка загрузки";
  } finally {
    loading.value = false;
  }
}

async function runDelete() {
  if (!connId.value) return;
  const ids = getIntArray(delForm.value, "file_ids");
  if (!ids.length || delForm.value.confirm_irreversible !== true) return;
  await runStreaming("delete-loaded-files", {
    sdo_connection_id: connId.value, file_ids: ids, confirm_irreversible: true,
    ...credOv("delete-loaded-files"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Удалено ${r.deleted ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runSetContent() {
  if (!connId.value) return;
  const ids = getIntArray(setFormRef.value, "content_ids");
  if (!ids.length) return;
  await runStreaming("set-content-current", {
    sdo_connection_id: connId.value, content_ids: ids, ...credOv("set-content-current"),
  }, (r) => {
    const extra = (r.errors as unknown[])?.length ? ` Ошибок: ${(r.errors as unknown[]).length}.` : "";
    return { text: `Обновлено ${r.updated ?? 0} из ${r.total ?? 0}.${extra}`, color: (r.errors as unknown[])?.length ? "warning" : "success" };
  });
}

async function runUserGroups() {
  if (!connId.value) return;
  const m = groupsForm.value;
  const ids = getIntArray(m, "group_ids");
  if (!ids.length) return;
  await runStreaming("user-groups-change", {
    sdo_connection_id: connId.value, group_ids: ids,
    ugrshowsubgroup: String(m.ugrshowsubgroup ?? "2"), ugrshowcatastile: String(m.ugrshowcatastile ?? "1"),
    ...credOv("user-groups-change"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Группы: успешно ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runUcpk() {
  if (!connId.value) return;
  const m = ucpkForm.value;
  const rid = String(m.reestr_stored_file_id ?? "").trim();
  if (!isUuidString(rid)) return;
  const deadlineRaw = m.end_date_deadline;
  let deadline: string;
  if (deadlineRaw instanceof Date) {
    deadline = deadlineRaw.toISOString();
  } else if (typeof deadlineRaw === "string" && deadlineRaw.trim()) {
    deadline = deadlineRaw.trim();
  } else {
    deadline = "2026-12-31T23:59:59";
  }
  await runStreaming("ucpk-measure-tests", {
    sdo_connection_id: connId.value,
    reestr_stored_file_id: rid,
    robot_person_id: Math.trunc(Number(m.robot_person_id)),
    user_group_id: Math.trunc(Number(m.user_group_id)),
    user_group_id_itog: Math.trunc(Number(m.user_group_id_itog)),
    user_measure_group_id: Math.trunc(Number(m.user_measure_group_id)),
    reestr_resource_id: Math.trunc(Number(m.reestr_resource_id)),
    end_date_deadline: deadline,
    ...credOv("ucpk-measure-tests"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    const ok = r.resources_ok ?? 0;
    const tot = r.resources_total ?? 0;
    return {
      text: `УЦПК: успешно обработано ресурсов ${ok} из ${tot}.${errs.length ? ` Сообщений: ${errs.length}.` : ""}`,
      color: errs.length ? "warning" : "success",
    };
  });
}

async function runArhan() {
  if (!connId.value) return;
  const m = arhanForm.value;
  const ids = getIntArray(m, "person_ids");
  if (!ids.length) return;
  const ra = typeof m.role_add_id === "number" ? m.role_add_id : Number(m.role_add_id);
  const rr = typeof m.role_remove_id === "number" ? m.role_remove_id : Number(m.role_remove_id);
  await runStreaming("assign-arhan-roles", {
    sdo_connection_id: connId.value, person_ids: ids,
    role_add_id: Number.isFinite(ra) ? Math.trunc(ra) : 2327,
    role_remove_id: Number.isFinite(rr) ? Math.trunc(rr) : 28,
    ...credOv("assign-arhan-roles"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Arhan: полных циклов ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runExtendMeasure() {
  if (!connId.value) return;
  const m = extendForm.value;
  const rows = getProdlenieRows(m, "rows");
  if (!rows.length) return;
  const ctor = String(m.constructor_date_field ?? "").trim() || "constructorfield0eb4c1dbafb94385ada1";
  await runStreaming("extend-measure-end", {
    sdo_connection_id: connId.value, rows, constructor_date_field: ctor,
    ...credOv("extend-measure-end"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Продление: успешно ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runAnalyzeLoginExport() {
  const id = String(logAnalyzeForm.value.stored_file_id ?? "").trim();
  if (!isUuidString(id)) return;
  await runStreaming("analyze-login-export", { stored_file_id: id }, (r) => {
    const cols = (r.columns as string[]) ?? [];
    const nodes = (r.nodes_distinct as string[]) ?? [];
    return { text: `Разбор: строк данных ${r.row_count ?? 0}, колонок ${cols.length}, уникальных нод ${nodes.length}.`, color: "success" };
  });
}

async function runArchiveFromReport() {
  if (!connId.value) return;
  const m = archiveForm.value;
  const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
  if (!Number.isFinite(tid) || Math.trunc(tid) < 1) return;
  let maxRows = typeof m.max_report_rows === "number" ? m.max_report_rows : Number(m.max_report_rows ?? 500);
  if (!Number.isFinite(maxRows)) maxRows = 500;
  maxRows = Math.min(2000, Math.max(1, Math.trunc(maxRows)));
  await runStreaming("archive-persons-from-report", {
    sdo_connection_id: connId.value, report_template_id: Math.trunc(tid),
    person_id_column: String(m.person_id_column ?? "ID").trim() || "ID", max_report_rows: maxRows,
    ...credOv("archive-persons-from-report"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Архивация: успешно ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runRpaRobin() {
  if (!connId.value) return;
  const m = robinForm.value;
  const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
  if (!Number.isFinite(tid) || Math.trunc(tid) < 1) return;
  let maxRows = typeof m.max_report_rows === "number" ? m.max_report_rows : Number(m.max_report_rows ?? 500);
  if (!Number.isFinite(maxRows)) maxRows = 500;
  maxRows = Math.min(2000, Math.max(1, Math.trunc(maxRows)));
  await runStreaming("rpa-robin-run", {
    sdo_connection_id: connId.value,
    report_template_id: Math.trunc(tid),
    person_id_column: String(m.person_id_column ?? "ID").trim() || "ID",
    max_report_rows: maxRows,
    robot70_enabled: m.robot70_enabled === true,
    robot70_base_url: String(m.robot70_base_url ?? "").trim(),
    robot_conf_el: String(m.robot_conf_el ?? "").trim(),
    robot_client_ip: String(m.robot_client_ip ?? "").trim(),
    espp_enabled: m.espp_enabled === true,
    espp_base_url: String(m.espp_base_url ?? "").trim(),
    espp_user: String(m.espp_user ?? "").trim(),
    espp_password: String(m.espp_password ?? ""),
    ek_robot: String(m.ek_robot ?? "").trim(),
    rro_code: String(m.rro_code ?? "").trim(),
    assignee: String(m.assignee ?? "").trim(),
    job_operation: String(m.job_operation ?? "").trim(),
    work_time: String(m.work_time ?? "00:02").trim(),
    mtnk_preset: String(m.mtnk_preset ?? "production"),
    espp_delay_seconds: Math.trunc(Number(m.espp_delay_seconds ?? 0)),
    verify_tls_external: m.verify_tls_external !== false,
    ...credOv("rpa-robin-run"),
  }, (r) => {
    const blocked = r.robot_blocked ? " Робот 70: запуск заблокирован." : "";
    const espp = r.espp as { completed: number } | null;
    const esppPart = espp ? ` ESPP: нарядов выполнено ${espp.completed}.` : "";
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `РПА-РОБИН: архивировано ${r.updated ?? 0} из ${r.total ?? 0} (в отчёте ${r.report_data_rows ?? 0} строк).${blocked}${esppPart}${errs.length ? ` СДО ошибок: ${errs.length}.` : ""}`, color: errs.length || r.robot_blocked ? "warning" : "success" };
  });
}

async function runChangeRdPw() {
  const m = rdPwForm.value;
  const url = String(m.rd_password_page_url ?? "").trim();
  const mult = String(m.accounts_multiline ?? "");
  if (url.length < 13 || !mult.includes("\t")) return;
  await runStreaming("change-rd-web-password", {
    rd_password_page_url: url,
    rd_domain: String(m.rd_domain ?? "GVC").trim() || "GVC",
    verify_tls: m.verify_tls !== false,
    rd_cookie_domain: String(m.rd_cookie_domain ?? "").trim(),
    rd_cookie_value: String(m.rd_cookie_value ?? "").trim(),
    accounts_multiline: mult,
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `RD Web: без ошибок по ответу портала ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Строк с ошибкой: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runMeasureEnroll() {
  if (!connId.value) return;
  const m = enrollForm.value;
  const mid = typeof m.measure_id === "number" ? m.measure_id : Number(m.measure_id);
  if (!Number.isFinite(mid) || Math.trunc(mid) < 1) return;
  const ids = getIntArray(m, "person_ids");
  if (!ids.length) return;
  await runStreaming("measure-enroll", {
    sdo_connection_id: connId.value, measure_id: Math.trunc(mid), person_ids: ids, unenroll: m.unenroll === true,
    ...credOv("measure-enroll"),
  }, (r) => {
    const action = r.action === "unenroll" ? "Снятие" : "Запись";
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `${action}: успешно ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runCertExport() {
  if (!connId.value) return;
  const m = certExportForm.value;
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
  if (!Number.isFinite(maxRows)) maxRows = 2000;
  maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
  const pidRaw = typeof m.person_id === "number" ? m.person_id : Number(m.person_id ?? 0);
  const personId = Number.isFinite(pidRaw) && Math.trunc(pidRaw) >= 1 ? Math.trunc(pidRaw) : null;
  await runStreaming("certificates-export", {
    sdo_connection_id: connId.value, max_rows: maxRows, person_id: personId,
    ...credOv("certificates-export"),
  }, (r) => {
    if (!r.ok) return { text: `Ошибка: ${r.error}`, color: "error" };
    const cols = (r.column_names as string[]) ?? [];
    return { text: `Сертификаты: строк ${r.total_rows ?? 0}, колонок ${cols.length}.`, color: "success" };
  });
}

async function runPgExport() {
  if (!connId.value) return;
  const m = pgExportForm.value;
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
  if (!Number.isFinite(maxRows)) maxRows = 2000;
  maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
  await runStreaming("person-groups-export", {
    sdo_connection_id: connId.value, max_rows: maxRows,
    ...credOv("person-groups-export"),
  }, (r) => {
    if (!r.ok) return { text: `Ошибка: ${r.error}`, color: "error" };
    const cols = (r.column_names as string[]) ?? [];
    return { text: `Группы: строк ${r.total_rows ?? 0}, колонок ${cols.length}.`, color: "success" };
  });
}

async function runMpExport() {
  if (!connId.value) return;
  const m = mpExportForm.value;
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
  if (!Number.isFinite(maxRows)) maxRows = 2000;
  maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
  const midRaw = typeof m.measure_id === "number" ? m.measure_id : Number(m.measure_id ?? 0);
  const measureId = Number.isFinite(midRaw) && Math.trunc(midRaw) >= 1 ? Math.trunc(midRaw) : null;
  const asOf = String(m.as_of_date ?? "").trim();
  await runStreaming("measure-progress-export", {
    sdo_connection_id: connId.value, measure_id: measureId, max_rows: maxRows,
    only_overdue: m.only_overdue === true, deadline_column: String(m.deadline_column ?? "").trim(),
    as_of_date: asOf.length ? asOf : null,
    ...credOv("measure-progress-export"),
  }, (r) => {
    if (!r.ok) return { text: `Ошибка: ${r.error}`, color: "error" };
    const cols = (r.column_names as string[]) ?? [];
    const meta = r.meta && typeof r.meta === "object" ? r.meta as Record<string, unknown> : null;
    const extra = meta?.fetched_before_filter != null ? ` (из ${meta.fetched_before_filter} до фильтра)` : "";
    return { text: `Прогресс: строк ${r.total_rows ?? 0}, колонок ${cols.length}.${extra}`, color: "success" };
  });
}

async function runRolesImport(dry: boolean) {
  if (!connId.value || !lastUploadedRolesImportFileId.value) return;
  const m = rolesImportForm.value;
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
  if (!Number.isFinite(maxRows)) maxRows = 2000;
  maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
  const dAdd = typeof m.default_role_add_id === "number" ? m.default_role_add_id : Number(m.default_role_add_id ?? 2327);
  const dRem = typeof m.default_role_remove_id === "number" ? m.default_role_remove_id : Number(m.default_role_remove_id ?? 28);
  await runStreaming("roles-import-from-file", {
    sdo_connection_id: connId.value,
    stored_file_id: lastUploadedRolesImportFileId.value,
    id_column: String(m.id_column ?? "").trim(),
    role_add_column: String(m.role_add_column ?? "").trim(),
    role_remove_column: String(m.role_remove_column ?? "").trim(),
    default_role_add_id: Number.isFinite(dAdd) ? Math.trunc(dAdd) : 2327,
    default_role_remove_id: Number.isFinite(dRem) ? Math.trunc(dRem) : 28,
    max_rows: maxRows,
    dry_run: dry,
    ...credOv("roles-import-from-file"),
  }, (r) => {
    if (!r.ok) return { text: `Ошибка: ${r.error}`, color: "error" };
    if (r.dry_run) return { text: `Роли dry-run: ${r.total ?? 0} строк, колонка ID «${r.detected_id_column ?? ""}».`, color: "info" };
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Роли: обработано ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runReportFetch() {
  if (!connId.value) return;
  const m = reportFetchForm.value;
  const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
  if (!Number.isFinite(tid) || Math.trunc(tid) < 1) return;
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
  if (!Number.isFinite(maxRows)) maxRows = 2000;
  maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
  await runStreaming("report-fetch", {
    sdo_connection_id: connId.value, report_template_id: Math.trunc(tid), max_rows: maxRows,
    ...credOv("report-fetch"),
  }, (r) => {
    if (!r.ok) return { text: `Ошибка отчёта: ${r.error}`, color: "error" };
    const cols = (r.column_names as string[]) ?? [];
    const rows = (r.rows as Record<string, unknown>[]) ?? [];
    return { text: `Отчёт: всего строк ${r.total_rows ?? 0}, колонок ${cols.length}. Первая строка: ${JSON.stringify(rows[0] ?? {}).slice(0, 120)}`, color: "success" };
  });
}

function intFromForm(v: unknown, fallback: number, min = 1): number {
  const n = typeof v === "number" ? v : Number(v ?? fallback);
  if (!Number.isFinite(n)) return fallback;
  const t = Math.trunc(n);
  return t >= min ? t : fallback;
}

function credOv(slug: string): Record<string, string> {
  const m = formFor(slug);
  const ov: Record<string, string> = {};
  for (const k of ["appid_override", "secretkey_override", "web_login_override", "web_password_override"] as const) {
    const v = String((m as Record<string, unknown>)[k] ?? "").trim();
    if (v) ov[k] = v;
  }
  return ov;
}

function clearInstallFolderBundleUi() {
  installFolderBundleSummary.value = "";
  installFolderExcelPaths.value = [];
}

function patchInstallFolderServerPath(raw: string) {
  const v = String(raw ?? "");
  const cur = { ...formFor("install-courses-folder") };
  setForm("install-courses-folder", {
    ...cur,
    content_folder: v,
    scorm_directory_bundle_id: v.trim() ? "" : String(cur.scorm_directory_bundle_id ?? ""),
  });
  if (v.trim()) {
    clearInstallFolderBundleUi();
  }
}

async function onInstallFolderPackagesFolderChange(ev: Event) {
  const el = ev.target as HTMLInputElement;
  const list = el.files;
  clearInstallFolderBundleUi();
  if (!list?.length) {
    el.value = "";
    return;
  }
  const fd = new FormData();
  for (const f of list) {
    const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath?.trim() || f.name;
    fd.append("files", f, rel);
  }
  try {
    installFolderBundleSummary.value = "Загрузка папки на сервер API: 0%";
    const row = await apiUploadWithProgress<{ id: string; file_count: number }>(
      "/api/files/upload-directory",
      fd,
      (loaded, total) => {
        if (total > 0) {
          const pct = Math.round((loaded / total) * 100);
          installFolderBundleSummary.value = `Загрузка папки на сервер API: ${pct}%`;
        }
      },
    );
    installFolderBundleSummary.value = `На сервере API: ${row.file_count} файлов`;
    const xf = await apiFetch<{ paths: string[] }>(
      `/api/files/directory-bundles/${encodeURIComponent(row.id)}/excel-files`,
    );
    installFolderExcelPaths.value = xf.paths;
    const cur = { ...formFor("install-courses-folder") };
    const firstExcel = xf.paths[0] ?? "Шаблон для загрузки курсов.xlsx";
    setForm("install-courses-folder", {
      ...cur,
      content_folder: "",
      scorm_directory_bundle_id: row.id,
      excel_filename: firstExcel,
    });
    snack.value = {
      open: true,
      text:
        xf.paths.length === 0
          ? "Папка загружена, Excel (.xlsx) в ней не найден — укажите имя вручную."
          : "Папка загружена. Excel лежит в той же папке, что и SCORM — при необходимости смените файл в списке.",
      color: xf.paths.length === 0 ? "warning" : "success",
    };
  } catch (e) {
    snack.value = {
      open: true,
      text: e instanceof Error ? e.message : "Ошибка загрузки папки",
      color: "error",
    };
  }
  el.value = "";
}

function formatInstallFolderResultRu(r: {
  updated?: number;
  total?: number;
  skipped?: number;
  error_count?: number;
  errors?: Array<{ row?: number; step?: string; error?: string }>;
}): string {
  const u = r.updated ?? 0;
  const t = r.total ?? 0;
  const sk = r.skipped ?? 0;
  const ec = r.error_count ?? 0;
  const parts: string[] = [];
  parts.push(`Установлено курсов в СДО: ${u} из ${t} строк в отчёте.`);
  if (sk > 0) {
    parts.push(`Пропущено (уже есть ID мероприятия в столбце M): ${sk}.`);
  }
  if (ec > 0) {
    const errs = r.errors ?? [];
    const sample = errs
      .slice(0, 3)
      .map((e) => {
        const row = e.row != null ? String(e.row) : "?";
        const step = e.step != null ? String(e.step) : "?";
        const err = String(e.error ?? "").slice(0, 120);
        return `строка ${row} (${step}): ${err}`;
      })
      .join("; ");
    parts.push(`Не установлено из-за ошибок: ${ec}.${sample ? ` Примеры: ${sample}` : ""}`);
  }
  parts.push(
    "Чтобы продолжить с места остановки, запустите сценарий снова с тем же Excel — строки с заполненным столбцом M пропускаются.",
  );
  return parts.join(" ");
}

async function runInstallCoursesFolder() {
  const m = installFolderForm.value;
  const folder = String(m.content_folder ?? "").trim();
  const bundle = String(m.scorm_directory_bundle_id ?? "").trim();
  if (!connId.value) return;
  const excelFn = String(m.excel_filename ?? "").trim() || "Шаблон для загрузки курсов.xlsx";
  if (!excelFn) return;
  if (!folder && !isUuidString(bundle)) return;
  const body: Record<string, unknown> = {
    sdo_connection_id: connId.value, excel_filename: excelFn,
    ...credOv("install-courses-folder"),
  };
  if (isUuidString(bundle)) body.scorm_directory_bundle_id = bundle;
  else body.content_folder = folder;
  await runStreaming("install-courses-folder", body, (r) => {
    const ru = formatInstallFolderResultRu(r as Parameters<typeof formatInstallFolderResultRu>[0]);
    const ec = (r.error_count as number) ?? 0;
    return { text: ru, color: ec > 0 ? "warning" : "success" };
  });
}

async function runInstallCoursesSimple() {
  const assetsDir = String(installSimpleForm.value.course_assets_directory ?? "").trim();
  const hasZip = !!lastUploadedInstallSimpleZipId.value;
  if (!connId.value || !lastUploadedInstallSimpleExcelId.value || (!assetsDir && !hasZip)) return;
  const m = installSimpleForm.value;
  const defField = "constructorfield0eb4c1dbafb94385ada1";
  const contentValidUntil = String(m.content_valid_until ?? "").trim();
  await runStreaming("install-courses-simple", {
    sdo_connection_id: connId.value,
    excel_stored_file_id: lastUploadedInstallSimpleExcelId.value,
    ...(hasZip ? { course_assets_zip_stored_file_id: lastUploadedInstallSimpleZipId.value } : {}),
    course_assets_directory: assetsDir,
    report_template_content_group: intFromForm(m.report_template_content_group, 10416),
    report_template_measure_group: intFromForm(m.report_template_measure_group, 10414),
    constructor_date_field: String(m.constructor_date_field ?? "").trim() || defField,
    ...(contentValidUntil ? { content_valid_until: contentValidUntil } : {}),
    start_row: intFromForm(m.start_row, 2, 1),
    skip_if_measure_id: m.skip_if_measure_id !== false,
    ...credOv("install-courses-simple"),
  }, (r) => {
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Обработано строк: ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runInstallCoursesFull() {
  if (!connId.value || !lastUploadedInstallFullExcelId.value || !lastUploadedInstallFullZipId.value) return;
  const m = installFullForm.value;
  const defField = "constructorfield0eb4c1dbafb94385ada1";
  await runStreaming("install-courses-full", {
    sdo_connection_id: connId.value,
    excel_stored_file_id: lastUploadedInstallFullExcelId.value,
    course_assets_zip_stored_file_id: lastUploadedInstallFullZipId.value,
    standard_access_schema: m.standard_access_schema !== false,
    report_template_direction: intFromForm(m.report_template_direction, 11040),
    report_template_tag: intFromForm(m.report_template_tag, 10395),
    report_template_qua: intFromForm(m.report_template_qua, 11435),
    report_template_after_approval: intFromForm(m.report_template_after_approval, 11201),
    rubricator_id: String(m.rubricator_id ?? "1492").trim() || "1492",
    notification_choosing_id: String(m.notification_choosing_id ?? "4508").trim() || "4508",
    survey_id: String(m.survey_id ?? "3435").trim() || "3435",
    certificate_choosing_id: String(m.certificate_choosing_id ?? "654").trim() || "654",
    probation_measure_group_id: intFromForm(m.probation_measure_group_id, 44619),
    kdk_base_url: String(m.kdk_base_url ?? "https://kdk.rzd").trim() || "https://kdk.rzd",
    upload_scorm_filename_alias: String(m.upload_scorm_filename_alias ?? "ДКРЭ.zip").trim() || "ДКРЭ.zip",
    constructor_date_field: String(m.constructor_date_field ?? "").trim() || defField,
    start_row: intFromForm(m.start_row, 21, 1),
    ...credOv("install-courses-full"),
  }, (r) => {
    const extra = (r.errors as unknown[])?.length ? ` Ошибок: ${(r.errors as unknown[]).length}.` : "";
    return { text: `Установлено курсов: ${r.updated ?? 0} из ${r.total ?? 0}.${extra}`, color: (r.errors as unknown[])?.length ? "warning" : "success" };
  });
}

async function runPersonsImport(dry: boolean) {
  if (!connId.value || !lastUploadedPersonsImportFileId.value) return;
  const m = personsImportForm.value;
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
  if (!Number.isFinite(maxRows)) maxRows = 2000;
  maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
  await runStreaming("persons-import-from-file", {
    sdo_connection_id: connId.value,
    stored_file_id: lastUploadedPersonsImportFileId.value,
    id_column: String(m.id_column ?? "").trim(),
    max_rows: maxRows,
    dry_run: dry,
    ...credOv("persons-import-from-file"),
  }, (r) => {
    if (!r.ok) return { text: `Ошибка: ${r.error}`, color: "error" };
    if (r.dry_run) {
      const preview = (r.preview_rows as Record<string, unknown>[]) ?? [];
      return { text: `Dry-run: ${r.total ?? 0} строк, колонка ID «${r.detected_id_column ?? ""}». Пример: ${JSON.stringify(preview[0] ?? {}).slice(0, 120)}`, color: "info" };
    }
    const errs = (r.errors as unknown[]) ?? [];
    return { text: `Импорт: обновлено ${r.updated ?? 0} из ${r.total ?? 0}.${errs.length ? ` Ошибок: ${errs.length}.` : ""}`, color: errs.length ? "warning" : "success" };
  });
}

async function runUploadCoursesBrowser() {
  if (!connId.value || !lastUploadedUploadBrowserExcelId.value) return;
  const m = uploadBrowserForm.value;
  const scormDir = String(m.scorm_files_directory ?? "").trim();
  const localFiles = uploadBrowserPackageFiles.value;
  if (localFiles.length === 0 && !scormDir) {
    snack.value = {
      open: true,
      text:
        "Выберите папку с пакетами на этом компьютере или укажите путь к каталогу на сервере API (если API видит тот же диск).",
      color: "error",
    };
    return;
  }
  let contentUrl = String(m.content_root_url ?? "").trim();
  if (contentUrl.length < 9 && scenario.value?.parameters_schema) {
    const def = (scenario.value.parameters_schema as ParametersSchema).properties?.content_root_url?.default;
    if (typeof def === "string" && def.trim().length > 8) contentUrl = def.trim();
  }
  if (contentUrl.length < 9) {
    snack.value = { open: true, text: "Задайте URL раздела контента (блок «Другой стенд»).", color: "error" };
    return;
  }
  let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 100);
  if (!Number.isFinite(maxRows)) maxRows = 100;
  maxRows = Math.min(500, Math.max(1, Math.trunc(maxRows)));
  uploadBrowserAbort?.abort();
  uploadBrowserAbort = new AbortController();
  scenarioLastRunResult.value = null;
  runningSlug.value = "upload-courses-browser";
  progressPct.value = 0;
  progressMsg.value = "Подготовка…";
  const mapCeleryPct = localFiles.length > 0;
  let bundleId: string | null = null;
  try {
    if (localFiles.length > 0) {
      progressMsg.value = "Загрузка пакетов на сервер API…";
      const fd = new FormData();
      for (const f of localFiles) {
        const rel =
          (f as File & { webkitRelativePath?: string }).webkitRelativePath?.trim() || f.name;
        fd.append("files", f, rel);
      }
      const row = await apiUploadWithProgress<{ id: string; file_count: number; total_bytes: number }>(
        "/api/files/upload-directory",
        fd,
        (loaded, total) => {
          if (total > 0) {
            progressPct.value = Math.min(40, Math.round((loaded / total) * 40));
            progressMsg.value = `Отправка пакетов на API: ${Math.round((loaded / total) * 100)}%`;
          }
        },
        uploadBrowserAbort.signal,
      );
      bundleId = row.id;
      progressPct.value = 41;
      progressMsg.value = "Отправка пакетов завершена, постановка в очередь…";
    }

    const excelLayout = (() => {
      const x = String(m.excel_layout ?? "install_simple").trim();
      if (x === "interface_rpa" || x === "install_simple_by_filename") return x;
      return "install_simple";
    })();
    const startJson: Record<string, unknown> = {
      sdo_connection_id: connId.value,
      excel_stored_file_id: lastUploadedUploadBrowserExcelId.value,
      content_root_url: contentUrl,
      start_row: intFromForm(m.start_row, 2, 1),
      max_rows: maxRows,
      excel_layout: excelLayout,
      excel_sheet_name: String(m.excel_sheet_name ?? "").trim(),
      ...credOv("upload-courses-browser"),
    };
    if (bundleId) {
      startJson.scorm_directory_bundle_id = bundleId;
    } else {
      startJson.scorm_files_directory = scormDir;
    }

    progressMsg.value = "Запрос к API: постановка сценария в очередь…";
    progressPct.value = mapCeleryPct ? Math.max(progressPct.value, 43) : 0;

    const startAbort = new AbortController();
    const onUploadAbort = () => startAbort.abort();
    uploadBrowserAbort.signal.addEventListener("abort", onUploadAbort);
    const startTimeoutMs = 180_000;
    const startTimer = window.setTimeout(() => startAbort.abort(), startTimeoutMs);
    let task_id: string;
    try {
      const started = await apiFetch<{ task_id: string }>("/api/scenarios/upload-courses-browser/start", {
        method: "POST",
        json: startJson,
        signal: startAbort.signal,
      });
      task_id = started.task_id;
      activeTaskId = task_id;
    } catch (e) {
      if ((e as Error).name === "AbortError") {
        throw new Error(
          uploadBrowserAbort.signal.aborted
            ? "Операция отменена"
            : `Нет ответа от API за ${Math.round(startTimeoutMs / 1000)} с (проверьте backend и CELERY / SQLite).`,
        );
      }
      throw e;
    } finally {
      window.clearTimeout(startTimer);
      uploadBrowserAbort.signal.removeEventListener("abort", onUploadAbort);
    }
    snack.value = {
      open: true,
      text: "Загрузка курсов запущена в фоне (Celery). Прогресс ниже; статус записи — Мониторинг → Задачи.",
      color: "info",
    };
    if (!mapCeleryPct) {
      progressPct.value = 0;
      progressMsg.value = "Постановка в очередь…";
    } else {
      progressPct.value = Math.max(progressPct.value, 46);
      progressMsg.value = "Подключение к потоку прогресса…";
    }
    await openAuthorizedEventStream(
      `/api/tasks/${encodeURIComponent(task_id)}/stream`,
      (data) => {
        try {
          const j = JSON.parse(data) as {
            pct?: number;
            message?: string;
            done?: boolean;
            error?: string;
            result?: {
              ok?: boolean;
              message?: string;
              excel_max_row?: number;
              processed?: number;
              errors?: { row?: number; error?: string }[];
            };
          };
          if (j.error) {
            scenarioLastRunResult.value = { ok: false, message: j.error };
            snack.value = { open: true, text: j.error, color: "error" };
            uploadBrowserAbort?.abort();
            return;
          }
          if (typeof j.pct === "number") {
            progressPct.value = mapCeleryPct ? 42 + Math.round(j.pct * 0.58) : j.pct;
          }
          if (j.message) progressMsg.value = j.message;
          if (j.done && j.result) {
            const r = j.result;
            scenarioLastRunResult.value = r as Record<string, unknown>;
            const errHint =
              r.errors?.length && r.errors[0]?.error
                ? ` Первая ошибка (стр. ${r.errors[0].row ?? "—"}): ${String(r.errors[0].error).slice(0, 160)}`
                : "";
            snack.value = {
              open: true,
              text: `${String(r.message ?? "Готово")} Обработано: ${r.processed ?? 0}, строк в листе ≈ ${r.excel_max_row ?? 0}.${errHint}`,
              color: r.ok ? "success" : "warning",
            };
          }
        } catch {
          /* ignore */
        }
      },
      uploadBrowserAbort.signal,
    );
  } catch (e) {
    if ((e as Error).name !== "AbortError") {
      const msg = e instanceof Error ? e.message : "Ошибка фоновой задачи";
      scenarioLastRunResult.value = { ok: false, message: msg };
      snack.value = {
        open: true,
        text: msg,
        color: "error",
      };
    }
  } finally {
    runningSlug.value = null;
    uploadBrowserAbort = null;
    activeTaskId = null;
    progressPct.value = 0;
    progressMsg.value = "";
  }
}

function buildDynamicScenarioBody(): { slug: string; body: Record<string, unknown> } | null {
  const sc = scenario.value;
  if (!sc?.slug) return null;
  const usage = sc.sdo_usage ?? "required";
  if (usage !== "none" && !connId.value) return null;
  const slug = sc.slug;
  const base = formFor(slug);
  const { dry_run, debug_screenshots, execution_mode, ...rest } = base;
  const OMIT_FROM_KWARGS = [
    "appid_override",
    "secretkey_override",
    "web_login_override",
    "web_password_override",
  ] as const;
  const kwargs = { ...rest } as Record<string, unknown>;
  for (const k of OMIT_FROM_KWARGS) {
    delete kwargs[k];
  }
  const body: Record<string, unknown> = {
    sdo_connection_id: connId.value,
    kwargs,
    dry_run: dry_run === true,
    debug_screenshots: debug_screenshots === true,
    execution_mode:
      execution_mode === "headless" || execution_mode === "headed" || execution_mode === "auto"
        ? execution_mode
        : "auto",
    ...credOv(slug),
  };
  return { slug, body };
}

/** Тело POST /api/scenarios/{slug}/start для фона и расписаний (все шаблоны формы + динамический fallback). */
function buildOrchestratorScenarioBody(): { slug: string; body: Record<string, unknown> } | null {
  const sc = scenario.value;
  if (!sc?.slug || runningSlug.value) return null;
  const slug = sc.slug;

  switch (slug) {
    case "delete-loaded-files": {
      if (!connId.value) return null;
      const ids = getIntArray(delForm.value, "file_ids");
      if (!ids.length || delForm.value.confirm_irreversible !== true) return null;
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          file_ids: ids,
          confirm_irreversible: true,
          ...credOv(slug),
        },
      };
    }
    case "set-content-current": {
      if (!connId.value) return null;
      const ids = getIntArray(setFormRef.value, "content_ids");
      if (!ids.length) return null;
      return {
        slug,
        body: { sdo_connection_id: connId.value, content_ids: ids, ...credOv(slug) },
      };
    }
    case "user-groups-change": {
      if (!connId.value) return null;
      const m = groupsForm.value;
      const ids = getIntArray(m, "group_ids");
      if (!ids.length) return null;
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          group_ids: ids,
          ugrshowsubgroup: String(m.ugrshowsubgroup ?? "2"),
          ugrshowcatastile: String(m.ugrshowcatastile ?? "1"),
          ...credOv(slug),
        },
      };
    }
    case "ucpk-measure-tests": {
      if (!connId.value) return null;
      const m = ucpkForm.value;
      const rid = String(m.reestr_stored_file_id ?? "").trim();
      if (!isUuidString(rid)) return null;
      const keys = [
        "robot_person_id",
        "user_group_id",
        "user_group_id_itog",
        "user_measure_group_id",
        "reestr_resource_id",
      ] as const;
      for (const k of keys) {
        const v = typeof m[k] === "number" ? m[k] : Number(m[k]);
        if (!Number.isFinite(v) || Math.trunc(v) < 1) return null;
      }
      const deadlineRaw = m.end_date_deadline;
      let deadline: string;
      if (deadlineRaw instanceof Date) {
        deadline = deadlineRaw.toISOString();
      } else if (typeof deadlineRaw === "string" && deadlineRaw.trim()) {
        deadline = deadlineRaw.trim();
      } else {
        deadline = "2026-12-31T23:59:59";
      }
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          reestr_stored_file_id: rid,
          robot_person_id: Math.trunc(Number(m.robot_person_id)),
          user_group_id: Math.trunc(Number(m.user_group_id)),
          user_group_id_itog: Math.trunc(Number(m.user_group_id_itog)),
          user_measure_group_id: Math.trunc(Number(m.user_measure_group_id)),
          reestr_resource_id: Math.trunc(Number(m.reestr_resource_id)),
          end_date_deadline: deadline,
          ...credOv(slug),
        },
      };
    }
    case "assign-arhan-roles": {
      if (!connId.value) return null;
      const m = arhanForm.value;
      const ids = getIntArray(m, "person_ids");
      if (!ids.length) return null;
      const ra = typeof m.role_add_id === "number" ? m.role_add_id : Number(m.role_add_id);
      const rr = typeof m.role_remove_id === "number" ? m.role_remove_id : Number(m.role_remove_id);
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          person_ids: ids,
          role_add_id: Number.isFinite(ra) ? Math.trunc(ra) : 2327,
          role_remove_id: Number.isFinite(rr) ? Math.trunc(rr) : 28,
          ...credOv(slug),
        },
      };
    }
    case "extend-measure-end": {
      if (!connId.value) return null;
      const m = extendForm.value;
      const rows = getProdlenieRows(m, "rows");
      if (!rows.length) return null;
      const ctor = String(m.constructor_date_field ?? "").trim() || "constructorfield0eb4c1dbafb94385ada1";
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          rows,
          constructor_date_field: ctor,
          ...credOv(slug),
        },
      };
    }
    case "analyze-login-export": {
      const id = String(logAnalyzeForm.value.stored_file_id ?? "").trim();
      if (!isUuidString(id)) return null;
      return { slug, body: { stored_file_id: id } };
    }
    case "archive-persons-from-report": {
      if (!connId.value) return null;
      const m = archiveForm.value;
      const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
      if (!Number.isFinite(tid) || Math.trunc(tid) < 1) return null;
      let maxRows = typeof m.max_report_rows === "number" ? m.max_report_rows : Number(m.max_report_rows ?? 500);
      if (!Number.isFinite(maxRows)) maxRows = 500;
      maxRows = Math.min(2000, Math.max(1, Math.trunc(maxRows)));
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          report_template_id: Math.trunc(tid),
          person_id_column: String(m.person_id_column ?? "ID").trim() || "ID",
          max_report_rows: maxRows,
          ...credOv(slug),
        },
      };
    }
    case "rpa-robin-run": {
      if (!connId.value) return null;
      const m = robinForm.value;
      const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
      if (!Number.isFinite(tid) || Math.trunc(tid) < 1) return null;
      let maxRows = typeof m.max_report_rows === "number" ? m.max_report_rows : Number(m.max_report_rows ?? 500);
      if (!Number.isFinite(maxRows)) maxRows = 500;
      maxRows = Math.min(2000, Math.max(1, Math.trunc(maxRows)));
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          report_template_id: Math.trunc(tid),
          person_id_column: String(m.person_id_column ?? "ID").trim() || "ID",
          max_report_rows: maxRows,
          robot70_enabled: m.robot70_enabled === true,
          robot70_base_url: String(m.robot70_base_url ?? "").trim(),
          robot_conf_el: String(m.robot_conf_el ?? "").trim(),
          robot_client_ip: String(m.robot_client_ip ?? "").trim(),
          espp_enabled: m.espp_enabled === true,
          espp_base_url: String(m.espp_base_url ?? "").trim(),
          espp_user: String(m.espp_user ?? "").trim(),
          espp_password: String(m.espp_password ?? ""),
          ek_robot: String(m.ek_robot ?? "").trim(),
          rro_code: String(m.rro_code ?? "").trim(),
          assignee: String(m.assignee ?? "").trim(),
          job_operation: String(m.job_operation ?? "").trim(),
          work_time: String(m.work_time ?? "00:02").trim(),
          mtnk_preset: String(m.mtnk_preset ?? "production"),
          espp_delay_seconds: Math.trunc(Number(m.espp_delay_seconds ?? 0)),
          verify_tls_external: m.verify_tls_external !== false,
          ...credOv(slug),
        },
      };
    }
    case "change-rd-web-password": {
      const m = rdPwForm.value;
      const url = String(m.rd_password_page_url ?? "").trim();
      const mult = String(m.accounts_multiline ?? "");
      if (url.length < 13 || !mult.includes("\t")) return null;
      return {
        slug,
        body: {
          rd_password_page_url: url,
          rd_domain: String(m.rd_domain ?? "GVC").trim() || "GVC",
          verify_tls: m.verify_tls !== false,
          rd_cookie_domain: String(m.rd_cookie_domain ?? "").trim(),
          rd_cookie_value: String(m.rd_cookie_value ?? "").trim(),
          accounts_multiline: mult,
        },
      };
    }
    case "measure-enroll": {
      if (!connId.value) return null;
      const m = enrollForm.value;
      const mid = typeof m.measure_id === "number" ? m.measure_id : Number(m.measure_id);
      if (!Number.isFinite(mid) || Math.trunc(mid) < 1) return null;
      const ids = getIntArray(m, "person_ids");
      if (!ids.length) return null;
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          measure_id: Math.trunc(mid),
          person_ids: ids,
          unenroll: m.unenroll === true,
          ...credOv(slug),
        },
      };
    }
    case "certificates-export": {
      if (!connId.value) return null;
      const m = certExportForm.value;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
      if (!Number.isFinite(maxRows)) maxRows = 2000;
      maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
      const pidRaw = typeof m.person_id === "number" ? m.person_id : Number(m.person_id ?? 0);
      const personId = Number.isFinite(pidRaw) && Math.trunc(pidRaw) >= 1 ? Math.trunc(pidRaw) : null;
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          max_rows: maxRows,
          person_id: personId,
          ...credOv(slug),
        },
      };
    }
    case "person-groups-export": {
      if (!connId.value) return null;
      const m = pgExportForm.value;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
      if (!Number.isFinite(maxRows)) maxRows = 2000;
      maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
      return {
        slug,
        body: { sdo_connection_id: connId.value, max_rows: maxRows, ...credOv(slug) },
      };
    }
    case "measure-progress-export": {
      if (!connId.value) return null;
      const m = mpExportForm.value;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
      if (!Number.isFinite(maxRows)) maxRows = 2000;
      maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
      const midRaw = typeof m.measure_id === "number" ? m.measure_id : Number(m.measure_id ?? 0);
      const measureId = Number.isFinite(midRaw) && Math.trunc(midRaw) >= 1 ? Math.trunc(midRaw) : null;
      const asOf = String(m.as_of_date ?? "").trim();
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          measure_id: measureId,
          max_rows: maxRows,
          only_overdue: m.only_overdue === true,
          deadline_column: String(m.deadline_column ?? "").trim(),
          as_of_date: asOf.length ? asOf : null,
          ...credOv(slug),
        },
      };
    }
    case "roles-import-from-file": {
      if (!connId.value || !lastUploadedRolesImportFileId.value) return null;
      const m = rolesImportForm.value;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
      if (!Number.isFinite(maxRows)) maxRows = 2000;
      maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
      const dAdd = typeof m.default_role_add_id === "number" ? m.default_role_add_id : Number(m.default_role_add_id ?? 2327);
      const dRem = typeof m.default_role_remove_id === "number" ? m.default_role_remove_id : Number(m.default_role_remove_id ?? 28);
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          stored_file_id: lastUploadedRolesImportFileId.value,
          id_column: String(m.id_column ?? "").trim(),
          role_add_column: String(m.role_add_column ?? "").trim(),
          role_remove_column: String(m.role_remove_column ?? "").trim(),
          default_role_add_id: Number.isFinite(dAdd) ? Math.trunc(dAdd) : 2327,
          default_role_remove_id: Number.isFinite(dRem) ? Math.trunc(dRem) : 28,
          max_rows: maxRows,
          dry_run: false,
          ...credOv(slug),
        },
      };
    }
    case "report-fetch": {
      if (!connId.value) return null;
      const m = reportFetchForm.value;
      const tid = typeof m.report_template_id === "number" ? m.report_template_id : Number(m.report_template_id);
      if (!Number.isFinite(tid) || Math.trunc(tid) < 1) return null;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
      if (!Number.isFinite(maxRows)) maxRows = 2000;
      maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          report_template_id: Math.trunc(tid),
          max_rows: maxRows,
          ...credOv(slug),
        },
      };
    }
    case "persons-import-from-file": {
      if (!connId.value || !lastUploadedPersonsImportFileId.value) return null;
      const m = personsImportForm.value;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 2000);
      if (!Number.isFinite(maxRows)) maxRows = 2000;
      maxRows = Math.min(10000, Math.max(1, Math.trunc(maxRows)));
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          stored_file_id: lastUploadedPersonsImportFileId.value,
          id_column: String(m.id_column ?? "").trim(),
          max_rows: maxRows,
          dry_run: false,
          ...credOv(slug),
        },
      };
    }
    case "install-courses-folder": {
      const m = installFolderForm.value;
      const folder = String(m.content_folder ?? "").trim();
      const bundle = String(m.scorm_directory_bundle_id ?? "").trim();
      if (!connId.value) return null;
      const excelFn = String(m.excel_filename ?? "").trim() || "Шаблон для загрузки курсов.xlsx";
      if (!excelFn) return null;
      if (!folder && !isUuidString(bundle)) return null;
      const body: Record<string, unknown> = {
        sdo_connection_id: connId.value,
        excel_filename: excelFn,
        ...credOv(slug),
      };
      if (isUuidString(bundle)) body.scorm_directory_bundle_id = bundle;
      else body.content_folder = folder;
      return { slug, body };
    }
    case "install-courses-simple": {
      const assetsDir = String(installSimpleForm.value.course_assets_directory ?? "").trim();
      const hasZip = !!lastUploadedInstallSimpleZipId.value;
      if (!connId.value || !lastUploadedInstallSimpleExcelId.value || (!assetsDir && !hasZip)) return null;
      const m = installSimpleForm.value;
      const defField = "constructorfield0eb4c1dbafb94385ada1";
      const contentValidUntil = String(m.content_valid_until ?? "").trim();
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          excel_stored_file_id: lastUploadedInstallSimpleExcelId.value,
          ...(hasZip ? { course_assets_zip_stored_file_id: lastUploadedInstallSimpleZipId.value } : {}),
          course_assets_directory: assetsDir,
          report_template_content_group: intFromForm(m.report_template_content_group, 10416),
          report_template_measure_group: intFromForm(m.report_template_measure_group, 10414),
          constructor_date_field: String(m.constructor_date_field ?? "").trim() || defField,
          ...(contentValidUntil ? { content_valid_until: contentValidUntil } : {}),
          start_row: intFromForm(m.start_row, 2, 1),
          skip_if_measure_id: m.skip_if_measure_id !== false,
          ...credOv(slug),
        },
      };
    }
    case "install-courses-full": {
      if (!connId.value || !lastUploadedInstallFullExcelId.value || !lastUploadedInstallFullZipId.value) return null;
      const m = installFullForm.value;
      const defField = "constructorfield0eb4c1dbafb94385ada1";
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          excel_stored_file_id: lastUploadedInstallFullExcelId.value,
          course_assets_zip_stored_file_id: lastUploadedInstallFullZipId.value,
          standard_access_schema: m.standard_access_schema !== false,
          report_template_direction: intFromForm(m.report_template_direction, 11040),
          report_template_tag: intFromForm(m.report_template_tag, 10395),
          report_template_qua: intFromForm(m.report_template_qua, 11435),
          report_template_after_approval: intFromForm(m.report_template_after_approval, 11201),
          rubricator_id: String(m.rubricator_id ?? "1492").trim() || "1492",
          notification_choosing_id: String(m.notification_choosing_id ?? "4508").trim() || "4508",
          survey_id: String(m.survey_id ?? "3435").trim() || "3435",
          certificate_choosing_id: String(m.certificate_choosing_id ?? "654").trim() || "654",
          probation_measure_group_id: intFromForm(m.probation_measure_group_id, 44619),
          kdk_base_url: String(m.kdk_base_url ?? "https://kdk.rzd").trim() || "https://kdk.rzd",
          upload_scorm_filename_alias: String(m.upload_scorm_filename_alias ?? "ДКРЭ.zip").trim() || "ДКРЭ.zip",
          constructor_date_field: String(m.constructor_date_field ?? "").trim() || defField,
          start_row: intFromForm(m.start_row, 21, 1),
          ...credOv(slug),
        },
      };
    }
    case "upload-courses-browser": {
      if (!connId.value || !lastUploadedUploadBrowserExcelId.value) return null;
      const m = uploadBrowserForm.value;
      const scormDir = String(m.scorm_files_directory ?? "").trim();
      const localFiles = uploadBrowserPackageFiles.value;
      if (localFiles.length > 0) return null;
      if (!scormDir) return null;
      let contentUrl = String(m.content_root_url ?? "").trim();
      if (contentUrl.length < 9 && scenario.value?.parameters_schema) {
        const def = (scenario.value.parameters_schema as ParametersSchema).properties?.content_root_url?.default;
        if (typeof def === "string" && def.trim().length > 8) contentUrl = def.trim();
      }
      if (contentUrl.length < 9) return null;
      let maxRows = typeof m.max_rows === "number" ? m.max_rows : Number(m.max_rows ?? 100);
      if (!Number.isFinite(maxRows)) maxRows = 100;
      maxRows = Math.min(500, Math.max(1, Math.trunc(maxRows)));
      const excelLayout = (() => {
        const x = String(m.excel_layout ?? "install_simple").trim();
        if (x === "interface_rpa" || x === "install_simple_by_filename") return x;
        return "install_simple";
      })();
      return {
        slug,
        body: {
          sdo_connection_id: connId.value,
          excel_stored_file_id: lastUploadedUploadBrowserExcelId.value,
          content_root_url: contentUrl,
          start_row: intFromForm(m.start_row, 2, 1),
          max_rows: maxRows,
          excel_layout: excelLayout,
          excel_sheet_name: String(m.excel_sheet_name ?? "").trim(),
          scorm_files_directory: scormDir,
          ...credOv(slug),
        },
      };
    }
    default:
      return buildDynamicScenarioBody();
  }
}

const canSubmitToOrchestrator = computed(() => buildOrchestratorScenarioBody() !== null);

async function runDynamicScenario() {
  const pack = buildDynamicScenarioBody();
  if (!pack) return;
  await runStreaming(
    pack.slug,
    pack.body,
    (r) => {
      const ok = r.ok;
      const msg = typeof r.message === "string" ? r.message : "Сценарий выполнен.";
      if (ok === false) return { text: msg, color: "warning" };
      return { text: msg, color: "success" };
    },
  );
}

/** Фоновый запуск через оркестратор (без SSE на странице сценария). */
async function submitToOrchestrator() {
  const pack = buildOrchestratorScenarioBody();
  if (!pack) return;
  const em = pack.body.execution_mode;
  const execution_mode =
    em === "headless" || em === "headed" || em === "auto" ? em : "auto";
  try {
    const res = await apiFetch<{ ticket_id: string; celery_task_id: string }>("/api/orchestrator/submit", {
      method: "POST",
      json: {
        scenario_slug: pack.slug,
        params: pack.body,
        execution_mode,
        priority: 5,
      },
    });
    snack.value = {
      open: true,
      text: `Задача в очереди оркестратора (ticket: ${res.ticket_id})`,
      color: "success",
    };
    addNotification({
      kind: "scenario",
      severity: "success",
      title: "Фоновый запуск",
      message: `ticket_id: ${res.ticket_id}`,
      to: "/orchestrator",
    });
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Ошибка";
    snack.value = { open: true, text: msg, color: "error" };
    addNotification({
      kind: "scenario",
      severity: "error",
      title: "Ошибка оркестратора",
      message: msg,
      to: "/orchestrator",
    });
  }
}

function patchDynamicServerPath(raw: string) {
  const sc = scenario.value;
  if (!sc?.slug) return;
  const slug = sc.slug;
  const v = String(raw ?? "");
  const cur = { ...formFor(slug) };
  setForm(slug, {
    ...cur,
    content_folder: v,
    scorm_directory_bundle_id: v.trim() ? "" : String(cur.scorm_directory_bundle_id ?? ""),
  });
  if (v.trim()) {
    dynamicBundleSummary.value = "";
    dynamicExcelPaths.value = [];
  }
}

async function onDynamicPackagesFolderChange(ev: Event) {
  const sc = scenario.value;
  if (!sc?.slug) return;
  const slug = sc.slug;
  const el = ev.target as HTMLInputElement;
  const list = el.files;
  dynamicBundleSummary.value = "";
  dynamicExcelPaths.value = [];
  if (!list?.length) {
    el.value = "";
    return;
  }
  const fd = new FormData();
  for (const f of list) {
    const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath?.trim() || f.name;
    fd.append("files", f, rel);
  }
  try {
    dynamicBundleSummary.value = "Загрузка папки на сервер API: 0%";
    const row = await apiUploadWithProgress<{ id: string; file_count: number }>(
      "/api/files/upload-directory",
      fd,
      (loaded, total) => {
        if (total > 0) {
          const pct = Math.round((loaded / total) * 100);
          dynamicBundleSummary.value = `Загрузка папки на сервер API: ${pct}%`;
        }
      },
    );
    dynamicBundleSummary.value = `На сервере API: ${row.file_count} файлов`;
    const xf = await apiFetch<{ paths: string[] }>(
      `/api/files/directory-bundles/${encodeURIComponent(row.id)}/excel-files`,
    );
    dynamicExcelPaths.value = xf.paths;
    const cur = { ...formFor(slug) };
    setForm(slug, {
      ...cur,
      content_folder: "",
      scorm_directory_bundle_id: row.id,
      excel_filename: xf.paths[0] ?? String(cur.excel_filename ?? ""),
    });
    snack.value = {
      open: true,
      text:
        xf.paths.length === 0
          ? "Папка загружена, Excel (.xlsx) в ней не найден — укажите имя файла вручную."
          : "Папка загружена на API. Выберите Excel из списка.",
      color: xf.paths.length === 0 ? "warning" : "success",
    };
  } catch (e) {
    snack.value = {
      open: true,
      text: e instanceof Error ? e.message : "Ошибка загрузки папки",
      color: "error",
    };
  }
  el.value = "";
}

function logout() {
  uploadBrowserAbort?.abort();
  activeAbort?.abort();
  authLogout();
}

  const scenarioSyncBusy = computed(() => runningSlug.value !== null);

  watch(
    slugRef,
    () => {
      void loadScenario();
    },
    { immediate: true },
  );

  watch(
    [connId, slugRef],
    async ([id, slug]) => {
      if (!id || !slug) return;
      const sdoUsage = scenario.value?.sdo_usage;
      if (sdoUsage !== "required") return;
      try {
        const s = await apiFetch<{
          appid: string;
          secretkey: string;
          web_login: string;
          web_password: string;
        }>(`/api/sdo-connections/${encodeURIComponent(id)}/secrets-for-scenario`);
        const cur = { ...formFor(slug) };
        setForm(slug, {
          ...cur,
          appid_override: s.appid,
          secretkey_override: s.secretkey,
          web_login_override: s.web_login,
          web_password_override: s.web_password,
        });
      } catch {
        /* подключение недоступно или нет прав */
      }
    },
  );

  onBeforeUnmount(() => {
    void revokeAndAbort();
  });

  return reactive({
    scenario,
    loading,
    err,
    connections,
    connId,
    formFor,
    setForm,
    runningSlug,
    scenarioSyncBusy,
    lastUploadedDeleteFileId,
    lastUploadedContentFileId,
    lastUploadedPersonsImportFileId,
    lastUploadedRolesImportFileId,
    lastUploadedInstallSimpleExcelId,
    lastUploadedInstallSimpleZipId,
    lastUploadedInstallFullExcelId,
    lastUploadedInstallFullZipId,
    lastUploadedUploadBrowserExcelId,
    progressPct,
    progressMsg,
    snack,
    enrollForm,
    ucpkForm,
    installFolderForm,
    uploadBrowserForm,
    uploadBrowserFolderSummary,
    installFolderBundleSummary,
    installFolderExcelPaths,
    scenarioLastRunResult,
    dynamicBundleSummary,
    dynamicExcelPaths,
    patchInstallFolderServerPath,
    onInstallFolderPackagesFolderChange,
    patchDynamicServerPath,
    onDynamicPackagesFolderChange,
    patchUploadBrowserForm,
    onUploadBrowserPackagesFolder,
    canRunDelete,
    canRunSet,
    canRunGroups,
    canRunUcpk,
    canRunArhan,
    canRunExtend,
    canRunAnalyze,
    canRunRdPw,
    canRunArchive,
    canRunRobin,
    canRunEnroll,
    canRunReportFetch,
    canRunPersonsImport,
    canRunCertExport,
    canRunPgExport,
    canRunMpExport,
    canRunRolesImport,
    canRunInstallSimple,
    canRunInstallFolder,
    canRunInstallFull,
    canRunUploadBrowser,
    canRunDynamic,
    canSubmitToOrchestrator,
    onFileDelete,
    onFileContent,
    onFileLoginLog,
    onFileUcpkReestr,
    onFilePersonsImport,
    onFileRolesImport,
    onFileInstallSimpleExcel,
    onFileInstallSimpleZip,
    onFileInstallFullExcel,
    onFileInstallFullZip,
    onFileUploadBrowserExcel,
    extractDeleteIds,
    extractContentIds,
    runDelete,
    runSetContent,
    runUserGroups,
    runUcpk,
    runArhan,
    runExtendMeasure,
    runAnalyzeLoginExport,
    runArchiveFromReport,
    runRpaRobin,
    runChangeRdPw,
    runMeasureEnroll,
    runCertExport,
    runPgExport,
    runMpExport,
    runRolesImport,
    runReportFetch,
    runPersonsImport,
    runInstallCoursesSimple,
    runInstallCoursesFolder,
    cancelRunningScenario,
    runInstallCoursesFull,
    runUploadCoursesBrowser,
    runDynamicScenario,
    buildDynamicScenarioBody,
    buildOrchestratorScenarioBody,
    submitToOrchestrator,
    logout,
  });
}
