/**
 * @file scoShellPeriodPrefs.ts
 * @description Общие настройки периодов СЦО для дочерних экранов (provide/inject из ScoShellView).
 * @dependencies vue
 * @created 2026-03-25
 */

import type { InjectionKey, Ref } from "vue";

import type { ScoPeriodGranularity } from "@/api/sco";

export type ScoShellPeriodPrefs = {
  includePeriodsWithoutData: Ref<boolean>;
  granularity: Ref<ScoPeriodGranularity>;
};

export const scoShellPeriodPrefsKey: InjectionKey<ScoShellPeriodPrefs> = Symbol("scoShellPeriodPrefs");

const STORAGE_KEY = "slms-sco-include-empty-periods";
const GRANULARITY_KEY = "slms-sco-granularity";

const VALID_GRANULARITIES: ScoPeriodGranularity[] = ["week", "month", "quarter", "year"];

export function readIncludeEmptyPeriodsFromStorage(): boolean {
  if (typeof sessionStorage === "undefined") {
    return false;
  }
  try {
    return sessionStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function writeIncludeEmptyPeriodsToStorage(value: boolean): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, value ? "1" : "0");
  } catch {
    /* private mode / quota */
  }
}

export function readGranularityFromStorage(): ScoPeriodGranularity {
  if (typeof sessionStorage === "undefined") {
    return "week";
  }
  try {
    const v = sessionStorage.getItem(GRANULARITY_KEY);
    if (v && (VALID_GRANULARITIES as string[]).includes(v)) {
      return v as ScoPeriodGranularity;
    }
  } catch {
    /* ignore */
  }
  return "week";
}

export function writeGranularityToStorage(value: ScoPeriodGranularity): void {
  try {
    sessionStorage.setItem(GRANULARITY_KEY, value);
  } catch {
    /* ignore */
  }
}
