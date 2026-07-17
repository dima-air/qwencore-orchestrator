/**
 * @file useScoWeekPeriods.ts
 * @description Выбор периода для дашборда СЦО (неделя / месяц / квартал / год).
 * @dependencies vue, @/api/sco
 * @created 2026-03-30
 */

import { inject, ref, watch } from "vue";

import { scoGetPeriods, type ScoPeriodGranularity, type ScoPeriodItem } from "@/api/sco";
import { scoShellPeriodPrefsKey } from "@/composables/scoShellPeriodPrefs";

export function useScoWeekPeriods(options?: { onlyWithData?: boolean }) {
  const shellPrefs = inject(scoShellPeriodPrefsKey, null);
  /** Общий ref из ScoShellView + sessionStorage, иначе локальный (как `onlyWithData` в options). */
  const includePeriodsWithoutData =
    shellPrefs?.includePeriodsWithoutData ?? ref(!(options?.onlyWithData ?? true));
  const granularity = shellPrefs?.granularity ?? ref<ScoPeriodGranularity>("week");
  const periodsLoading = ref(false);
  const periodItems = ref<ScoPeriodItem[]>([]);
  const periodId = ref<string | null>(null);
  const periodsErr = ref("");

  async function loadPeriods() {
    periodsLoading.value = true;
    periodsErr.value = "";
    try {
      const r = await scoGetPeriods(granularity.value);
      let list = r.periods;
      if (!includePeriodsWithoutData.value) {
        list = list.filter((p) => p.has_data);
      }
      periodItems.value = list;

      const cur = periodId.value;
      if (cur && !list.some((p) => p.id === cur)) {
        periodId.value = list.length ? list[0]!.id : null;
      } else if (!cur && list.length) {
        periodId.value = list[0]!.id;
      } else if (!list.length) {
        periodId.value = null;
      }
    } catch (e) {
      periodsErr.value = e instanceof Error ? e.message : "Ошибка загрузки периодов";
    } finally {
      periodsLoading.value = false;
    }
  }

  watch(includePeriodsWithoutData, () => {
    void loadPeriods();
  });

  watch(granularity, () => {
    void loadPeriods();
  });

  return {
    periodsLoading,
    periodItems,
    periodId,
    periodsErr,
    includePeriodsWithoutData,
    granularity,
    loadPeriods,
  };
}
