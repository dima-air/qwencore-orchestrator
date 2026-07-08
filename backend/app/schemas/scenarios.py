"""
@file: scenarios.py
@description: Схемы запуска сценариев.
@created: 2026-03-24
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class SdoCredentialOverridesMixin(BaseModel):
    """Опциональные переопределения учётных данных СДО (поверх SdoConnection)."""

    appid_override: str | None = Field(default=None, max_length=128)
    secretkey_override: str | None = Field(default=None, max_length=512)
    web_login_override: str | None = Field(default=None, max_length=256)
    web_password_override: str | None = Field(default=None, max_length=512)

    @field_validator(
        "appid_override", "secretkey_override", "web_login_override", "web_password_override",
        mode="before",
    )
    @classmethod
    def _empty_str_overrides(cls, v: object) -> str | None:
        if v is None or v == "":
            return None
        s = str(v).strip()
        return s if s else None


class ScenarioGuide(BaseModel):
    """Тексты для UI: markdown допускается в prerequisites / steps / warnings."""

    summary: str = ""
    prerequisites: str = ""
    steps: str = ""
    warnings: str = ""


TargetSystem = Literal["mirapolis", "multi", "espp", "rd_web", "files"]

UploadCoursesBrowserExcelLayout = Literal[
    "interface_rpa",
    "install_simple",
    "install_simple_by_filename",
]


class ScenarioListItem(BaseModel):
    slug: str
    title: str
    description: str
    parameters_schema: dict[str, Any]
    category: Literal["content", "measures", "users", "reports", "infra", "orchestrator"] = (
        "content"
    )
    scenario_type: Literal["api", "browser", "hybrid"] = "api"
    sdo_usage: Literal["required", "optional", "none"]
    catalog_risk: Literal["info", "warning", "high"] = "info"
    guide: ScenarioGuide
    target_system: TargetSystem = Field(
        default="mirapolis",
        description="Целевая система для группировки в каталоге (Mirapolis, RD Web, файлы и т.д.).",
    )
    source: str | None = Field(
        default=None,
        description="Источник определения (builder, robin_import, …); только для сценариев из БД.",
    )
    execution_config: dict[str, Any] | None = Field(
        default=None,
        description="USS: настройки выполнения (timeout, retry, очередь) из scenario_definitions.",
    )
    connection_requirements: list[dict[str, Any]] | dict[str, Any] | None = Field(
        default=None,
        description="USS: требуемые подключения (sdo, espp, …).",
    )
    compatibility_spec: dict[str, Any] | None = Field(
        default=None,
        description="USS: совместимость (smartlms_min, features_required).",
    )
    security_policy: dict[str, Any] | None = Field(
        default=None,
        description="USS: политика безопасности (роль, аудит).",
    )
    artifacts_spec: dict[str, Any] | None = Field(
        default=None,
        description="USS: ожидаемые выходные артефакты.",
    )


class ScenarioMarketplaceItem(BaseModel):
    """Запись ``scenario_definitions`` для библиотеки пакетов / экспорта .smartscenario."""

    slug: str
    title: str
    version: str
    scenario_type: str
    category: str
    source: str
    updated_at: str


class DeleteLoadedFilesRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    file_ids: list[int] = Field(..., min_length=1, max_length=2000)
    confirm_irreversible: bool = Field(
        default=False,
        description="Должно быть True: без этого удаление не запускается",
    )


class SetContentCurrentRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    content_ids: list[int] = Field(..., min_length=1, max_length=500)


class UserGroupsChangeRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    group_ids: list[int] = Field(..., min_length=1, max_length=500)
    ugrshowsubgroup: str = Field(default="2", max_length=16)
    ugrshowcatastile: str = Field(default="1", max_length=16)


class UcpkMeasureTestsRequest(SdoCredentialOverridesMixin):
    """Создание мероприятий из Excel в медиа-папке (УЦПК / Doc/УЦПК/tests.py)."""

    sdo_connection_id: uuid.UUID
    reestr_stored_file_id: uuid.UUID = Field(
        ...,
        description="Файл Excel реестра в хранилище SmartLMS (копия обновляется при обработке)",
    )
    robot_person_id: int = Field(..., ge=1, description="ID физлица-робота (логин/пароль для API и веб)")
    user_group_id: int = Field(..., ge=1, description="ID группы «На загрузку» (mediaUserGroups)")
    user_group_id_itog: int = Field(..., ge=1, description="ID группы «Обработано»")
    user_measure_group_id: int = Field(..., ge=1, description="ID пользовательской группы мероприятий (саморегистрация)")
    reestr_resource_id: int = Field(..., ge=1, description="ID ресурса реестра в СДО для загрузки новой версии")
    end_date_deadline: datetime = Field(
        default_factory=lambda: datetime(2026, 12, 31, 23, 59, 59),
        description="Строки с датой окончания позже этой метки считаются ошибкой (как в legacy УЦПК)",
    )


class AssignArhanRolesRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    person_ids: list[int] = Field(..., min_length=1, max_length=500)
    role_add_id: int = Field(default=2327, ge=1)
    role_remove_id: int = Field(default=28, ge=1)


class ArchivePersonsFromReportRequest(SdoCredentialOverridesMixin):
    """Архивация persons по отчёту (фрагмент Doc/РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ.txt)."""

    sdo_connection_id: uuid.UUID
    report_template_id: int = Field(..., ge=1)
    person_id_column: str = Field(
        default="ID", max_length=64, description="Имя колонки с person id в разобранной строке"
    )
    max_report_rows: int = Field(
        default=500,
        ge=1,
        le=2000,
        description="Сколько строк отчёта (после заголовка) обработать сверху",
    )


class RpaRobinRunRequest(SdoCredentialOverridesMixin):
    """Полный цикл РПА-РОБИН: робот 70 (опционально), СДО, ESPP (опционально)."""

    sdo_connection_id: uuid.UUID
    report_template_id: int = Field(..., ge=1)
    person_id_column: str = Field(default="ID", max_length=64)
    max_report_rows: int = Field(default=500, ge=1, le=2000)
    robot70_enabled: bool = False
    robot70_base_url: str = Field(default="", max_length=512)
    robot_conf_el: str = Field(default="", max_length=256)
    robot_client_ip: str = Field(default="", max_length=64)
    espp_enabled: bool = False
    espp_base_url: str = Field(default="", max_length=512)
    espp_user: str = Field(default="", max_length=128)
    espp_password: str = Field(default="", max_length=256)
    ek_robot: str = Field(default="РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ", max_length=256)
    rro_code: str = Field(default="ЦТС-ПИК-0175", max_length=64)
    assignee: str = Field(
        default="АВТО ТЕХНОЛОГ СДО-АРХ-УВОЛ (AUTO-SDO-ARH-UV)",
        max_length=256,
    )
    job_operation: str = Field(
        default="Вход в Систему дистанционного обучения",
        max_length=256,
    )
    work_time: str = Field(default="00:02", max_length=32)
    mtnk_preset: Literal["production", "test"] = "production"
    espp_delay_seconds: int = Field(default=0, ge=0, le=120)
    verify_tls_external: bool = True


class MeasureEnrollRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    measure_id: int = Field(..., ge=1, description="ID мероприятия в СДО")
    person_ids: list[int] = Field(..., min_length=1, max_length=2000)
    unenroll: bool = Field(default=False, description="True — снять с мероприятия (DELETE)")


class ReportFetchRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    report_template_id: int = Field(..., ge=1)
    max_rows: int = Field(default=2000, ge=1, le=10000)


class PersonsImportFromFileRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    stored_file_id: uuid.UUID
    id_column: str = Field(
        default="",
        max_length=64,
        description=(
            "Имя столбца с personId в Excel. "
            "Если пустое — определяется автоматически (ID/personId/person_id)."
        ),
    )
    max_rows: int = Field(default=2000, ge=1, le=10000)
    dry_run: bool = Field(
        default=False,
        description="Разбор файла без отправки запросов (preview первых 5 строк)",
    )


class MeasureExtensionRow(BaseModel):
    measure_id: int = Field(..., ge=1)
    end_date: date


class ExtendMeasureEndRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    rows: list[MeasureExtensionRow] = Field(..., min_length=1, max_length=300)
    constructor_date_field: str = Field(
        default="constructorfield0eb4c1dbafb94385ada1",
        max_length=160,
        description="Имя поля даты в форме Save content (зависит от инстанса СДО)",
    )


class AnalyzeLoginExportRequest(BaseModel):
    """Разбор выгрузки логов входа (pipe-separated), без доступа к UNC — см. Doc/get_logs.txt."""

    stored_file_id: uuid.UUID = Field(description="UUID файла после POST /api/files (.csv / .txt)")


class ChangeRdWebPasswordRequest(BaseModel):
    """Смена пароля через RD Web password.aspx (аналог Doc/change_robot_password.txt)."""

    rd_password_page_url: str = Field(
        ..., max_length=1024, description="Полный URL страницы .../password.aspx"
    )
    rd_domain: str = Field(
        default="GVC", max_length=64, description="Домен для DomainUserName (DOMAIN\\user)"
    )
    verify_tls: bool = Field(default=True)
    accounts_multiline: str = Field(
        ...,
        min_length=3,
        description="Строки: login<TAB>старый_пароль<TAB>новый_пароль; # — комментарий",
    )
    rd_cookie_domain: str | None = Field(
        default=None,
        max_length=256,
        description="Необязательно: host для cookie TSWAAuthClientSideCookie",
    )
    rd_cookie_value: str | None = Field(
        default=None,
        max_length=512,
        description="Необязательно: значение TSWAAuthClientSideCookie",
    )


class CertificatesExportRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    max_rows: int = Field(default=2000, ge=1, le=10000)
    person_id: int | None = Field(
        default=None,
        ge=1,
        description="Если задан — query personId (если поддерживает стенд)",
    )

    @field_validator("person_id", mode="before")
    @classmethod
    def _empty_person_id(cls, v: object) -> int | None:
        if v is None or v == "":
            return None
        try:
            n = int(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        return None if n < 1 else n


class PersonGroupsExportRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    max_rows: int = Field(default=2000, ge=1, le=10000)


class MeasureProgressExportRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    measure_id: int | None = Field(default=None, ge=1, description="Фильтр measureId (опционально)")
    max_rows: int = Field(default=2000, ge=1, le=10000)
    only_overdue: bool = Field(
        default=False,
        description="Оставить строки с датой дедлайна строго раньше as_of_date",
    )
    deadline_column: str = Field(
        default="",
        max_length=128,
        description="Имя колонки с датой; пусто — эвристика по заголовку",
    )
    as_of_date: date | None = Field(
        default=None,
        description="Дата «на сегодня» для просрочки; None — календарная сегодняшняя дата сервера",
    )

    @field_validator("measure_id", mode="before")
    @classmethod
    def _empty_measure_id(cls, v: object) -> int | None:
        if v is None or v == "":
            return None
        try:
            n = int(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        return None if n < 1 else n

    @field_validator("as_of_date", mode="before")
    @classmethod
    def _empty_as_of_date(cls, v: object) -> date | None:
        if v is None or v == "":
            return None
        return v  # type: ignore[no-any-return]


class RolesImportFromFileRequest(SdoCredentialOverridesMixin):
    sdo_connection_id: uuid.UUID
    stored_file_id: uuid.UUID
    id_column: str = Field(default="", max_length=64)
    role_add_column: str = Field(
        default="", max_length=64, description="Столбец с ID роли «добавить»"
    )
    role_remove_column: str = Field(
        default="", max_length=64, description="Столбец с ID роли «снять»"
    )
    default_role_add_id: int = Field(
        default=2327, ge=0, description="0 — не вызывать add, если нет столбца"
    )
    default_role_remove_id: int = Field(
        default=28, ge=0, description="0 — не вызывать remove, если нет столбца"
    )
    max_rows: int = Field(default=2000, ge=1, le=10000)
    dry_run: bool = False


class InstallCoursesSimpleRequest(SdoCredentialOverridesMixin):
    """Установка курсов из Excel (шаблон Техучеба / INSTALL.itrobot)."""

    sdo_connection_id: uuid.UUID
    excel_stored_file_id: uuid.UUID
    course_assets_zip_stored_file_id: uuid.UUID | None = None
    course_assets_directory: str = Field(
        default="",
        max_length=4096,
        description="Путь к каталогу на сервере API с SCORM и обложками (альтернатива zip в stored_files)",
    )
    report_template_content_group: int = Field(default=10416, ge=1)
    report_template_measure_group: int = Field(default=10414, ge=1)
    constructor_date_field: str = Field(
        default="constructorfield0eb4c1dbafb94385ada1",
        max_length=160,
    )
    content_valid_until: date | None = Field(
        default=None,
        description="Дата актуальности версии контента (календарь); пусто — как в Robin (+2 года)",
    )
    start_row: int = Field(default=2, ge=1, le=10000)
    skip_if_measure_id: bool = True

    @field_validator("content_valid_until", mode="before")
    @classmethod
    def _empty_content_valid_until(cls, v: object) -> date | None:
        if v is None or v == "":
            return None
        return v  # type: ignore[no-any-return]

    @model_validator(mode="after")
    def _zip_or_assets_dir(self) -> InstallCoursesSimpleRequest:
        z = self.course_assets_zip_stored_file_id
        d = (self.course_assets_directory or "").strip()
        if z is not None and d:
            raise ValueError(
                "Задайте либо course_assets_zip_stored_file_id, либо course_assets_directory, не оба параметра."
            )
        if z is None and not d:
            raise ValueError(
                "Нужен либо загруженный zip (course_assets_zip_stored_file_id), "
                "либо непустой путь course_assets_directory на сервере API."
            )
        return self


class InstallCoursesFullRequest(SdoCredentialOverridesMixin):
    """Расширенная установка (ТУ new): направления, теги, статусы, апробация."""

    sdo_connection_id: uuid.UUID
    excel_stored_file_id: uuid.UUID
    course_assets_zip_stored_file_id: uuid.UUID
    standard_access_schema: bool = True
    report_template_direction: int = Field(default=11040, ge=1)
    report_template_tag: int = Field(default=10395, ge=1)
    report_template_qua: int = Field(default=11435, ge=1)
    report_template_after_approval: int = Field(default=11201, ge=1)
    rubricator_id: str = Field(default="1492", max_length=32)
    notification_choosing_id: str = Field(default="4508", max_length=32)
    survey_id: str = Field(default="3435", max_length=32)
    certificate_choosing_id: str = Field(default="654", max_length=32)
    probation_measure_group_id: int = Field(default=44619, ge=1)
    kdk_base_url: str = Field(default="https://kdk.rzd", max_length=256)
    upload_scorm_filename_alias: str = Field(default="ДКРЭ.zip", max_length=128)
    constructor_date_field: str = Field(
        default="constructorfield0eb4c1dbafb94385ada1",
        max_length=160,
    )
    start_row: int = Field(default=21, ge=1, le=10000)


class InstallCoursesFolderRequest(SdoCredentialOverridesMixin):
    """Установка курсов из папки на сервере API (Robin INSTALL) — тот же Excel, что у install-courses-simple."""

    sdo_connection_id: uuid.UUID
    content_folder: str | None = Field(
        default=None,
        max_length=4096,
        description=(
            "Каталог на машине API: SCORM, обложки и Excel. Альтернатива — scorm_directory_bundle_id после загрузки папки с ПК."
        ),
    )
    scorm_directory_bundle_id: uuid.UUID | None = Field(
        default=None,
        description="Набор файлов после POST /api/files/upload-directory; взаимоисключающе с content_folder.",
    )
    excel_filename: str = Field(
        default="Шаблон для загрузки курсов.xlsx",
        max_length=512,
        description="Имя файла Excel внутри content_folder.",
    )
    start_row: int = Field(default=2, ge=1, le=10000)
    skip_if_measure_id: bool = True
    content_valid_until: date | None = Field(
        default=None,
        description="Дата актуальности контента для Save (пусто — +2 года).",
    )
    constructor_date_field: str = Field(
        default="constructorfield0eb4c1dbafb94385ada1",
        max_length=160,
    )
    report_template_content_group: int = Field(default=10416, ge=1)
    report_template_measure_group: int = Field(default=10414, ge=1)

    @field_validator("content_valid_until", mode="before")
    @classmethod
    def _empty_content_valid_until_folder(cls, v: object) -> date | None:
        if v is None or v == "":
            return None
        return v  # type: ignore[no-any-return]

    @model_validator(mode="after")
    def _folder_source_xor(self) -> InstallCoursesFolderRequest:
        path = (self.content_folder or "").strip()
        bundle = self.scorm_directory_bundle_id
        if path and bundle is not None:
            raise ValueError(
                "Задайте либо путь content_folder на сервере API, либо набор файлов после загрузки папки "
                "(scorm_directory_bundle_id), не оба."
            )
        if not path and bundle is None:
            raise ValueError(
                "Укажите путь к папке на сервере API (content_folder) или загрузите папку с ПК (scorm_directory_bundle_id)."
            )
        return self


# Как в Doc/…/Загрузка курсов в СДО v2.itrobot — Web.Navigate перед «Импортировать курс» (тестовый стенд).
UPLOAD_COURSES_BROWSER_DEFAULT_CONTENT_ROOT_URL = (
    "https://sdo-test.rzd/lmscluster/#&step=1&s=gvmMATpese0MLhjyDeAW&stype=nps&name=%D0%AD%D0%BB%D0%B5%D0%BA%D1%82%D1%80%D0%BE%D0%BD%D0%BD%D1%8B%D0%B5"
    "+%D0%BC%D0%B0%D1%82%D0%B5%D1%80%D0%B8%D0%B0%D0%BB%D1%8B&doaction=Go&id=0&type=gcroot"
)


class UploadCoursesBrowserRequest(SdoCredentialOverridesMixin):
    """Перенос Robin UI «Загрузка курсов в СДО v2» (Интерфейсный RPA): Excel + Playwright."""

    sdo_connection_id: uuid.UUID
    excel_stored_file_id: uuid.UUID
    content_root_url: str = Field(
        default=UPLOAD_COURSES_BROWSER_DEFAULT_CONTENT_ROOT_URL,
        min_length=8,
        max_length=4096,
        description="URL раздела контента после входа (как Web.Navigate в .itrobot перед «Импортировать курс»).",
    )
    scorm_files_directory: str | None = Field(
        default=None,
        max_length=4096,
        description=(
            "Каталог на машине процесса API (не путь с ПК пользователя). Имена файлов — как в столбце «пакет». "
            "Альтернатива: scorm_directory_bundle_id после POST /api/files/upload-directory из UI."
        ),
    )
    scorm_directory_bundle_id: uuid.UUID | None = Field(
        default=None,
        description="Опционально: UUID набора после POST /api/files/upload-directory (если пакеты уже на API без пути ФС).",
    )
    start_row: int = Field(default=2, ge=1, le=10000)
    max_rows: int = Field(default=100, ge=1, le=500)
    excel_layout: UploadCoursesBrowserExcelLayout = Field(
        default="install_simple",
        description=(
            "install_simple — как шаблон Техучеба / install-courses-simple (D,E,G,K,L; ID курса в N). "
            "interface_rpa — как Robin «Интерфейсный RPA» (C,F,J,N,O; ID в Q). "
            "install_simple_by_filename — та же сетка, но строка обрабатывается при непустом D (без маркера A)."
        ),
    )
    excel_sheet_name: str = Field(
        default="",
        max_length=128,
        description="Имя листа Excel; пусто — активный лист.",
    )

    @model_validator(mode="after")
    def _scorm_source_present(self):
        path = (self.scorm_files_directory or "").strip()
        if self.scorm_directory_bundle_id is None and not path:
            raise ValueError(
                "Нужен либо путь к каталогу на машине API (scorm_files_directory), "
                "либо scorm_directory_bundle_id после загрузки папки на API.",
            )
        return self


class DynamicScenarioRunRequest(SdoCredentialOverridesMixin):
    """
    Запуск динамического сценария из БД (Robin-импорт → ScenarioDefinition).
    Поля сценария передаются в ``kwargs`` для ``execute(page, celery_task, **kwargs)``.
    ``sdo_connection_id`` можно не указывать, если для сценария в ``ui_meta`` задано
    ``requires_sdo_connection: false`` / ``sdo_usage: none`` (например импорт Python с ``scenario_type=api``).
    Для ``scenario_type=browser`` подключение по-прежнему обязательно.
    """

    sdo_connection_id: uuid.UUID | None = None
    kwargs: dict[str, Any] = Field(default_factory=dict, description="Параметры для транспилированного сценария (переменные Robin).")
    dry_run: bool = Field(default=False, description="Без браузера: логируются только шаги (DryRunPage).")
    debug_screenshots: bool = Field(
        default=False,
        description="После каждого действия со страницей — скриншот в upload_dir/debug_screenshots/<run_id>/.",
    )
    execution_mode: Literal["headless", "headed", "auto"] = Field(
        default="auto",
        description="headed — видимый Chromium (отладка на машине с дисплеем / Xvfb).",
    )
    navigation_timeout_ms: int | None = Field(
        default=None,
        ge=5_000,
        le=3_600_000,
        description="Таймаут действий/навигации Playwright (мс); по умолчанию 120000.",
    )
    orchestrator_chord_header_results: Any | None = Field(
        default=None,
        description="Результаты сценариев параллельной группы (Celery chord, strategy=parallel_then); заполняет оркестратор.",
    )


class PythonScriptImportRequest(BaseModel):
    """Импорт готового Python-кода как динамического сценария (аналог робота / standalone-скрипта)."""

    slug: str = Field(
        ...,
        min_length=2,
        max_length=100,
        pattern=r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$",
        description="Уникальный slug в каталоге (латиница, цифры, дефис).",
    )
    title: str = Field(..., min_length=2, max_length=255)
    description: str = Field(default="", max_length=4000)
    compiled_python: str = Field(
        ...,
        min_length=10,
        max_length=500_000,
        description="Тело модуля: async run_*(...) и/или класс, наследующий BrowserScenario.",
    )
    scenario_type: Literal["api", "browser", "hybrid"] = Field(
        default="api",
        description="api — без UI; browser — Playwright; hybrid — по согласованию с кодом.",
    )
    category: str = Field(default="orchestrator", max_length=50)
    parameters_schema: dict[str, Any] = Field(
        default_factory=dict,
        description="JSON Schema полей формы запуска (kwargs передаются в сценарий).",
    )
    ui_meta: dict[str, Any] | None = Field(
        default=None,
        description="Опционально: подсказки каталога/guide; иначе генерируются на сервере.",
    )
    skip_security_check: bool = Field(
        default=False,
        description="Только для админ-отладки; в проде не рекомендуется.",
    )


class PythonScriptImportResponse(BaseModel):
    scenario_id: str
    slug: str
    title: str
    url: str
    message: str
    security_warnings: list[str] = []


# --- LLM: импорт Python (анализ + отладка до публикации) ---------------------------------


class PythonImportAnalyzeRequest(BaseModel):
    """Сырой код для анализа и автозаполнения полей импорта."""

    source_code: str = Field(..., min_length=10, max_length=500_000)
    filename: str | None = Field(default=None, max_length=512)


class PythonImportAnalyzeResponse(BaseModel):
    suggested_slug: str
    suggested_title: str
    suggested_description: str
    suggested_scenario_type: Literal["api", "browser", "hybrid"]
    suggested_parameters_schema: dict[str, Any] = Field(default_factory=dict)
    suggested_kwargs_example: dict[str, Any] = Field(default_factory=dict)
    suggested_ui_meta: dict[str, Any] = Field(default_factory=dict)
    rewritten_python_preview: str
    llm_findings: list[str] = Field(default_factory=list)
    prompt_version: str = ""
    llm_provider: str = ""
    truncated: bool = False
    truncation_note: str = ""


class PythonImportDebugLlmRequest(BaseModel):
    """Проверка кода перед финальным импортом: синтаксис, AST-безопасность, отчёт LLM."""

    compiled_python: str = Field(..., min_length=10, max_length=500_000)
    kwargs_sample: dict[str, Any] = Field(default_factory=dict)


class PythonImportDebugLlmResponse(BaseModel):
    syntax_ok: bool
    syntax_error: str | None = None
    security_is_safe: bool
    security_violations: list[str] = Field(default_factory=list)
    security_warnings: list[str] = Field(default_factory=list)
    llm_debug_report: str = ""
    ready_for_import: bool
    ready_blockers: list[str] = Field(default_factory=list)
    prompt_version: str = ""
    llm_provider: str = ""
