import { computed, ref } from "vue";

import { apiFetch } from "@/api/client";
import { loadNotificationCenterPrefs } from "@/utils/notificationCenterPrefs";

export type NotificationSeverity = "info" | "success" | "warning" | "error";
export type NotificationKind = "scenario" | "orchestrator" | "system";

export type NotificationItem = {
  id: string;
  kind: NotificationKind;
  severity: NotificationSeverity;
  title: string;
  message?: string;
  createdAt: string;
  read: boolean;
  to?: string;
};

type NotificationPayload = Omit<NotificationItem, "id" | "createdAt" | "read">;

type ServerNotificationItem = {
  id: string;
  kind: NotificationKind;
  severity: NotificationSeverity;
  title: string;
  message?: string;
  created_at: string;
  read?: boolean;
  to?: string;
};

type ServerNotificationListResponse = {
  items: ServerNotificationItem[];
  total: number;
};

type NotificationQuery = {
  kind?: "scenario" | "orchestrator";
  severity?: NotificationSeverity;
  unreadOnly: boolean;
  slaOverdueOnly: boolean;
  limit: number;
};

const LOCAL_READ_STORAGE_KEY = "smartlms_notifications_local_read_v1";
const LOCAL_ITEMS_STORAGE_KEY = "smartlms_notifications_local_v1";
const MAX_NOTIFICATIONS = 100;
const POLL_MS = 15000;

function initialServerQueryFromPrefs(): NotificationQuery {
  const p = loadNotificationCenterPrefs();
  const scope = p?.scopeFilter ?? "all";
  const kind = p?.kindFilter ?? "all";
  const severity = p?.severityFilter ?? "all";
  const sla = p?.slaOverdueOnly ?? false;
  return {
    unreadOnly: scope === "unread",
    kind: kind === "all" ? undefined : kind,
    severity: severity === "all" ? undefined : severity,
    slaOverdueOnly: sla,
    limit: 50,
  };
}

const serverItems = ref<NotificationItem[]>([]);
const localItems = ref<NotificationItem[]>([]);
const localReadState = ref<Record<string, boolean>>(loadLocalReadState());
const loading = ref(false);
const started = ref(false);
const serverQuery = ref<NotificationQuery>(initialServerQueryFromPrefs());

let pollTimer: ReturnType<typeof setInterval> | null = null;

function loadLocalReadState(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(LOCAL_READ_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, boolean>;
    if (!parsed || typeof parsed !== "object") return {};
    return parsed;
  } catch {
    return {};
  }
}

function persistLocalReadState() {
  try {
    localStorage.setItem(LOCAL_READ_STORAGE_KEY, JSON.stringify(localReadState.value));
  } catch {
    /* ignore */
  }
}

function applyLocalReadState(item: NotificationItem): NotificationItem {
  const isRead = localReadState.value[item.id] === true;
  if (item.read === isRead) return item;
  return { ...item, read: isRead };
}

function persistLocalItems() {
  try {
    const payload = localItems.value.slice(0, MAX_NOTIFICATIONS);
    localStorage.setItem(LOCAL_ITEMS_STORAGE_KEY, JSON.stringify(payload));
  } catch {
    /* ignore */
  }
}

