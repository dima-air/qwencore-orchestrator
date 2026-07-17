<template>
  <SlmsAppLayout title="Документация" @logout="authLogout">
    <v-container fluid class="slms-page">
      <!-- Поиск -->
      <v-row class="mb-4" align="center">
        <v-col cols="12" md="7">
          <v-text-field
            v-model="searchQuery"
            prepend-inner-icon="mdi-magnify"
            label="Поиск по документации..."
            variant="outlined"
            density="compact"
            clearable
            hide-details
          />
        </v-col>
        <v-col cols="12" md="5">
          <v-chip-group v-model="selectedCategory" mandatory>
            <v-chip
              v-for="cat in categories"
              :key="cat.value"
              :value="cat.value"
              filter
              variant="outlined"
              size="small"
            >
              <v-icon start size="small">{{ cat.icon }}</v-icon>
              {{ cat.label }}
            </v-chip>
          </v-chip-group>
        </v-col>
      </v-row>

      <v-row>
        <!-- Боковая навигация -->
        <v-col cols="12" md="3">
          <SlmsCard rounded="lg" class="sticky-nav">
            <v-card-title class="text-body-2 font-weight-bold pa-4 pb-2">
              Разделы
            </v-card-title>
            <v-list density="compact" nav>
              <v-list-item
                v-for="section in filteredSections"
                :key="section.id"
                :active="activeSection === section.id"
                active-color="primary"
                rounded="lg"
                @click="scrollToSection(section.id)"
              >
                <template #prepend>
                  <v-icon size="small">{{ section.icon }}</v-icon>
                </template>
                <v-list-item-title class="text-body-2">
                  {{ section.title }}
                </v-list-item-title>
              </v-list-item>
            </v-list>
          </SlmsCard>
        </v-col>

        <!-- Контент -->
        <v-col cols="12" md="9">
          <!-- Быстрый старт -->
          <div :id="'section-quick-start'" class="doc-section mb-8">
            <h2 class="text-h6 mb-4 d-flex align-center gap-2">
              <v-icon color="primary">mdi-rocket-launch</v-icon>
              Быстрый старт
            </h2>

            <v-stepper v-model="quickStartStep" flat class="border rounded-lg">
              <v-stepper-header>
                <template v-for="n in 4" :key="n">
                  <v-stepper-item
                    :complete="quickStartStep > n"
                    :value="n"
                    :title="`Шаг ${n}`"
                    :color="quickStartStep >= n ? 'primary' : undefined"
                  />
                  <v-divider v-if="n < 4" />
                </template>
              </v-stepper-header>

              <v-stepper-window>
                <v-stepper-window-item :value="1">
                  <v-card flat class="pa-4">
                    <h3 class="text-subtitle-1 mb-2">1. Выберите сценарий</h3>
                    <p class="text-body-2 text-medium-emphasis mb-4">
                      Откройте <strong>Сценарии</strong> в меню слева. Каждый сценарий решает конкретную задачу
                      в Mirapolis СДО — от экспорта данных до массового обновления.
                    </p>
                    <v-alert type="info" variant="tonal" density="compact" class="mb-4">
                      <strong>Совет:</strong> Используйте поиск по каталогу или фильтр по типу для быстрого нахождения нужного сценария.
                    </v-alert>
                    <SlmsBtn color="primary" @click="quickStartStep++">Далее</SlmsBtn>
                  </v-card>
                </v-stepper-window-item>

                <v-stepper-window-item :value="2">
                  <v-card flat class="pa-4">
                    <h3 class="text-subtitle-1 mb-2">2. Настройте параметры</h3>
                    <p class="text-body-2 text-medium-emphasis mb-4">
                      Каждый сценарий имеет форму параметров. Обязательные поля помечены *.
                      Данные валидируются перед запуском.
                    </p>
                    <v-alert type="success" variant="tonal" density="compact" class="mb-4">
                      <strong>Проверка подключения</strong> к СДО выполняется автоматически перед запуском.
                      При ошибке — перейдите в <strong>Настройки → Подключения</strong>.
                    </v-alert>
                    <div class="d-flex gap-2">
                      <SlmsBtn variant="text" @click="quickStartStep--">Назад</SlmsBtn>
                      <SlmsBtn color="primary" @click="quickStartStep++">Далее</SlmsBtn>
                    </div>
                  </v-card>
                </v-stepper-window-item>

                <v-stepper-window-item :value="3">
                  <v-card flat class="pa-4">
                    <h3 class="text-subtitle-1 mb-2">3. Запустите и отслеживайте</h3>
                    <p class="text-body-2 text-medium-emphasis mb-4">
                      Нажмите <strong>Запустить</strong>. Прогресс отображается в реальном времени.
                      Результаты и ошибки доступны сразу по завершении.
                    </p>
                    <v-alert type="warning" variant="tonal" density="compact" class="mb-4">
                      Не закрывайте вкладку во время выполнения — статус сохраняется в <strong>Журнале сценариев</strong>.
                    </v-alert>
                    <div class="d-flex gap-2">
                      <SlmsBtn variant="text" @click="quickStartStep--">Назад</SlmsBtn>
                      <SlmsBtn color="primary" @click="quickStartStep++">Далее</SlmsBtn>
                    </div>
                  </v-card>
                </v-stepper-window-item>

                <v-stepper-window-item :value="4">
                  <v-card flat class="pa-4">
                    <h3 class="text-subtitle-1 mb-2">4. Проанализируйте результат</h3>
                    <p class="text-body-2 text-medium-emphasis mb-4">
                      Каждый запуск сохраняется в <strong>Журнале</strong>. Результат можно скачать,
                      повторить с теми же параметрами или проанализировать через AI-помощника.
                    </p>
                    <v-alert type="success" variant="tonal" density="compact" class="mb-4">
                      <v-icon start>mdi-check-circle</v-icon>
                      Готово! Вы освоили основной рабочий процесс SmartLMS.
                    </v-alert>
                    <SlmsBtn variant="text" @click="quickStartStep--">Назад</SlmsBtn>
                  </v-card>
                </v-stepper-window-item>
              </v-stepper-window>
            </v-stepper>
          </div>

          <!-- FAQ -->
          <div :id="'section-faq'" class="doc-section mb-8">
            <h2 class="text-h6 mb-4 d-flex align-center gap-2">
              <v-icon color="primary">mdi-frequently-asked-questions</v-icon>
              Часто задаваемые вопросы
            </h2>

            <v-expansion-panels variant="accordion" class="border rounded-lg">
              <v-expansion-panel
                v-for="faq in filteredFAQ"
                :key="faq.id"
              >
                <v-expansion-panel-title>
                  <div class="d-flex align-center gap-2">
                    <v-icon size="small" color="primary">mdi-help-circle</v-icon>
                    <span class="text-body-2">{{ faq.question }}</span>
                  </div>
                </v-expansion-panel-title>
                <v-expansion-panel-text>
                  <p class="text-body-2 mb-3">{{ faq.answer }}</p>
                  <v-card v-if="faq.example" variant="outlined" class="pa-3 mb-2">
                    <div class="d-flex align-center justify-space-between mb-2">
                      <span class="text-caption text-medium-emphasis">Пример</span>
                      <v-btn
                        size="x-small"
                        variant="tonal"
                        prepend-icon="mdi-content-copy"
                        @click="copyToClipboard(faq.example!)"
                      >
                        Копировать
                      </v-btn>
                    </div>
                    <pre class="text-caption slms-code-block">{{ faq.example }}</pre>
                  </v-card>
                </v-expansion-panel-text>
              </v-expansion-panel>
            </v-expansion-panels>

            <v-alert v-if="filteredFAQ.length === 0" type="info" variant="tonal" density="compact" class="mt-4">
              По вашему запросу ничего не найдено. Попробуйте другие ключевые слова.
            </v-alert>
          </div>

          <!-- Программа обучения -->
          <div :id="'section-training'" class="doc-section mb-8">
            <h2 class="text-h6 mb-4 d-flex align-center gap-2">
              <v-icon color="primary">mdi-school</v-icon>
              Программа обучения администраторов
            </h2>

            <v-row>
              <v-col
                v-for="module in trainingModules"
                :key="module.id"
                cols="12" md="6"
              >
                <SlmsCard
                  rounded="lg"
                  class="h-100"
                  :color="module.complete ? 'success-darken-3' : undefined"
                >
                  <v-card-title class="text-body-1 d-flex align-center gap-2 pa-4 pb-2">
                    <v-icon>{{ module.icon }}</v-icon>
                    {{ module.title }}
                    <v-spacer />
                    <v-chip size="x-small" variant="tonal">
                      {{ module.duration }}
                    </v-chip>
                  </v-card-title>
                  <v-card-text class="pa-4 pt-2">
                    <v-list density="compact" class="pa-0">
                      <v-list-item
                        v-for="lab in module.labs"
                        :key="lab"
                        :prepend-icon="module.complete ? 'mdi-check-circle' : 'mdi-circle-outline'"
                        :base-color="module.complete ? 'success' : undefined"
                        class="px-0"
                      >
                        <v-list-item-title class="text-caption">{{ lab }}</v-list-item-title>
                      </v-list-item>
                    </v-list>
                  </v-card-text>
                </SlmsCard>
              </v-col>
            </v-row>
          </div>

          <!-- API Reference -->
          <div :id="'section-api'" class="doc-section mb-8">
            <h2 class="text-h6 mb-4 d-flex align-center gap-2">
              <v-icon color="primary">mdi-api</v-icon>
              API Reference
            </h2>

            <SlmsCard rounded="lg" class="pa-4">
              <p class="text-body-2 text-medium-emphasis mb-4">
                Интерактивная документация API доступна через Swagger UI.
                Для авторизации используйте кнопку <strong>Authorize</strong> и Bearer-токен.
              </p>
              <div class="d-flex flex-wrap gap-3">
                <v-btn
                  prepend-icon="mdi-open-in-new"
                  variant="tonal"
                  color="primary"
                  href="/docs"
                  target="_blank"
                >
                  Swagger UI
                </v-btn>
                <v-btn
                  prepend-icon="mdi-open-in-new"
                  variant="tonal"
                  href="/redoc"
                  target="_blank"
                >
                  ReDoc
                </v-btn>
                <v-btn
                  prepend-icon="mdi-code-json"
                  variant="tonal"
                  href="/openapi.json"
                  target="_blank"
                >
                  OpenAPI JSON
                </v-btn>
              </div>

              <v-divider class="my-4" />

              <h3 class="text-subtitle-2 mb-3">Ключевые эндпоинты</h3>
              <v-table density="compact">
                <thead>
                  <tr>
                    <th>Метод</th>
                    <th>Путь</th>
                    <th>Описание</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="ep in apiEndpoints" :key="ep.path">
                    <td>
                      <v-chip :color="methodColor(ep.method)" size="x-small" variant="flat">
                        {{ ep.method }}
                      </v-chip>
                    </td>
                    <td><code class="text-caption">{{ ep.path }}</code></td>
                    <td class="text-caption">{{ ep.description }}</td>
                  </tr>
                </tbody>
              </v-table>
            </SlmsCard>
          </div>

          <!-- Горячие клавиши / шпаргалка -->
          <div :id="'section-cheatsheet'" class="doc-section mb-8">
            <h2 class="text-h6 mb-4 d-flex align-center gap-2">
              <v-icon color="primary">mdi-keyboard</v-icon>
              Шпаргалка по командам
            </h2>

            <v-row>
              <v-col
                v-for="group in cheatsheetGroups"
                :key="group.title"
                cols="12" md="6"
              >
                <SlmsCard rounded="lg">
                  <v-card-title class="text-body-2 font-weight-bold pa-4 pb-2">
                    {{ group.title }}
                  </v-card-title>
                  <v-card-text class="pa-4 pt-2">
                    <v-table density="compact">
                      <tbody>
                        <tr v-for="item in group.items" :key="item.cmd">
                          <td>
                            <code class="text-caption">{{ item.cmd }}</code>
                          </td>
                          <td class="text-caption text-medium-emphasis">{{ item.desc }}</td>
                        </tr>
                      </tbody>
                    </v-table>
                  </v-card-text>
                </SlmsCard>
              </v-col>
            </v-row>
          </div>
        </v-col>
      </v-row>

      <!-- Snackbar для copy -->
      <v-snackbar v-model="snackbarVisible" timeout="2000" color="success" location="bottom end">
        <v-icon start>mdi-check</v-icon>
        Скопировано в буфер обмена
      </v-snackbar>
    </v-container>
  </SlmsAppLayout>
