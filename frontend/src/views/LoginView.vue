<template>
  <v-container class="fill-height d-flex align-center justify-center">
    <SlmsCard class="pa-8" width="420" :elevation="4">
      <div class="mb-6">
        <SlmsPortalBrand :title="appName" :subtitle="appSubtitle" variant="login" />
      </div>
      <v-card-subtitle class="mb-6 text-center">
        Вход администратора
      </v-card-subtitle>
      <v-form @submit.prevent="submit">
        <v-text-field v-model="login" label="Логин" autocomplete="username" density="compact" />
        <v-text-field
          v-model="password"
          label="Пароль"
          type="password"
          autocomplete="current-password"
          density="compact"
        />
        <v-alert v-if="error" type="error" class="mb-4" density="compact">
          {{ error }}
        </v-alert>
        <SlmsBtn type="submit" color="primary" block size="large" rounded="lg" :loading="loading">
          Войти
        </SlmsBtn>
      </v-form>
      <p class="text-caption text-medium-emphasis text-center mt-6 mb-0" role="contentinfo">
        <span v-if="!versionReady">API …</span>
        <span v-else-if="serverVersion">API v{{ serverVersion }}</span>
        <span v-else>API н/д</span>
        <span class="mx-1">·</span>
        <span>UI v{{ uiVersion }}</span>
      </p>
    </SlmsCard>
  </v-container>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { apiFetch, setToken } from "@/api/client";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsPortalBrand from "@/components/SlmsPortalBrand.vue";
import { useBranding } from "@/composables/useBranding";
import { useServerVersion } from "@/composables/useServerVersion";
import { UI_VERSION } from "@/constants/uiVersion";

const route = useRoute();
const router = useRouter();
const login = ref("admin");
const password = ref("");
const loading = ref(false);
const error = ref("");
const uiVersion = UI_VERSION;
const { serverVersion, versionReady } = useServerVersion();
const { appName, appSubtitle, loadBranding } = useBranding();

watch(
  () => appName.value,
  () => {
    document.title = `Вход — ${appName.value}`;
  },
  { immediate: true },
);

onMounted(() => {
  void loadBranding();
});

async function submit() {
  error.value = "";
  loading.value = true;
  try {
    const data = await apiFetch<{ access_token: string; expires_in?: number }>("/api/auth/login", {
      method: "POST",
      json: { login: login.value, password: password.value },
    });
    setToken(data.access_token);
    const redirect = (route.query.redirect as string) || "/";
    await router.replace(redirect);
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка входа";
  } finally {
    loading.value = false;
  }
}
</script>
