<template>
  <div v-if="scenario" class="scenario-run-form">
    <template v-if="scenario.slug === 'delete-loaded-files'">
      <v-file-input
        label="Excel (.xlsx) с ID в первом столбце"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-2"
        @update:model-value="r.onFileDelete"
      />
      <SlmsBtn variant="tonal" class="mb-4 me-2" :disabled="!r.lastUploadedDeleteFileId" @click="r.extractDeleteIds">
        Извлечь ID из файла
      </SlmsBtn>
    </template>

    <template v-else-if="scenario.slug === 'set-content-current'">
      <v-file-input
        label="Excel с ID контента (первый столбец)"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-2"
        @update:model-value="r.onFileContent"
      />
      <SlmsBtn variant="tonal" class="mb-4 me-2" :disabled="!r.lastUploadedContentFileId" @click="r.extractContentIds">
        Извлечь ID из файла
      </SlmsBtn>
    </template>

    <template v-else-if="scenario.slug === 'analyze-login-export'">
      <v-file-input
        label="CSV / TXT выгрузки логов"
        accept=".csv,.txt,text/csv,text/plain"
        density="compact"
        show-size
        prepend-icon="mdi-file-document-outline"
        class="mb-4"
        @update:model-value="r.onFileLoginLog"
      />
    </template>

    <template v-else-if="scenario.slug === 'persons-import-from-file'">
      <v-file-input
        label="Excel (.xlsx) — заголовок + строки пользователей"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-4"
        @update:model-value="r.onFilePersonsImport"
      />
    </template>

    <template v-else-if="scenario.slug === 'roles-import-from-file'">
      <v-file-input
        label="Excel (.xlsx) — роли по строкам"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-4"
        @update:model-value="r.onFileRolesImport"
      />
    </template>

    <template v-else-if="scenario.slug === 'install-courses-simple'">
      <v-file-input
        label="Excel (.xlsx) — шаблон Техучеба (столбцы B–N)"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-4"
        @update:model-value="r.onFileInstallSimpleExcel"
      />
      <v-file-input
        label="Zip — SCORM-пакеты и обложки (необязательно при указании папки на сервере)"
        accept=".zip"
        density="compact"
        show-size
        prepend-icon="mdi-folder-zip"
        class="mb-3"
        @update:model-value="r.onFileInstallSimpleZip"
      />
      <p class="text-body-2 text-medium-emphasis mb-4">
        Загрузите zip с пакетами SCORM и обложками или укажите путь к папке на сервере API ниже.
      </p>
    </template>

    <template v-else-if="scenario.slug === 'install-courses-folder'">
      <p class="text-body-2 text-medium-emphasis mb-3">
        <strong>Robin INSTALL</strong>: Excel всегда в одной папке с SCORM и обложками. Выберите папку на этом ПК (файлы
        скопируются на сервер API) или укажите путь к каталогу на сервере, если пакеты уже там.
      </p>
      <input
        ref="installFolderPackagesFolderInput"
        type="file"
        class="d-none"
        webkitdirectory
        multiple
        @change="r.onInstallFolderPackagesFolderChange"
      >
      <div class="d-flex flex-wrap align-center ga-3 mb-3">
        <SlmsBtn variant="tonal" @click="openInstallFolderPackagesFolderPicker">
          Выбрать папку с пакетами и Excel на этом ПК
        </SlmsBtn>
        <span v-if="r.installFolderBundleSummary" class="text-body-2 text-medium-emphasis">
          {{ r.installFolderBundleSummary }}
        </span>
      </div>
      <v-text-field
        :model-value="String(r.installFolderForm.content_folder ?? '')"
        label="Или путь к папке на сервере API (если файлы уже на машине с backend)"
        density="compact"
        hide-details="auto"
        class="mb-3"
        @update:model-value="r.patchInstallFolderServerPath"
      />
      <v-select
        v-if="r.installFolderExcelPaths.length > 0"
        :model-value="String(r.installFolderForm.excel_filename ?? '')"
        :items="r.installFolderExcelPaths"
        label="Файл Excel в выбранной папке"
        density="compact"
        hide-details="auto"
        class="mb-3"
        @update:model-value="
          r.setForm('install-courses-folder', { ...r.installFolderForm, excel_filename: $event })
        "
      />
      <v-text-field
        v-else
        :model-value="String(r.installFolderForm.excel_filename ?? '')"
        label="Имя файла Excel в папке (тот же каталог, что SCORM)"
        density="compact"
        hide-details="auto"
        class="mb-4"
        @update:model-value="
          r.setForm('install-courses-folder', { ...r.installFolderForm, excel_filename: $event })
        "
      />
    </template>

    <template v-else-if="scenario.slug === 'install-courses-full'">
      <v-file-input
        label="Excel (.xlsx) — расширенный шаблон (B–Y, AA)"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-2"
        @update:model-value="r.onFileInstallFullExcel"
      />
      <v-file-input
        label="Zip — SCORM, обложки, файлы для КДК"
        accept=".zip,application/zip"
        density="compact"
        show-size
        prepend-icon="mdi-folder-zip"
        class="mb-4"
        @update:model-value="r.onFileInstallFullZip"
      />
    </template>

    <template v-else-if="scenario.slug === 'upload-courses-browser'">
      <v-file-input
        label="Excel (.xlsx) — как в Robin «Загрузка курсов в СДО v2» (A,C,F,J,N,O; Q — выход)"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-2"
        @update:model-value="r.onFileUploadBrowserExcel"
      />
      <input
        ref="uploadBrowserPackagesFolderInput"
        type="file"
        class="d-none"
        webkitdirectory
        multiple
        @change="onUploadBrowserPackagesFolderChange"
      >
      <div class="d-flex flex-wrap align-center ga-3 mb-2">
        <SlmsBtn variant="tonal" @click="openUploadBrowserPackagesFolderPicker">
          Выбрать папку с пакетами на этом ПК
        </SlmsBtn>
        <span v-if="r.uploadBrowserFolderSummary" class="text-body-2 text-medium-emphasis">
          {{ r.uploadBrowserFolderSummary }}
        </span>
      </div>
      <v-expansion-panels variant="accordion" class="mb-4">
        <v-expansion-panel title="Другой стенд: URL раздела контента">
          <v-expansion-panel-text>
            <v-text-field
              :model-value="String(r.uploadBrowserForm.content_root_url ?? '')"
              label="URL страницы контента (как Web.Navigate в .itrobot перед «Импортировать курс»)"
              density="compact"
              hide-details="auto"
              class="mb-2"
              @update:model-value="r.patchUploadBrowserForm({ content_root_url: $event })"
            />
            <p class="text-caption text-medium-emphasis">
              По умолчанию зашит адрес из эталонного робота (sdo-test). Для своего Mirapolis вставьте полный URL из
              браузера после перехода в нужный раздел.
            </p>
          </v-expansion-panel-text>
        </v-expansion-panel>
      </v-expansion-panels>
      <p class="text-body-2 text-medium-emphasis mb-4">
        Путь вида <code class="text-caption">C:\…</code> в поле ниже проверяется на <strong>сервере</strong> API, а не на вашем ПК.
        Обычно пакеты выбирают кнопкой выше: при запуске они <strong>в фоне</strong> отправляются на API, затем стартует Celery/Playwright.
        Либо укажите каталог на диске сервера, если worker видит тот же путь. Зависимости:
        <code class="text-caption">pip install &quot;.[browser]&quot;</code>
        и
        <code class="text-caption">playwright install chromium</code>.
      </p>
    </template>

    <ScenarioFormRenderer
      :schema="scenario.parameters_schema"
      :model-value="r.formFor(scenario.slug)"
      @update:model-value="r.setForm(scenario.slug, $event)"
    />

    <!-- Credential overrides for SDO-connected scenarios -->
    <v-expansion-panels
      v-if="scenario.sdo_usage === 'required'"
      variant="accordion"
      class="mb-4"
    >
      <v-expansion-panel title="Учётные данные СДО (переопределение)">
        <v-expansion-panel-text>
          <v-row dense>
            <v-col cols="12" sm="6">
              <v-text-field
                :model-value="String(r.formFor(scenario.slug).appid_override ?? '')"
                label="App ID"
                density="compact"
                hide-details="auto"
                @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), appid_override: $event })"
              />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field
                :model-value="String(r.formFor(scenario.slug).secretkey_override ?? '')"
                label="Secret key"
                density="compact"
                hide-details="auto"
                type="password"
                @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), secretkey_override: $event })"
              />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field
                :model-value="String(r.formFor(scenario.slug).web_login_override ?? '')"
                label="Веб-логин"
                density="compact"
                hide-details="auto"
                @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), web_login_override: $event })"
              />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field
                :model-value="String(r.formFor(scenario.slug).web_password_override ?? '')"
                label="Веб-пароль"
                density="compact"
                hide-details="auto"
                type="password"
                @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), web_password_override: $event })"
              />
            </v-col>
          </v-row>
          <p class="text-caption text-medium-emphasis mt-2 mb-0">
            Если заполнены — используются вместо значений из подключения СДО. Поля автоматически заполняются при выборе подключения.
          </p>
        </v-expansion-panel-text>
      </v-expansion-panel>
    </v-expansion-panels>

    <template v-if="scenario.slug === 'delete-loaded-files'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunDelete" @click="r.runDelete">
          Удалить файлы
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'set-content-current'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunSet" @click="r.runSetContent">
          Установить текущую версию
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'user-groups-change'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunGroups" @click="r.runUserGroups">
          Выполнить PUT
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'ucpk-measure-tests'">
      <v-file-input
        label="Файл реестра (.xlsx) — загрузится в хранилище, UUID подставится в форму"
        accept=".xlsx,.xlsm"
        density="compact"
        show-size
        prepend-icon="mdi-file-excel"
        class="mb-4"
        @update:model-value="r.onFileUcpkReestr"
      />
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunUcpk" @click="r.runUcpk">
          Запустить УЦПК
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'assign-arhan-roles'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunArhan" @click="r.runArhan">
          Назначить роли
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'extend-measure-end'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunExtend" @click="r.runExtendMeasure">
          Продлить мероприятия
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'analyze-login-export'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunAnalyze" @click="r.runAnalyzeLoginExport">
          Разобрать файл
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'change-rd-web-password'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunRdPw" @click="r.runChangeRdPw">
          Сменить пароли
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'archive-persons-from-report'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunArchive" @click="r.runArchiveFromReport">
          Архивировать из отчёта
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'rpa-robin-run'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="error" :loading="runBusy" :disabled="!r.canRunRobin" @click="r.runRpaRobin">
          Запустить РПА-РОБИН
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'measure-enroll'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunEnroll" @click="r.runMeasureEnroll">
          {{ r.enrollForm.unenroll ? "Снять с мероприятия" : "Записать на мероприятие" }}
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'report-fetch'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunReportFetch" @click="r.runReportFetch">
          Получить данные отчёта
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'persons-import-from-file'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <div class="d-flex ga-3 flex-wrap">
          <SlmsBtn
            color="primary"
            variant="tonal"
            :loading="runBusy"
            :disabled="!r.canRunPersonsImport"
            @click="r.runPersonsImport(true)"
          >
            Dry-run (preview)
          </SlmsBtn>
          <SlmsBtn
            color="primary"
            :loading="runBusy"
            :disabled="!r.canRunPersonsImport"
            @click="r.runPersonsImport(false)"
          >
            Импортировать
          </SlmsBtn>
        </div>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'certificates-export'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunCertExport" @click="r.runCertExport">
          Выгрузить сертификаты
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'person-groups-export'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunPgExport" @click="r.runPgExport">
          Выгрузить группы
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'measure-progress-export'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn color="primary" :loading="runBusy" :disabled="!r.canRunMpExport" @click="r.runMpExport">
          Получить прогресс
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'roles-import-from-file'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <div class="d-flex ga-3 flex-wrap">
          <SlmsBtn
            color="primary"
            variant="tonal"
            :loading="runBusy"
            :disabled="!r.canRunRolesImport"
            @click="r.runRolesImport(true)"
          >
            Dry-run
          </SlmsBtn>
          <SlmsBtn
            color="primary"
            :loading="runBusy"
            :disabled="!r.canRunRolesImport"
            @click="r.runRolesImport(false)"
          >
            Применить роли
          </SlmsBtn>
        </div>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'install-courses-simple'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn
          color="primary"
          :loading="runBusy"
          :disabled="!r.canRunInstallSimple"
          @click="r.runInstallCoursesSimple"
        >
          Установить курсы (Техучеба)
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'install-courses-folder'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <div class="d-flex flex-wrap align-center ga-3 mb-2">
          <SlmsBtn
            color="primary"
            :loading="runBusy"
            :disabled="!r.canRunInstallFolder"
            @click="r.runInstallCoursesFolder"
          >
            Установить курсы из папки (Robin INSTALL)
          </SlmsBtn>
        </div>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'install-courses-full'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn
          color="primary"
          :loading="runBusy"
          :disabled="!r.canRunInstallFull"
          @click="r.runInstallCoursesFull"
        >
          Установить курсы (расширенный)
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>

    <template v-else-if="scenario.slug === 'upload-courses-browser'">
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn
          color="primary"
          variant="tonal"
          :disabled="!r.canRunUploadBrowser"
          :loading="runBusy"
          @click="r.runUploadCoursesBrowser"
        >
          Запустить в фоне (Celery / Playwright)
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>
    <template v-else>
      <p class="text-body-2 text-medium-emphasis mb-3">
        Универсальный запуск динамического сценария. Для Robin-роботов можно выбрать папку с файлами на этом ПК
        (она загрузится на API) или указать путь к папке на сервере.
      </p>
      <input
        ref="dynamicPackagesFolderInput"
        type="file"
        class="d-none"
        webkitdirectory
        multiple
        @change="onDynamicPackagesFolderChange"
      >
      <div class="d-flex flex-wrap align-center ga-3 mb-3">
        <SlmsBtn variant="tonal" @click="openDynamicPackagesFolderPicker">
          Выбрать папку с файлами на этом ПК
        </SlmsBtn>
        <span v-if="r.dynamicBundleSummary" class="text-body-2 text-medium-emphasis">
          {{ r.dynamicBundleSummary }}
        </span>
      </div>
      <v-text-field
        :model-value="String(r.formFor(scenario.slug).content_folder ?? '')"
        label="Или путь к папке на сервере API"
        density="compact"
        hide-details="auto"
        class="mb-3"
        @update:model-value="r.patchDynamicServerPath"
      />
      <v-select
        v-if="r.dynamicExcelPaths.length > 0"
        :model-value="String(r.formFor(scenario.slug).excel_filename ?? '')"
        :items="r.dynamicExcelPaths"
        label="Файл Excel в выбранной папке"
        density="compact"
        hide-details="auto"
        class="mb-3"
        @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), excel_filename: $event })"
      />
      <v-checkbox
        :model-value="r.formFor(scenario.slug).dry_run === true"
        hide-details
        density="compact"
        label="Dry-run (без браузера, только лог шагов)"
        class="mb-1"
        @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), dry_run: $event })"
      />
      <v-checkbox
        :model-value="r.formFor(scenario.slug).debug_screenshots === true"
        hide-details
        density="compact"
        label="Скриншоты после каждого действия"
        class="mb-3"
        @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), debug_screenshots: $event })"
      />
      <v-select
        :model-value="String(r.formFor(scenario.slug).execution_mode ?? 'auto')"
        :items="[
          { title: 'Авто (как на сервере)', value: 'auto' },
          { title: 'Headless', value: 'headless' },
          { title: 'С окном (headed)', value: 'headed' },
        ]"
        item-title="title"
        item-value="value"
        label="Режим окна"
        density="compact"
        hide-details="auto"
        class="mb-4"
        @update:model-value="r.setForm(scenario.slug, { ...r.formFor(scenario.slug), execution_mode: $event })"
      />
      <ScenarioOrchestratorActionBar
        :scenario-slug="scenario.slug"
        :schedule-payload="schedulePayload"
        :menu-disabled="!r.canSubmitToOrchestrator"
        @orchestrator="r.submitToOrchestrator"
        @schedule-created="onScheduleCreated"
      >
        <SlmsBtn
          color="primary"
          :loading="runBusy"
          :disabled="!r.canRunDynamic"
          @click="r.runDynamicScenario"
        >
          Запустить сценарий
        </SlmsBtn>
      </ScenarioOrchestratorActionBar>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, inject, ref } from "vue";

