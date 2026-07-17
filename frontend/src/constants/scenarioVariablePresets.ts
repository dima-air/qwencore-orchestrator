/**
 * Типовые переменные и подсказки для сценариев с веб-формами (логин и др.).
 * Имена согласованы с рекомендуемыми ключами kwargs при запуске из отладки.
 */

export interface ScenarioVariablePreset {
  id: string;
  name: string;
  type: string;
  default_value: unknown;
  description: string;
}

/** Стандартный набор для входа на сайт: логин, пароль, URL. */
export const AUTH_VARIABLE_PRESETS: ScenarioVariablePreset[] = [
  {
    id: "username",
    name: "username",
    type: "string",
    default_value: "",
    description: "Логин или e-mail",
  },
  {
    id: "password",
    name: "password",
    type: "string",
    default_value: "",
    description: "Пароль (в проде передавайте только через kwargs / секреты, не сохраняйте в сценарии)",
  },
  {
    id: "start_url",
    name: "start_url",
    type: "string",
    default_value: "",
    description: "URL страницы входа (https://…)",
  },
];

export interface ScenarioBuilderVariableRow {
  name: string;
  type: string;
  default_value: unknown;
  description: string;
}

export function presetToVariableRow(p: ScenarioVariablePreset): ScenarioBuilderVariableRow {
  return {
    name: p.name,
    type: p.type,
    default_value: p.default_value,
    description: p.description,
  };
}

export function getDefaultAuthVariables(): ScenarioBuilderVariableRow[] {
  return AUTH_VARIABLE_PRESETS.map(presetToVariableRow);
}

/** Ключи для JSON kwargs (совпадают с именами переменных). */
export const AUTH_KWARG_KEYS = ["username", "password", "start_url"] as const;

/** Шаблон kwargs для вкладки «Параметры» отладки. */
export function getAuthKwargsTemplateJson(): string {
  const o: Record<string, string> = {};
  for (const k of AUTH_KWARG_KEYS) o[k] = "";
  return `${JSON.stringify(o, null, 2)}\n`;
}

/** Подсказки селектора для полей логина/пароля (частые варианты). */
export const FILL_SELECTOR_HINTS: { label: string; value: string }[] = [
  { label: "#username", value: "#username" },
  { label: "input[type=password]", value: "input[type=password]" },
  { label: "input[name=email]", value: "input[name=email]" },
  { label: "text=Войти", value: "text=Войти" },
];