</template>

<script setup lang="ts">
import { ref, computed } from "vue";
import SlmsAppLayout from "@/components/SlmsAppLayout.vue";
import SlmsBtn from "@/components/SlmsBtn.vue";
import SlmsCard from "@/components/SlmsCard.vue";
import { useLogout } from "@/composables/useLogout";

const { logout: authLogout } = useLogout();

const searchQuery = ref('')
const selectedCategory = ref('all')
const quickStartStep = ref(1)
const snackbarVisible = ref(false)
const activeSection = ref('quick-start')

const categories = [
  { label: 'Все', value: 'all', icon: 'mdi-apps' },
  { label: 'Старт', value: 'quick-start', icon: 'mdi-rocket-launch' },
  { label: 'FAQ', value: 'faq', icon: 'mdi-help-circle' },
  { label: 'API', value: 'api', icon: 'mdi-api' },
  { label: 'Обучение', value: 'training', icon: 'mdi-school' },
]

const sections = [
  { id: 'quick-start', title: 'Быстрый старт', icon: 'mdi-rocket-launch', category: 'quick-start' },
  { id: 'faq', title: 'FAQ', icon: 'mdi-frequently-asked-questions', category: 'faq' },
  { id: 'training', title: 'Программа обучения', icon: 'mdi-school', category: 'training' },
  { id: 'api', title: 'API Reference', icon: 'mdi-api', category: 'api' },
  { id: 'cheatsheet', title: 'Шпаргалка', icon: 'mdi-keyboard', category: 'all' },
]