import SlmsBtn from "@/components/SlmsBtn.vue";
import ScenarioFormRenderer from "@/components/ScenarioFormRenderer.vue";
import ScenarioOrchestratorActionBar from "@/components/scenarios/ScenarioOrchestratorActionBar.vue";
import { scenarioRunnerInjectionKey } from "@/composables/scenarioRunnerInjection";
import type { Scenario } from "@/types/scenario";

const props = defineProps<{
  scenario: Scenario | null;
}>();

const r = inject(scenarioRunnerInjectionKey)!;
const runBusy = computed(() => r.runningSlug === props.scenario?.slug);
const schedulePayload = computed(() => {
  const p = r.buildOrchestratorScenarioBody();
  return p?.body ?? {};
});

function onScheduleCreated() {
  r.snack.open = true;
  r.snack.text = "Расписание создано. См. Администрирование → Мониторинг → Расписания.";
  r.snack.color = "success";
}

const uploadBrowserPackagesFolderInput = ref<HTMLInputElement | null>(null);
const installFolderPackagesFolderInput = ref<HTMLInputElement | null>(null);
const dynamicPackagesFolderInput = ref<HTMLInputElement | null>(null);

function openUploadBrowserPackagesFolderPicker() {
  uploadBrowserPackagesFolderInput.value?.click();
}

function openInstallFolderPackagesFolderPicker() {
  installFolderPackagesFolderInput.value?.click();
}

function openDynamicPackagesFolderPicker() {
  dynamicPackagesFolderInput.value?.click();
}

async function onUploadBrowserPackagesFolderChange(ev: Event) {
  const el = ev.target as HTMLInputElement;
  const list = el.files;
  if (list?.length) r.onUploadBrowserPackagesFolder(list);
  el.value = "";
}

async function onDynamicPackagesFolderChange(ev: Event) {
  await r.onDynamicPackagesFolderChange(ev);
}
</script>
