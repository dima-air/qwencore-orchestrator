<template>
  <v-menu location="bottom end" :close-on-content-click="false">
    <template #activator="{ props }">
      <v-btn
        v-bind="props"
        class="slms-notify-btn"
        icon
        variant="text"
        aria-label="Уведомления"
      >
        <v-badge
          :model-value="unreadCount > 0"
          :content="badgeText"
          color="error"
          floating
          location="top end"
          :offset-x="-4"
          :offset-y="4"
        >
          <v-icon icon="mdi-bell-outline" />
        </v-badge>
      </v-btn>
    </template>

    <v-card width="420" max-height="70vh" class="d-flex flex-column">
      <v-card-title class="d-flex align-center justify-space-between">
        <span>Уведомления</span>
        <v-chip size="x-small" variant="tonal">{{ unreadCount }}</v-chip>
      </v-card-title>
      <v-divider />
      <v-card-text class="pa-0 flex-grow-1 overflow-y-auto">
        <div class="pa-3 pb-2 d-flex ga-2 flex-wrap">
          <v-btn size="small" variant="tonal" color="error" @click="applyErrorsPreset">
            Только ошибки
          </v-btn>
          <v-btn size="small" variant="tonal" color="warning" @click="applySlaPreset">
            SLA очереди
          </v-btn>
          <v-btn size="small" variant="text" @click="resetPreset">Сброс</v-btn>
        </div>
        <div class="px-3 pb-2 d-flex ga-2 flex-wrap">
          <v-btn-toggle v-model="scopeFilter" density="compact" divided mandatory>
            <v-btn value="all" size="small">Все</v-btn>
            <v-btn value="unread" size="small">Непрочитанные</v-btn>
          </v-btn-toggle>
          <v-btn-toggle v-model="kindFilter" density="compact" divided mandatory>
            <v-btn value="all" size="small">Все типы</v-btn>
            <v-btn value="scenario" size="small">Сценарии</v-btn>
            <v-btn value="orchestrator" size="small">Оркестратор</v-btn>
          </v-btn-toggle>
          <v-select
            v-model="severityFilter"
            :items="severityItems"
            item-title="title"
            item-value="value"
            label="Уровень"
            density="compact"
            variant="outlined"
            hide-details
            style="min-width: 170px; max-width: 190px"
          />
        </div>
        <v-list v-if="filteredNotifications.length" density="compact" class="py-0">
          <v-list-item
            v-for="n in filteredNotifications"
            :key="n.id"
            :class="{ 'slms-notification--unread': !n.read }"
            class="py-2"
            @click="openNotification(n.id, n.to)"
          >
            <template #prepend>
              <v-icon :icon="iconFor(n.severity)" :color="colorFor(n.severity)" size="small" />
            </template>
            <v-list-item-title class="text-body-2 font-weight-medium">
              {{ n.title }}
            </v-list-item-title>
            <v-list-item-subtitle>
              <div v-if="n.message">{{ n.message }}</div>
              <div class="text-caption mt-1">{{ formatDate(n.createdAt) }}</div>
            </v-list-item-subtitle>
            <template #append>
              <v-btn
                icon="mdi-close"
                size="x-small"
                variant="text"
                aria-label="Удалить уведомление"
                @click.stop="removeNotification(n.id)"
              />
            </template>
          </v-list-item>
        </v-list>
        <p v-else class="text-caption text-medium-emphasis pa-4">
          {{ emptyText }}
        </p>
      </v-card-text>
      <v-divider />
      <v-card-actions class="justify-end">
        <v-btn size="small" variant="text" @click="markAllRead">Отметить прочитанными</v-btn>
        <v-btn size="small" variant="text" color="error" @click="clearAll">Очистить</v-btn>
      </v-card-actions>
    </v-card>
  </v-menu>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { type NotificationSeverity, useNotifications } from "@/composables/useNotifications";
