/**
 * @file navConfig.ts
 * @description Группы бокового меню SmartLMS (паттерн EchoReg Sidebar).
 * @dependencies vue-router
 * @created 2026-03-27
 */

import type { RouteLocationNormalizedLoaded, RouteRecordName } from "vue-router";

export type NavLeaf = {
  kind: "leaf";
  routeName: RouteRecordName;
  to: string;
  title: string;
  icon: string;
  /** Только для role === admin */
  adminOnly?: boolean;
  /** Учёт трудозатрат: admin или labor_user */
  laborAccess?: boolean;
};

export type NavGroup = {
  id: string;
  label: string;
  items: NavLeaf[];
};

export const NAV_GROUPS: NavGroup[] = [
  {
    id: "orchestrator",
    label: "Оркестратор",
    items: [
      { kind: "leaf", routeName: "scenarios", to: "/scenarios", title: "Сценарии", icon: "mdi-script-text" },
      {
        kind: "leaf",
        routeName: "scenario-create-hub",
        to: "/scenarios/create",
        title: "Создание сценария",
        icon: "mdi-shape-plus",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "scenario-runs",
        to: "/scenario-runs",
        title: "Журнал сценариев",
        icon: "mdi-history",
      },
      {
        kind: "leaf",
        routeName: "robin-import",
        to: "/scenarios/robin-import",
        title: "Импорт Робин",
        icon: "mdi-robot-outline",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "scenario-recorder",
        to: "/scenarios/recorder",
        title: "Рекордер",
        icon: "mdi-record-circle-outline",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "scenario-builder",
        to: "/scenarios/builder",
        title: "Конструктор",
        icon: "mdi-puzzle-plus-outline",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "scenario-import-python",
        to: "/scenarios/import-python",
        title: "Импорт Python",
        icon: "mdi-language-python",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "scenario-import",
        to: "/scenarios/import",
        title: "Импорт сценария",
        icon: "mdi-package-variant",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "orchestrator",
        to: "/orchestrator",
        title: "Оркестратор",
        icon: "mdi-sitemap",
        adminOnly: true,
      },
      { kind: "leaf", routeName: "navigator", to: "/navigator", title: "API Navigator", icon: "mdi-book-search" },
    ],
  },
  {
    id: "sco",
    label: "СЦО",
    items: [
      {
        kind: "leaf",
        routeName: "sco-overview",
        to: "/sco/overview",
        title: "Дашборд СЦО",
        icon: "mdi-chart-timeline-variant",
      },
    ],
  },
  {
    id: "labor",
    label: "Учёт трудозатрат",
    items: [
      {
        kind: "leaf",
        routeName: "labor-writeoff",
        to: "/labor/writeoff",
        title: "Списание трудозатрат",
        icon: "mdi-clipboard-flow",
        laborAccess: true,
      },
      {
        kind: "leaf",
        routeName: "labor-tnk",
        to: "/labor/tnk-catalog",
        title: "Каталог ТНК",
        icon: "mdi-format-list-bulleted-type",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "labor-executors",
        to: "/labor/executors",
        title: "Исполнители",
        icon: "mdi-account-hard-hat",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "labor-orders",
        to: "/labor/orders",
        title: "Журнал нарядов",
        icon: "mdi-file-document-multiple",
        laborAccess: true,
      },
    ],
  },
  {
    id: "ai",
    label: "AI и данные",
    items: [
      { kind: "leaf", routeName: "assistants", to: "/assistants", title: "AI-помощники", icon: "mdi-robot-outline" },
      { kind: "leaf", routeName: "rag", to: "/rag", title: "RAG (ChromaDB)", icon: "mdi-database-search" },
      { kind: "leaf", routeName: "docs", to: "/docs", title: "Документация", icon: "mdi-book-open-variant" },
    ],
  },
  {
    id: "admin",
    label: "Администрирование",
    items: [
      { kind: "leaf", routeName: "users", to: "/users", title: "Каталог физ лиц", icon: "mdi-account-group", adminOnly: true },
      {
        kind: "leaf",
        routeName: "admin-monitoring",
        to: "/admin/monitoring",
        title: "Мониторинг",
        icon: "mdi-monitor-dashboard",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "admin-settings",
        to: "/admin/settings",
        title: "Настройки",
        icon: "mdi-cog",
        adminOnly: true,
      },
      {
        kind: "leaf",
        routeName: "admin-connections",
        to: "/admin/connections",
        title: "Подключения",
        icon: "mdi-lan-connect",
        adminOnly: true,
      },
    ],
  },
  {
    id: "demo",
    label: "Демо",
    items: [
      {
        kind: "leaf",
        routeName: "progress-demo",
        to: "/progress-demo",
        title: "Демо прогресса",
        icon: "mdi-progress-clock",
        adminOnly: true,
      },
    ],
  },
];

/** Лист активен для текущего маршрута (включая вложенные пути). */
export function isNavLeafActive(leaf: NavLeaf, route: RouteLocationNormalizedLoaded): boolean {
  if (leaf.routeName == null || leaf.routeName === "") {
    return false;
  }
  const name = route.name;
  if (leaf.routeName === "scenarios") {
    return name === "scenarios" || name === "scenario-run";
  }
  const laborNames = new Set([
    "labor-writeoff",
    "labor-tnk",
    "labor-executors",
    "labor-orders",
  ]);
  if (laborNames.has(String(leaf.routeName))) {
    return name === leaf.routeName;
  }
  if (leaf.routeName === "admin-connections") {
    return name === "admin-connections";
  }
  if (leaf.routeName === "sco-overview") {
    return typeof name === "string" && name.startsWith("sco-");
  }
  if (leaf.routeName === "home") {
    return name === "home";
  }
  return name === leaf.routeName;
}

export function filterGroupsForRole(isAdmin: boolean, canLaborAccess: boolean): NavGroup[] {
  return NAV_GROUPS.map((g) => ({
    ...g,
    items: g.items.filter((item) => {
      if (item.adminOnly && !isAdmin) return false;
      if (item.laborAccess && !isAdmin && !canLaborAccess) return false;
      return true;
    }),
  })).filter((g) => g.items.length > 0);
}

export function groupHasActiveLeaf(group: NavGroup, route: RouteLocationNormalizedLoaded): boolean {
  return group.items.some((item) => isNavLeafActive(item, route));
}
