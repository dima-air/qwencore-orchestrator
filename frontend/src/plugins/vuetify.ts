import "vuetify/styles";
import { createVuetify } from "vuetify";
import { aliases, mdi } from "vuetify/iconsets/mdi";
import "@mdi/font/css/materialdesignicons.css";

export const vuetify = createVuetify({
  defaults: {
    VAppBar: {
      flat: true,
      height: 48,
    },
    VAlert: { density: "compact" },
    VAutocomplete: { density: "compact" },
    VBtn: { density: "compact" },
    VCard: { density: "compact" },
    VCheckbox: { density: "compact" },
    VChip: { density: "compact" },
    VCombobox: { density: "compact" },
    VDataTable: { density: "compact" },
    VDataTableServer: { density: "compact" },
    VDialog: { density: "compact" },
    VExpansionPanel: { density: "compact" },
    VExpansionPanels: { density: "compact" },
    VList: { density: "compact" },
    VListItem: { density: "compact" },
    VMenu: { density: "compact" },
    VNavigationDrawer: { density: "compact" },
    VRadioGroup: { density: "compact" },
    VSelect: { density: "compact" },
    VSwitch: { density: "compact" },
    VTab: { density: "compact" },
    VTabs: { density: "compact" },
    VTable: { density: "compact" },
    VTextarea: { density: "compact" },
    VTextField: { density: "compact" },
    VToolbar: { density: "compact" },
  },
  theme: {
    defaultTheme: "slmsLight",
    themes: {
      slmsLight: {
        dark: false,
        colors: {
          primary: "#2563eb",
          secondary: "#1d4ed8",
          accent: "#1d4ed8",
          surface: "#ffffff",
          background: "#f8fafc",
          success: "#16a34a",
          error: "#dc2626",
          warning: "#ca8a04",
          info: "#2563eb",
        },
      },
    },
  },
  icons: {
    defaultSet: "mdi",
    aliases,
    sets: { mdi },
  },
});
