<template>
  <SlmsAppLayout title="Страница не найдена" @logout="logout">
    <v-container fluid class="slms-page slms-page--xs">
      <p class="text-body-1 text-medium-emphasis mb-6">
        Адрес <code class="text-body-2">{{ route.fullPath }}</code> не сопоставлён ни с одним экраном SmartLMS.
      </p>
      <div class="slms-toolbar slms-toolbar--flush">
        <SlmsBtn color="primary" rounded="lg" to="/">
          На главную
        </SlmsBtn>
        <SlmsBtn variant="text" to="/scenarios">
          Сценарии
        </SlmsBtn>
      </div>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { useRoute } from "vue-router";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import { useLogout } from "@/composables/useLogout";

const route = useRoute();
const { logout } = useLogout();
</script>
