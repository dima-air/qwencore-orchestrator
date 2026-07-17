import { createApp } from "vue";
import VueApexCharts from "vue3-apexcharts";
import App from "./App.vue";
import { router } from "./router";
import { preloadBranding } from "./composables/useBranding";
import { vuetify } from "./plugins/vuetify";
import "./assets/tokens.css";

preloadBranding();
createApp(App).use(router).use(vuetify).use(VueApexCharts).mount("#app");
