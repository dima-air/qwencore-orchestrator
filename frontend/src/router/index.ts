import { createRouter, createWebHistory } from "vue-router";

import { getToken } from "@/api/client";
import { currentUserHasLaborAccess, currentUserIsAdmin } from "@/utils/jwtPayload";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("../views/LoginView.vue"),
      meta: { public: true },
    },
    {
      path: "/",
      name: "home",
      component: () => import("../views/HomeRedirectView.vue"),
    },
    {
      path: "/users",
      name: "users",
      component: () => import("../views/UsersCatalogView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/admin/monitoring",
      name: "admin-monitoring",
      component: () => import("../views/AdminMonitoringView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/admin/settings",
      name: "admin-settings",
      component: () => import("../views/AdminSettingsView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/progress-demo",
      name: "progress-demo",
      component: () => import("../views/ProgressDemoView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/scenarios",
      name: "scenarios",
      component: () => import("../views/ScenariosCatalogView.vue"),
    },
    {
      path: "/scenarios/import-python",
      name: "scenario-import-python",
      component: () => import("../views/ScenarioPythonImportView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/scenarios/import",
      name: "scenario-import",
      component: () => import("../views/ScenarioLibraryView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/scenarios/create",
      name: "scenario-create-hub",
      component: () => import("../views/ScenarioCreateHubView.vue"),
      meta: { requiresAdmin: true },
    },
    /** Статические пути до `/scenarios/:slug`, иначе `builder` и т.п. матчятся как slug. */
    {
      path: "/scenarios/robin-import",
      name: "robin-import",
      component: () => import("../views/RobinImportView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/scenarios/recorder",
      name: "scenario-recorder",
      component: () => import("../views/RecorderView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/scenarios/builder",
      name: "scenario-builder",
      component: () => import("../views/ScenarioBuilderView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/scenarios/:slug",
      name: "scenario-run",
      component: () => import("../views/ScenarioRunView.vue"),
    },
    {
      path: "/scenario-runs",
      name: "scenario-runs",
      component: () => import("../views/ScenarioRunsView.vue"),
    },
    {
      path: "/admin/scenario-library",
      name: "admin-scenario-library",
      redirect: { name: "scenario-import" },
    },
    {
      path: "/orchestrator",
      name: "orchestrator",
      component: () => import("../views/OrchestratorView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/labor/writeoff",
      name: "labor-writeoff",
      component: () => import("../views/LaborWriteoffView.vue"),
      meta: { requiresLaborAccess: true },
    },
    {
      path: "/labor/tnk-catalog",
      name: "labor-tnk",
      component: () => import("../views/TnkCatalogView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/labor/executors",
      name: "labor-executors",
      component: () => import("../views/ExecutorsView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/labor/orders",
      name: "labor-orders",
      component: () => import("../views/LaborOrdersView.vue"),
      meta: { requiresLaborAccess: true },
    },
    {
      path: "/admin/connections",
      name: "admin-connections",
      component: () => import("../views/AdminConnectionsUnifiedView.vue"),
      meta: { requiresAdmin: true },
    },
    {
      path: "/admin/connections/sdo",
      redirect: "/admin/connections",
    },
    {
      path: "/admin/connections/espp",
      redirect: "/admin/connections",
    },
    {
      path: "/admin/espp-connections",
      redirect: "/admin/connections",
    },
    {
      path: "/navigator",
      name: "navigator",
      component: () => import("../views/NavigatorView.vue"),
    },
    {
      path: "/rag",
      name: "rag",
      component: () => import("../views/RagView.vue"),
    },
    {
      path: "/assistants",
      name: "assistants",
      component: () => import("../views/AssistantsView.vue"),
    },
    {
      path: "/sco",
      component: () => import("../views/sco/ScoShellView.vue"),
      children: [
        { path: "", redirect: { name: "sco-overview" } },
        {
          path: "overview",
          name: "sco-overview",
          component: () => import("../views/sco/ScoOverviewView.vue"),
        },
        {
          path: "quality",
          name: "sco-quality",
          component: () => import("../views/sco/ScoQualityView.vue"),
        },
        {
          path: "quantity",
          name: "sco-quantity",
          component: () => import("../views/sco/ScoQuantityView.vue"),
        },
        {
          path: "digital-services",
          name: "sco-digital",
          component: () => import("../views/sco/ScoDigitalServicesView.vue"),
        },
        {
          path: "ai",
          name: "sco-ai",
          component: () => import("../views/sco/ScoAiView.vue"),
        },
        {
          path: "sync",
          name: "sco-sync",
          component: () => import("../views/sco/ScoSyncView.vue"),
        },
        {
          path: "settings",
          name: "sco-settings",
          component: () => import("../views/sco/ScoSettingsView.vue"),
        },
      ],
    },
    {
      path: "/docs",
      name: "docs",
      component: () => import("../views/DocsInteractiveView.vue"),
    },
    {
      path: "/:pathMatch(.*)*",
      name: "not-found",
      component: () => import("../views/NotFoundView.vue"),
    },
  ],
});

router.beforeEach((to) => {
  if (!to) return true;

  if (to.meta && to.meta.public) return true;
  if (!getToken()) return { name: "login", query: { redirect: to.fullPath } };

  const matchedRoutes = to.matched || [];

  const adminOnly = matchedRoutes.some((r) => r && r.meta && r.meta.requiresAdmin);
  if (adminOnly && !currentUserIsAdmin()) return { name: "scenarios" };

  const laborOnly = matchedRoutes.some((r) => r && r.meta && r.meta.requiresLaborAccess);
  if (laborOnly && !currentUserHasLaborAccess()) return { name: "scenarios" };

  return true;
});