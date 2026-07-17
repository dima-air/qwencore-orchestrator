/** Элемент каталога сценариев (ответ GET /api/scenarios/ и /api/scenarios/{slug}). */

export type ScenarioGuide = {
  summary: string;
  prerequisites: string;
  steps: string;
  warnings: string;
};

export type ScenarioCategory =
  | "content"
  | "measures"
  | "users"
  | "reports"
  | "infra"
  | "orchestrator";

/** Группировка каталога по целевой системе (ответ API target_system). */
export type ScenarioTargetSystem = "mirapolis" | "multi" | "espp" | "rd_web" | "files";

export type Scenario = {
  slug: string;
  title: string;
  description: string;
  parameters_schema: Record<string, unknown>;
  category: ScenarioCategory;
  scenario_type: "api" | "browser" | "hybrid";
  sdo_usage: "required" | "optional" | "none";
  catalog_risk: "info" | "warning" | "high";
  guide: ScenarioGuide;
  target_system: ScenarioTargetSystem;
  /** Источник сценария из БД (конструктор, Robin, …). */
  source?: string | null;
  /** USS v3: настройки выполнения (timeout, retry, очередь). */
  execution_config?: Record<string, unknown> | null;
  /** USS v3: объявленные подключения. */
  connection_requirements?: Array<Record<string, unknown>> | null;
  compatibility_spec?: Record<string, unknown> | null;
  security_policy?: Record<string, unknown> | null;
  artifacts_spec?: Record<string, unknown> | null;
};