function loadLocalItems(): NotificationItem[] {
  try {
    const raw = localStorage.getItem(LOCAL_ITEMS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as NotificationItem[];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((n) => n && typeof n.id === "string").slice(0, MAX_NOTIFICATIONS);
  } catch {
    return [];
  }
}

function uid(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

localItems.value = loadLocalItems().map(applyLocalReadState);

function addNotification(payload: NotificationPayload): NotificationItem {
  const id = `local:${uid()}`;
  const item: NotificationItem = {
    id,
    createdAt: new Date().toISOString(),
    read: localReadState.value[id] === true,
    ...payload,
  };
  localItems.value = [item, ...localItems.value].slice(0, MAX_NOTIFICATIONS);
  persistLocalItems();
  return item;
}

function setLocalRead(id: string, value: boolean): void {
  localReadState.value = { ...localReadState.value, [id]: value };
  persistLocalReadState();
}

async function markRead(id: string): Promise<void> {
  if (id.startsWith("local:")) {
    setLocalRead(id, true);
    localItems.value = localItems.value.map((n) => (n.id === id ? { ...n, read: true } : n));
    persistLocalItems();
    return;
  }
  serverItems.value = serverItems.value.map((n) => (n.id === id ? { ...n, read: true } : n));
  try {
    await apiFetch("/api/notifications/" + encodeURIComponent(id) + "/read", { method: "POST" });
  } catch {
    // keep optimistic UI state
  }
}

async function markAllRead(): Promise<void> {
  for (const n of localItems.value) {
    localReadState.value[n.id] = true;
  }
  persistLocalReadState();
  localItems.value = localItems.value.map((n) => ({ ...n, read: true }));
  serverItems.value = serverItems.value.map((n) => ({ ...n, read: true }));
  persistLocalItems();
  try {
    await apiFetch("/api/notifications/read-all", { method: "POST" });
  } catch {
    // keep optimistic UI state
  }
}

function clearAll(): void {
  localItems.value = [];
  persistLocalItems();
}

async function removeNotification(id: string): Promise<void> {
  if (id.startsWith("local:")) {
    setLocalRead(id, true);
    localItems.value = localItems.value.filter((n) => n.id !== id);
    persistLocalItems();
    return;
  }
  serverItems.value = serverItems.value.map((n) => (n.id === id ? { ...n, read: true } : n));
  try {
    await apiFetch("/api/notifications/" + encodeURIComponent(id) + "/read", { method: "POST" });
  } catch {
    // keep optimistic UI state
  }
}

function mergeById(list: NotificationItem[]): NotificationItem[] {
  const seen = new Set<string>();
  const out: NotificationItem[] = [];
  for (const item of list) {
    if (seen.has(item.id)) continue;
    seen.add(item.id);
    out.push(item);
    if (out.length >= MAX_NOTIFICATIONS) break;
  }
  return out;
}

const notifications = computed(() => {
  const merged = mergeById(
    [...localItems.value, ...serverItems.value]
      .map((n) => (n.id.startsWith("local:") ? applyLocalReadState(n) : n))
      .sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt)),
  );
  return merged;
});

const unreadCount = computed(() => notifications.value.filter((n) => !n.read).length);
const unreadScenarioCount = computed(() =>
  notifications.value.filter((n) => !n.read && (n.kind === "scenario" || n.kind === "orchestrator")).length,
);

function buildNotificationsQueryPath(): string {
  const p = new URLSearchParams();
  p.set("limit", String(serverQuery.value.limit));
  if (serverQuery.value.kind) p.set("kind", serverQuery.value.kind);
  if (serverQuery.value.severity) p.set("severity", serverQuery.value.severity);
  if (serverQuery.value.unreadOnly) p.set("unread_only", "true");
  if (serverQuery.value.slaOverdueOnly) p.set("sla_overdue_only", "true");
  return `/api/notifications?${p.toString()}`;
}

async function fetchServerNotifications(overrides?: Partial<NotificationQuery>): Promise<void> {
  if (overrides) {
    serverQuery.value = { ...serverQuery.value, ...overrides };
  }
  loading.value = true;
  try {
    const data = await apiFetch<ServerNotificationListResponse>(buildNotificationsQueryPath());
    serverItems.value = data.items.map((n) => ({
      id: n.id,
      kind: n.kind,
      severity: n.severity,
      title: n.title,
      message: n.message,
      createdAt: n.created_at,
      read: Boolean(n.read),
      to: n.to,
    }));
  } catch {
    /* fallback to local-only mode */
  } finally {
    loading.value = false;
  }
}

function startNotificationsPolling(): void {
  if (started.value) return;
  started.value = true;
  void fetchServerNotifications();
  pollTimer = setInterval(() => {
    void fetchServerNotifications();
  }, POLL_MS);
}

function stopNotificationsPolling(): void {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
  started.value = false;
}

function setServerQuery(overrides: Partial<NotificationQuery>): void {
  void fetchServerNotifications(overrides);
}

export function useNotifications() {
  return {
    notifications,
    notificationsLoading: loading,
    unreadCount,
    unreadScenarioCount,
    addNotification,
    fetchServerNotifications,
    serverQuery,
    setServerQuery,
    startNotificationsPolling,
    stopNotificationsPolling,
    markRead,
    markAllRead,
    clearAll,
    removeNotification,
  };
}
