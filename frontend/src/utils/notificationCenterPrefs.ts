/**
 * @file notificationCenterPrefs.ts
 * @description Сохранение фильтров центра уведомлений (localStorage).
 * @dependencies —
 * @created 2026-04-10
 */

export const NOTIFICATION_CENTER_PREFS_KEY = "smartlms_notification_center_prefs_v1";

export type NotificationCenterPrefs = {
  scopeFilter: "all" | "unread";
  kindFilter: "all" | "scenario" | "orchestrator";
  severityFilter: "all" | "info" | "success" | "warning" | "error";
  slaOverdueOnly: boolean;
};

export function loadNotificationCenterPrefs(): Partial<NotificationCenterPrefs> | null {
  try {
    const raw = localStorage.getItem(NOTIFICATION_CENTER_PREFS_KEY);
    if (!raw) return null;
    const j = JSON.parse(raw) as Record<string, unknown>;
    const out: Partial<NotificationCenterPrefs> = {};
    if (j.scopeFilter === "all" || j.scopeFilter === "unread") out.scopeFilter = j.scopeFilter;
    if (j.kindFilter === "all" || j.kindFilter === "scenario" || j.kindFilter === "orchestrator") {
      out.kindFilter = j.kindFilter;
    }
    if (
      j.severityFilter === "all" ||
      j.severityFilter === "info" ||
      j.severityFilter === "success" ||
      j.severityFilter === "warning" ||
      j.severityFilter === "error"
    ) {
      out.severityFilter = j.severityFilter;
    }
    if (typeof j.slaOverdueOnly === "boolean") out.slaOverdueOnly = j.slaOverdueOnly;
    return Object.keys(out).length ? out : null;
  } catch {
    return null;
  }
}

export function saveNotificationCenterPrefs(p: NotificationCenterPrefs): void {
  try {
    localStorage.setItem(NOTIFICATION_CENTER_PREFS_KEY, JSON.stringify(p));
  } catch {
    /* ignore */
  }
}