const filteredSections = computed(() => {
  const q = searchQuery.value.toLowerCase()
  return sections.filter(s => {
    const matchCat = selectedCategory.value === 'all' || s.category === selectedCategory.value || s.category === 'all'
    const matchQ = !q || s.title.toLowerCase().includes(q)
    return matchCat && matchQ
  })
})

// ── FAQ ──────────────────────────────────────────────────────────────────────
interface FaqItem {
  id: string
  question: string
  answer: string
  example?: string
  tags: string[]
}

const faqItems: FaqItem[] = [
  {
    id: 'faq-1',
    question: 'Как подключить СДО Mirapolis?',
    answer: 'Перейдите в Администрирование → Подключения → Добавить подключение СДО. Укажите базовый URL, App ID и секрет. Нажмите «Тест подключения».',
    tags: ['сдо', 'mirapolis', 'подключение'],
  },
  {
    id: 'faq-2',
    question: 'Сценарий завершился с ошибкой. Что делать?',
    answer: 'Откройте Журнал сценариев, найдите запуск и нажмите на него. Детали ошибки отображаются внизу. Используйте AI-помощник #3 «Execution Copilot» для диагностики.',
    tags: ['ошибка', 'сценарий', 'диагностика'],
  },
  {
    id: 'faq-3',
    question: 'Как импортировать робота из Robin?',
    answer: 'Перейдите в Оркестратор → Импорт Робин. Загрузите файл .itrobot или .rfs. Система оценит совместимость и сгенерирует Python-код. Роботы со score ≥70% сохраняются автоматически.',
    tags: ['robin', 'робин', 'импорт'],
  },
  {
    id: 'faq-4',
    question: 'Как создать сценарий без написания кода?',
    answer: 'Используйте Визуальный конструктор (Оркестратор → Конструктор). Перетащите блоки шагов на холст, настройте каждый шаг в правой панели. Python-код генерируется автоматически.',
    tags: ['конструктор', 'визуальный', 'no-code'],
  },
  {
    id: 'faq-5',
    question: 'Что такое Compatibility Score при импорте Robin?',
    answer: 'Оценка от 0 до 100%, показывающая насколько действия робота поддерживаются SmartLMS. ≥90% — высокая совместимость, 70-89% — средняя (частичная автоматизация), <70% — требует ручной доработки.',
    tags: ['robin', 'совместимость', 'score'],
  },
  {
    id: 'faq-6',
    question: 'Как ограничить параллельное выполнение браузерных сценариев?',
    answer: 'В Настройках найдите параметр «Оркестратор: максимум параллельных браузеров». По умолчанию 3. Для production рекомендуется 5-10 (зависит от RAM сервера: ~3GB на экземпляр).',
    tags: ['оркестратор', 'браузер', 'параллельность'],
    example: 'MAX_CONCURRENT_BROWSERS=5  # в .env или через Настройки',
  },
  {
    id: 'faq-7',
    question: 'Как настроить AI-помощников?',
    answer: 'В Администрирование → Настройки включите «AI-помощники включены», выберите провайдер LLM (Ollama, OpenAI-совместимый, DeepSeek и др.) и укажите URL/ключи в форме — значения хранятся в БД, не в .env. Для Ollama локально запустите ollama serve. Для Browser Agent установите pip install "smartlms[browser-ai]".',
    tags: ['ai', 'ollama', 'помощник'],
    example: 'Настройки → AI / LLM → AI-помощники включены = да, провайдер = ollama, Ollama URL = http://localhost:11434',
  },
  {
    id: 'faq-8',
    question: 'Как экспортировать/импортировать сценарий между серверами?',
    answer: 'В каталоге сценариев нажмите «⋮» → «Экспорт». Скачается .smartscenario файл (ZIP). Для импорта перейдите в Оркестратор → Библиотека → «Импорт файла».',
    tags: ['экспорт', 'импорт', 'перенос'],
  },
]

