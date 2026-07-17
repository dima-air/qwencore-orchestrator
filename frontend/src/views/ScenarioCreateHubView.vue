<template>
  <SlmsAppLayout title="Создание сценария">
    <v-container fluid class="slms-page">
      <SlmsPageHeader title="Создание сценария">
        <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
          Единая точка входа: выберите способ создания, затем проверьте запуск в dry-run и опубликуйте сценарий.
        </p>
        <template #actions>
          <v-btn variant="tonal" color="primary" prepend-icon="mdi-view-list" :to="{ name: 'scenarios' }">
            Каталог сценариев
          </v-btn>
        </template>
      </SlmsPageHeader>

      <v-row>
        <v-col v-for="entry in entries" :key="entry.title" cols="12" sm="6" lg="4">
          <SlmsCard class="h-100 d-flex flex-column" rounded="lg">
            <v-card-item class="pb-0">
              <div class="d-flex align-center mb-2 ga-2">
                <v-icon :icon="entry.icon" color="primary" />
                <span class="text-subtitle-1 font-weight-medium">{{ entry.title }}</span>
              </div>
            </v-card-item>
            <v-card-text class="text-body-2 text-medium-emphasis flex-grow-1">
              {{ entry.text }}
            </v-card-text>
            <v-card-actions class="pt-0">
              <v-btn color="primary" variant="text" :to="entry.to">Открыть</v-btn>
            </v-card-actions>
          </SlmsCard>
        </v-col>
      </v-row>

      <v-alert type="info" variant="tonal" density="compact" class="mt-5">
        Рекомендуемый порядок: импорт/создание - проверка параметров - dry-run - запуск в фоне - контроль в журнале.
      </v-alert>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import SlmsPageHeader from "@/components/layout/SlmsPageHeader.vue";

const entries = [
  {
    title: "Импорт Robin",
    text: "Загрузка .itrobot/.rfs, валидация совместимости, подготовка и публикация в каталог сценариев.",
    icon: "mdi-robot-outline",
    to: { name: "robin-import" },
  },
  {
    title: "Рекордер",
    text: "Запись шагов браузера с сохранением черновика сценария и дальнейшей передачей в конструктор.",
    icon: "mdi-record-circle-outline",
    to: { name: "scenario-recorder" },
  },
  {
    title: "Конструктор",
    text: "Сборка сценария из шагов и параметров, редактирование структуры и публикация для запуска.",
    icon: "mdi-puzzle-plus-outline",
    to: { name: "scenario-builder" },
  },
  {
    title: "Импорт Python",
    text: "Добавление существующего Python-кода как динамического сценария с выбором типа выполнения.",
    icon: "mdi-language-python",
    to: { name: "scenario-import-python" },
  },
  {
    title: "Библиотека .smartscenario",
    text: "Экспорт и импорт пакетов сценариев, контроль версий и перенос между контурами.",
    icon: "mdi-package-variant-closed",
    to: { name: "scenario-import" },
  },
  {
    title: "Оркестратор",
    text: "Проверка очереди, запуск по slug, отмена тикетов и контроль выполнения фоновых сценариев.",
    icon: "mdi-sitemap",
    to: { name: "orchestrator" },
  },
];
</script>
