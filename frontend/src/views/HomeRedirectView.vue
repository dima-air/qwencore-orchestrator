<template>
  <v-container class="fill-height d-flex align-center justify-center">
    <v-progress-circular indeterminate color="primary" size="48" />
  </v-container>
</template>

<script setup lang="ts">
import { onMounted } from "vue";
import { useRouter } from "vue-router";

import { currentUserHasLaborAccess, currentUserIsAdmin } from "@/utils/jwtPayload";

const router = useRouter();

onMounted(() => {
  if (currentUserIsAdmin()) {
    void router.replace({ name: "scenarios" });
    return;
  }
  if (currentUserHasLaborAccess()) {
    void router.replace({ name: "labor-writeoff" });
    return;
  }
  void router.replace({ name: "scenarios" });
});
</script>