const filteredFAQ = computed(() => {
  const q = searchQuery.value.toLowerCase()
  if (!q) return faqItems
  return faqItems.filter(f =>
    f.question.toLowerCase().includes(q) ||
    f.answer.toLowerCase().includes(q) ||
    f.tags.some(t => t.includes(q))
  )
})

// ── Программа обучения ───────────────────────────────────────────────────────
const trainingModules = [
  {
    id: 1,
    title: 'Модуль 1: Основы (2 ч)',
    icon: 'mdi-flag-checkered',
    duration: '2 ч',
    complete: false,
    labs: ['Первый вход и настройка профиля', 'Запуск сценария «Экспорт сертификатов»', 'Просмотр журнала запусков'],
  },
  {
    id: 2,
    title: 'Модуль 2: Robin-роботы (3 ч)',
    icon: 'mdi-robot-outline',
    duration: '3 ч',
    complete: false,
    labs: ['Импорт простого Robin-робота', 'Анализ compatibility report', 'Запуск в headed-режиме', 'Отладка робота с низким score'],
  },
  {
    id: 3,
    title: 'Модуль 3: Конструктор (4 ч)',
    icon: 'mdi-puzzle-plus-outline',
    duration: '4 ч',
    complete: false,
    labs: ['Сценарий «Hello World»', 'Условная логика', 'Работа с Excel-файлами', 'API-вызовы к Mirapolis'],
  },
  {
    id: 4,
    title: 'Модуль 4: Рекордер (3 ч)',
    icon: 'mdi-record-circle-outline',
    duration: '3 ч',
    complete: false,
    labs: ['Запись навигации по Mirapolis', 'Запись заполнения формы', 'Анализ структуры страницы', 'Сохранение и запуск записи'],
  },
  {
    id: 5,
    title: 'Модуль 5: Оркестратор (2 ч)',
    icon: 'mdi-sitemap',
    duration: '2 ч',
    complete: false,
    labs: ['Запуск batch из 5 сценариев', 'Управление приоритетами', 'Отмена и перезапуск задач', 'VNC-просмотр headed-сценариев'],
  },
  {
    id: 6,
    title: 'Модуль 6: AI-помощники (2 ч)',
    icon: 'mdi-brain',
    duration: '2 ч',
    complete: false,
    labs: ['Scenario Generator', 'Browser Agent на естественном языке', 'Troubleshooter — анализ ошибок'],
  },
]

