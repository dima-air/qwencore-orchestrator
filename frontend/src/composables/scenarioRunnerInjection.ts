import type { InjectionKey } from "vue";

import type { useScenarioRunner } from "@/composables/useScenarioRunner";

export type ScenarioRunnerApi = ReturnType<typeof useScenarioRunner>;

export const scenarioRunnerInjectionKey: InjectionKey<ScenarioRunnerApi> = Symbol("scenarioRunner");