import {
  loadNotificationCenterPrefs,
  saveNotificationCenterPrefs,
} from "@/utils/notificationCenterPrefs";

const router = useRouter();
const {
  notifications,
  notificationsLoading,
  unreadCount,
  setServerQuery,
  markRead,
  markAllRead,
  clearAll,
  removeNotification,
} = useNotifications();

const prefs = loadNotificationCenterPrefs();
const scopeFilter = ref<"all" | "unread">(prefs?.scopeFilter ?? "all");
const kindFilter = ref<"all" | "scenario" | "orchestrator">(prefs?.kindFilter ?? "all");
const severityFilter = ref<"all" | NotificationSeverity>(prefs?.severityFilter ?? "all");
const slaOverdueOnly = ref(prefs?.slaOverdueOnly ?? false);

const severityItems: { title: string; value: "all" | NotificationSeverity }[] = [
  { title: "Любой уровень", value: "all" },
  { title: "Информация", value: "info" },
  { title: "Успех", value: "success" },
  { title: "Предупреждение", value: "warning" },
  { title: "Ошибка", value: "error" },
];

const badgeText = computed(() => {
  const n = unreadCount.value;
  if (n <= 0) return "";
  if (n > 99) return "99+";
  return String(n);
});

function colorFor(severity: NotificationSeverity): string {
  if (severity === "error") return "error";
  if (severity === "warning") return "warning";
  if (severity === "success") return "success";
  return "info";
}

function iconFor(severity: NotificationSeverity): string {
  if (severity === "error") return "mdi-alert-circle-outline";
  if (severity === "warning") return "mdi-alert-outline";
  if (severity === "success") return "mdi-check-circle-outline";
  return "mdi-information-outline";
}

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("ru-RU", { hour12: false });
}

const filteredNotifications = computed(() =>
  notifications.value.filter((n) => {
    if (scopeFilter.value === "unread" && n.read) return false;
    if (kindFilter.value !== "all" && n.kind !== kindFilter.value) return false;
    if (severityFilter.value !== "all" && n.severity !== severityFilter.value) return false;
    return true;
  }),
);

const emptyText = computed(() => {
  if (notificationsLoading.value) return "Загрузка уведомлений...";
  if (!notifications.value.length) return "Пока нет уведомлений.";
  return "Нет уведомлений по текущему фильтру.";
});

watch(
  [scopeFilter, kindFilter, severityFilter, slaOverdueOnly],
  ([scope, kind, severity, sla]) => {
    setServerQuery({
      unreadOnly: scope === "unread",
      kind: kind === "all" ? undefined : kind,
      severity: severity === "all" ? undefined : severity,
      slaOverdueOnly: Boolean(sla),
      limit: 50,
    });
    saveNotificationCenterPrefs({
      scopeFilter: scope,
      kindFilter: kind,
      severityFilter: severity,
      slaOverdueOnly: Boolean(sla),
    });
  },
  { immediate: true },
);

function applyErrorsPreset() {
  scopeFilter.value = "unread";
  kindFilter.value = "all";
  severityFilter.value = "error";
  slaOverdueOnly.value = false;
}

function applySlaPreset() {
  scopeFilter.value = "unread";
  kindFilter.value = "orchestrator";
  severityFilter.value = "warning";
  slaOverdueOnly.value = true;
}

function resetPreset() {
  scopeFilter.value = "all";
  kindFilter.value = "all";
  severityFilter.value = "all";
  slaOverdueOnly.value = false;
}

async function openNotification(id: string, to?: string) {
  await markRead(id);
  if (to) void router.push(to);
}
</script>

<style scoped>
/* v-btn по умолчанию режет overflow — плавающий бейдж обрезался у края экрана */
.slms-notify-btn {
  overflow: visible !important;
}

.slms-notification--unread {
  background: color-mix(in srgb, var(--slms-color-primary, #2563eb) 8%, transparent);
}
</style>