// ── API Endpoints ─────────────────────────────────────────────────────────────
const apiEndpoints = [
  { method: 'POST', path: '/api/auth/login', description: 'Аутентификация, получение JWT' },
  { method: 'GET',  path: '/api/scenarios', description: 'Каталог сценариев' },
  { method: 'POST', path: '/api/scenarios/{slug}/start', description: 'Запуск сценария' },
  { method: 'GET',  path: '/api/scenario-runs', description: 'Журнал запусков' },
  { method: 'GET',  path: '/api/scenario-runs/{id}/stream', description: 'SSE прогресс' },
  { method: 'POST', path: '/api/assistant/browser-agent', description: 'Browser Agent (#8)' },
  { method: 'POST', path: '/api/scenarios/builder/save', description: 'Сохранение визуального сценария' },
  { method: 'POST', path: '/api/robin/import/validate', description: 'Robin: валидация без сохранения' },
  { method: 'POST', path: '/api/robin/import', description: 'Robin: импорт и транспиляция' },
  { method: 'GET',  path: '/api/robin/import', description: 'Robin: история импортов' },
  { method: 'GET',  path: '/api/scenarios/marketplace', description: 'Пакеты сценариев (scenario_definitions)' },
  { method: 'GET',  path: '/api/scenarios/export/{slug}', description: 'Экспорт .smartscenario (ZIP)' },
  { method: 'POST', path: '/api/scenarios/import', description: 'Импорт .smartscenario' },
  { method: 'POST', path: '/api/orchestrator/submit', description: 'Оркестратор: постановка (заголовок Idempotency-Key — дедуп)' },
  { method: 'POST', path: '/api/orchestrator/submit/batch', description: 'Оркестратор: пакет (parallel|sequential|parallel_then; chord — env)' },
  { method: 'GET',  path: '/api/orchestrator/runs', description: 'Оркестратор: тикеты (Redis + Celery)' },
  { method: 'GET',  path: '/api/orchestrator/health', description: 'Оркестратор: Redis, очередь, SLA (порог и число зависших queued)' },
  { method: 'GET',  path: '/api/orchestrator/history', description: 'Оркестратор: журнал orchestrator_runs' },
  { method: 'POST', path: '/api/recorder/sessions/start', description: 'Рекордер: старт сессии Playwright' },
  { method: 'GET',  path: '/api/recorder/sessions/{id}/stream', description: 'Рекордер: SSE шагов записи' },
  { method: 'GET',  path: '/api/metrics', description: 'Prometheus-метрики' },
  { method: 'GET',  path: '/api/admin/monitoring/orchestrator-stats', description: 'Статистика оркестратора' },
]

