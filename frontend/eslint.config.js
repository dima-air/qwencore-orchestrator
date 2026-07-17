import js from "@eslint/js";
import globals from "globals";
import pluginVue from "eslint-plugin-vue";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/**", "node_modules/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs["flat/recommended"],
  {
    languageOptions: {
      globals: { ...globals.browser },
    },
  },
  {
    files: ["**/*.vue"],
    languageOptions: {
      parserOptions: {
        parser: tseslint.parser,
      },
    },
  },
  {
    files: ["**/*.vue"],
    rules: {
      // Vuetify: много пропсов в одной строке — нормальная практика
      "vue/max-attributes-per-line": "off",
      // Не навязываем единый отступ в шаблонах (смесь 2/4 пробелов после автофиксов)
      "vue/html-indent": "off",
      "vue/singleline-html-element-content-newline": "off",
    },
  },
  {
    files: [
      "src/components/scenarios/ScenarioGuidePanel.vue",
      "src/views/AssistantsView.vue",
      "src/views/sco/ScoAiView.vue",
    ],
    rules: {
      // Markdown с бэкенда / локального LLM (интранет, доверенный контент)
      "vue/no-v-html": "off",
    },
  },
);
