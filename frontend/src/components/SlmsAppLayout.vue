<template>
  <v-layout class="fill-height">
    <a href="#slms-main" class="slms-skip-link">К основному содержимому</a>
    <v-navigation-drawer
      v-model="drawerOpen"
      :permanent="!mobile"
      :temporary="mobile"
      width="228"
      class="slms-nav-drawer d-flex flex-column border-e-0"
      tag="nav"
      aria-label="Разделы приложения"
    >
      <div class="slms-drawer-header border-b-thin pa-3">
        <SlmsPortalBrand to="/" :title="appName" :subtitle="appSubtitle" variant="sidebar" />
      </div>

      <div class="flex-grow-1 overflow-y-auto pa-1">
        <div v-for="group in visibleGroups" :key="group.id" class="mb-1">
          <button
            type="button"
            class="slms-nav-group-btn"
            :aria-expanded="isGroupOpen(group)"
            @click="toggleGroup(group.id)"
          >
            <span class="text-uppercase text-caption font-weight-medium">{{ group.label }}</span>
            <v-icon size="small" class="slms-nav-chevron" :class="{ 'slms-nav-chevron--open': isGroupOpen(group) }">
              mdi-chevron-down
            </v-icon>
          </button>
          <v-expand-transition>
            <v-list v-show="isGroupOpen(group)" density="compact" nav class="bg-transparent pa-0 mt-0">
              <v-list-item
                v-for="item in group.items"
                :key="String(item.routeName)"
                :to="item.to"
                rounded="md"
                min-height="36"
                :active="isNavLeafActive(item, route)"
                class="slms-nav-item text-body-2 mb-0"
                @click="onNavClick"
              >
                <template #prepend>
                  <v-icon :icon="item.icon" size="small" class="mr-2" />
                </template>
                <v-list-item-title>{{ item.title }}</v-list-item-title>
                <template #append>
                  <v-chip
                    v-if="item.routeName === 'scenario-runs' && unreadScenarioCount > 0"
                    size="x-small"
                    color="error"
                    variant="flat"
                  >
                    {{ unreadScenarioBadgeText }}
                  </v-chip>
                </template>
              </v-list-item>
            </v-list>
          </v-expand-transition>
        </div>
      </div>

      <v-divider class="border-opacity-25" color="white" />
      <div class="pa-3 flex-shrink-0">
        <SlmsBtn
          block
          variant="text"
          prepend-icon="mdi-logout"
          class="slms-drawer-logout text-white mb-3"
          aria-label="Выйти из приложения"
          @click="emit('logout')"
        >
          Выйти
        </SlmsBtn>
        <div
          class="text-caption text-white text-opacity-50"
          role="contentinfo"
          aria-label="Версии приложения"
        >
          <div v-if="!versionReady">API …</div>
          <div v-else-if="serverVersion">API v{{ serverVersion }}</div>
          <div v-else>API н/д</div>
          <div>UI v{{ uiVersion }}</div>
        </div>
      </div>
    </v-navigation-drawer>

    <v-main id="slms-main" class="slms-main-surface" tabindex="-1">
      <v-app-bar flat color="surface" class="border-b ps-3 pe-5 slms-app-bar" role="banner">
        <v-app-bar-nav-icon
          v-if="mobile"
          aria-label="Открыть меню"
          @click="drawerOpen = !drawerOpen"
        />
        <v-app-bar-title class="text-subtitle-1 slms-app-bar-title">
          {{ title }}
        </v-app-bar-title>
        <v-spacer />
        <SlmsNotificationCenter />
        <slot name="toolbar" />
      </v-app-bar>
      <slot />
    </v-main>
  </v-layout>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { useDisplay } from "vuetify";

import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsNotificationCenter from "@/components/SlmsNotificationCenter.vue";
import SlmsPortalBrand from "@/components/SlmsPortalBrand.vue";
import { useActivityPing } from "@/composables/useActivityPing";
import { useBranding } from "@/composables/useBranding";
import { useNotifications } from "@/composables/useNotifications";
import { useServerVersion } from "@/composables/useServerVersion";
import { UI_VERSION } from "@/constants/uiVersion";
import {
  filterGroupsForRole,
  groupHasActiveLeaf,
  isNavLeafActive,
  type NavGroup,
} from "@/navigation/navConfig";
import { currentUserHasLaborAccess, currentUserIsAdmin } from "@/utils/jwtPayload";

const props = defineProps<{
  title: string;
}>();

const emit = defineEmits<{
  logout: [];
}>();

