/**
 * Предпочтение варианта ProgressLoader (сетка / РЖД) — для демо и сценариев.
 */
const STORAGE_KEY = "slms.progressLoaderVariant";

export type ProgressLoaderVariant = "grid" | "rzd-wheel" | "rzd-gears";

const ALLOWED: ReadonlySet<string> = new Set(["grid", "rzd-wheel", "rzd-gears"]);

export function getProgressLoaderVariant(): ProgressLoaderVariant {
  try {
    const v = sessionStorage.getItem(STORAGE_KEY);
    if (v && ALLOWED.has(v)) return v as ProgressLoaderVariant;
  } catch {
    /* ignore */
  }
  return "grid";
}

export function setProgressLoaderVariant(v: ProgressLoaderVariant): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, v);
  } catch {
    /* ignore */
  }
}

export { STORAGE_KEY as PROGRESS_LOADER_VARIANT_STORAGE_KEY };
