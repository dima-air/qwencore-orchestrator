/**
 * @file scoFormat.ts
 * @description Форматирование дат/подписей для модуля СЦО (дашборд).
 * @dependencies —
 * @created 2026-04-07
 */

/** ISO YYYY-MM-DD → ДД.ММ.ГГГГ */
export function formatWeekLabelFromIso(isoDate: string): string {
  const s = isoDate.trim();
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
  if (!m) return s;
  const [, y, mo, d] = m;
  return `${d}.${mo}.${y}`;
}

/** Подпись оси тренда: label с бэка или дата понедельника в ДД.ММ.ГГГГ */
export function scoTrendAxisLabel(label: string | undefined, startDateIso: string | undefined): string {
  const l = label?.trim();
  if (l && /^\d{1,2}\.\d{1,2}\.\d{4}$/.test(l)) return l;
  if (startDateIso) {
    const f = formatWeekLabelFromIso(startDateIso);
    if (f && /^\d{1,2}\.\d{1,2}\.\d{4}$/.test(f)) return f;
  }
  if (l) return l.length > 24 ? `${l.slice(0, 24)}…` : l;
  return "—";
}