function methodColor(method: string): string {
  const map: Record<string, string> = { GET: 'success', POST: 'primary', PUT: 'warning', DELETE: 'error', PATCH: 'info' }
  return map[method] || 'default'
}

// ── Шпаргалка ─────────────────────────────────────────────────────────────────
const cheatsheetGroups = [
  {
    title: 'Управление Docker',
    items: [
      { cmd: 'npm start', desc: 'Полный стек из корня репозитория (compose + UI)' },
      { cmd: 'docker compose -f smartlms/docker-compose.yml up -d', desc: 'Запуск без npm (из корня репо)' },
      { cmd: 'docker compose -f smartlms/docker-compose.yml logs -f api', desc: 'Логи API' },
      { cmd: 'docker compose -f smartlms/docker-compose.yml restart worker', desc: 'Перезапуск Celery worker' },
      { cmd: 'docker compose -f smartlms/docker-compose.yml ps', desc: 'Статус сервисов' },
    ],
  },
  {
    title: 'Celery',
    items: [
      { cmd: 'celery -A app.celery_app inspect active', desc: 'Активные задачи' },
      { cmd: 'celery -A app.celery_app purge', desc: 'Очистить очередь' },
      { cmd: 'celery -A app.celery_app status', desc: 'Статус воркеров' },
    ],
  },
  {
    title: 'Ollama',
    items: [
      { cmd: 'ollama pull llama3', desc: 'Скачать модель' },
      { cmd: 'ollama list', desc: 'Список моделей' },
      { cmd: 'ollama serve', desc: 'Запустить сервер' },
    ],
  },
  {
    title: 'Бекапы',
    items: [
      { cmd: './scripts/backup.sh', desc: 'Полный бекап' },
      { cmd: 'python scripts/disaster_recovery.py --partial', desc: 'Частичное восстановление' },
      { cmd: 'python scripts/migrate_robin_robots.py --dry-run', desc: 'Тест миграции Robin' },
    ],
  },
]

// ── Утилиты ───────────────────────────────────────────────────────────────────
async function copyToClipboard(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text)
    snackbarVisible.value = true
  } catch {
    // fallback
    const el = document.createElement('textarea')
    el.value = text
    document.body.appendChild(el)
    el.select()
    document.execCommand('copy')
    document.body.removeChild(el)
    snackbarVisible.value = true
  }
}

function scrollToSection(id: string): void {
  activeSection.value = id
  const el = document.getElementById(`section-${id}`)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<style scoped>
.sticky-nav {
  position: sticky;
  top: 80px;
  max-height: calc(100vh - 100px);
  overflow-y: auto;
}

.doc-section {
  scroll-margin-top: 80px;
}

.slms-code-block {
  background: rgba(0, 0, 0, 0.06);
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

.v-theme--dark .slms-code-block {
  background: rgba(255, 255, 255, 0.08);
}
</style>