const route = useRoute();
const { mobile } = useDisplay();
const drawerOpen = ref(true);
const uiVersion = UI_VERSION;
const { serverVersion, versionReady } = useServerVersion();
const { appName, appSubtitle, loadBranding } = useBranding();
const { unreadScenarioCount, startNotificationsPolling, stopNotificationsPolling } = useNotifications();

onMounted(() => {
  void loadBranding();
  startNotificationsPolling();
});

onUnmounted(() => {
  stopNotificationsPolling();
});

const unreadScenarioBadgeText = computed(() => {
  const n = unreadScenarioCount.value;
  if (n <= 0) return "";
  if (n > 99) return "99+";
  return String(n);
});

/**
 * Свёрнута ли группа вручную: true — принудительно закрыта, false — принудительно открыта.
 * Отсутствие ключа — поведение по умолчанию (открыта, если есть активный пункт).
 */
const collapsed = ref<Record<string, boolean>>({});

const isAdmin = computed(() => currentUserIsAdmin());
const canLaborAccess = computed(() => currentUserHasLaborAccess());
const visibleGroups = computed(() => filterGroupsForRole(isAdmin.value, canLaborAccess.value));

useActivityPing();

watch(
  mobile,
  (isMobile) => {
    if (isMobile) drawerOpen.value = false;
    else drawerOpen.value = true;
  },
  { immediate: true },
);

function isGroupOpen(group: NavGroup): boolean {
  if (group.id === "work") return true;
  if (collapsed.value[group.id] === true) return false;
  if (collapsed.value[group.id] === false) return true;
  return groupHasActiveLeaf(group, route);
}

function toggleGroup(id: string) {
  if (id === "work") return;
  const group = visibleGroups.value.find((g) => g.id === id);
  if (!group) return;
  const open = isGroupOpen(group);
  collapsed.value = { ...collapsed.value, [id]: open };
}

function onNavClick() {
  if (mobile.value) drawerOpen.value = false;
}

watch(
  () => route.fullPath,
  () => {
    const next = { ...collapsed.value };
    for (const g of visibleGroups.value) {
      if (g.id === "work") continue;
      if (groupHasActiveLeaf(g, route)) delete next[g.id];
    }
    collapsed.value = next;
  },
);

watch(
  () => [props.title, appName.value] as const,
  ([pageTitle]) => {
    document.title = `${pageTitle} — ${appName.value}`;
  },
  { immediate: true },
);
</script>

<style scoped>
.slms-nav-drawer {
  background-color: var(--slms-color-sidebar) !important;
  color: rgba(255, 255, 255, 0.92);
}

.slms-drawer-header {
  border-color: rgba(255, 255, 255, 0.1) !important;
}

.slms-nav-group-btn {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  padding: 4px 8px;
  margin-bottom: 2px;
  border: none;
  border-radius: var(--slms-radius-md, 6px);
  background: transparent;
  color: rgba(255, 255, 255, 0.55);
  cursor: pointer;
  text-align: left;
}

.slms-nav-group-btn:hover {
  color: rgba(255, 255, 255, 0.8);
}

.slms-nav-chevron {
  color: rgba(255, 255, 255, 0.55);
  transition: transform 0.2s ease;
}

.slms-nav-chevron--open {
  transform: rotate(0deg);
}

.slms-nav-chevron:not(.slms-nav-chevron--open) {
  transform: rotate(-90deg);
}

.slms-nav-item :deep(.v-list-item__overlay) {
  opacity: 0.08;
}

.slms-nav-item :deep(.v-list-item--active) {
  background-color: rgba(255, 255, 255, 0.12) !important;
}

.slms-nav-item :deep(.v-list-item-title),
.slms-nav-item :deep(.v-icon) {
  color: rgba(255, 255, 255, 0.88) !important;
}

.slms-nav-item :deep(.v-list-item--active .v-list-item-title),
.slms-nav-item :deep(.v-list-item--active .v-icon) {
  color: #fff !important;
}

.slms-drawer-logout :deep(.v-btn__content) {
  color: rgba(255, 255, 255, 0.9);
}

.slms-app-bar {
  min-height: var(--slms-header-height, 3.5rem);
  /* иначе плавающий v-badge у колокольчика обрезается у правого края */
  overflow: visible;
}

.slms-app-bar :deep(.v-toolbar__content) {
  overflow: visible;
}

.slms-app-bar-title {
  font-family: var(--slms-font-display);
  font-weight: 600;
}
</style>
