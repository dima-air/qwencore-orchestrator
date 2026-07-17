<template>
  <v-app class="slms-app">
    <router-view />
  </v-app>
</template>

<style>
/* Noto Sans подключается в index.html */
.slms-app {
  font-family: var(--slms-font-body);
  /* EchoReg: базовый UI ближе к text-sm; утилиты Vuetify с rem остаются от корня html */
  font-size: var(--slms-font-size-ui);
}
</style>
