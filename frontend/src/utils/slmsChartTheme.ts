/**
 * @file slmsChartTheme.ts
 * @description Чтение токенов из :root для ApexCharts (модуль СЦО и др.).
 * @dependencies —
 * @created 2026-03-25
 */

export type SlmsChartTheme = {
  primary: string;
  secondary: string;
  success: string;
  warning: string;
  error: string;
  /** Стек шрифтов для chart.fontFamily */
  fontFamily: string;
};

const FALLBACK: SlmsChartTheme = {
  primary: "#2563eb",
  secondary: "#64748b",
  success: "#16a34a",
  warning: "#ca8a04",
  error: "#dc2626",
  fontFamily: '"Noto Sans", ui-sans-serif, system-ui, sans-serif',
};

/** Значения цвета/шрифта из CSS-переменных SmartLMS (SSR → fallback). */
export function getSlmsChartTheme(): SlmsChartTheme {
  if (typeof document === "undefined") {
    return FALLBACK;
  }
  const s = getComputedStyle(document.documentElement);
  const primary = s.getPropertyValue("--slms-chart-primary").trim() || FALLBACK.primary;
  const secondary = s.getPropertyValue("--slms-chart-secondary").trim() || FALLBACK.secondary;
  const success = s.getPropertyValue("--slms-color-success").trim() || FALLBACK.success;
  const warning = s.getPropertyValue("--slms-color-warning").trim() || FALLBACK.warning;
  const error = s.getPropertyValue("--slms-color-error").trim() || FALLBACK.error;
  const fontFamily = s.getPropertyValue("--slms-font-body").trim() || FALLBACK.fontFamily;
  return { primary, secondary, success, warning, error, fontFamily };
}
