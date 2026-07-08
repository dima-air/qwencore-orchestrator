"""
@file: registry.py
@description: Каталог встроенных сценариев и JSON Schema параметров (FormRenderer).
@created: 2026-03-24
"""

from typing import Any, NotRequired, TypedDict

from sqlalchemy.orm import Session

from app.schemas.scenarios import UPLOAD_COURSES_BROWSER_DEFAULT_CONTENT_ROOT_URL


class ScenarioMeta(TypedDict):
    slug: str
    title: str
    description: str
    parameters_schema: dict[str, Any]
    category: str
    scenario_type: NotRequired[str]
    ui_meta: NotRequired[dict[str, Any]]
    source: NotRequired[str]


SCENARIOS: list[ScenarioMeta] = [
    {
        "slug": "delete-loaded-files",
        "category": "content",
        "title": "Удаление загруженных файлов",
        "description": (
            "Массовое удаление сущностей loadedfile через веб-форму DeleteEntityAction "
            "(аналог Doc/delete_files.txt). Нужны веб-логин и пароль в подключении СДО."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "file_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 1,
                    "maxItems": 2000,
                    "title": "Идентификаторы файлов",
                },
                "confirm_irreversible": {
                    "type": "boolean",
                    "default": False,
                    "title": "Подтверждаю: удаление файлов в СДО необратимо",
                },
            },
            "required": ["file_ids"],
        },
    },
    {
        "slug": "set-content-current",
        "category": "content",
        "title": "Установить текущую версию контента",
        "description": (
            "Для каждого ID контента: список версий (Grid), затем SetContentCurrentVersion "
            "на последнюю версию (аналог Doc/set_current.txt). Нужны веб-логин и пароль."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "content_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 1,
                    "maxItems": 500,
                    "title": "ID контента (курса)",
                },
            },
            "required": ["content_ids"],
        },
    },
    {
        "slug": "user-groups-change",
        "category": "measures",
        "title": "Группы мероприятий: отображение",
        "description": (
            "PUT /service/v2/measureUserGroups/{id} (ugrshowsubgroup, ugrshowcatastile). "
            "Нужны **App ID и secret key** в подключении (подпись MD5). Аналог Doc/user_groups_change.txt."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "group_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 1,
                    "maxItems": 500,
                    "title": "ID групп measureUserGroups",
                },
                "ugrshowsubgroup": {
                    "type": "string",
                    "enum": ["0", "1", "2", "3"],
                    "default": "2",
                    "title": "Режим отображения подгрупп в каталоге",
                    "description": "Параметр API measureUserGroups (как в Doc/user_groups_change).",
                    "x-enumLabels": {
                        "0": "0 — без подгрупп",
                        "1": "1 — только подгруппы",
                        "2": "2 — подгруппы и каталог (часто для продакшена)",
                        "3": "3 — альтернативный режим списка",
                    },
                },
                "ugrshowcatastile": {
                    "type": "string",
                    "enum": ["0", "1"],
                    "default": "1",
                    "title": "Стиль каталога мероприятий",
                    "description": "ugrshowcatastile в PUT measureUserGroups.",
                    "x-enumLabels": {
                        "0": "0 — стиль A",
                        "1": "1 — стиль B (типично по умолчанию)",
                    },
                },
            },
            "required": ["group_ids"],
        },
    },
    {
        "slug": "ucpk-measure-tests",
        "category": "measures",
        "title": "УЦПК: мероприятия из Excel (реестр)",
        "description": (
            "Обработка Excel из папки медиа «На загрузку»: создание мероприятий по строкам «КОРРЕКТНО», "
            "обновление файла реестра и загрузка версии в ресурс СДО. Логика из Doc/УЦПК/tests.py — "
            "параметры ID групп и робота задаются в форме; файл реестра — через загрузку в SmartLMS (stored_file_id). "
            "Защита структуры Excel без Excel на сервере не снимается: при необходимости подготовьте файл без защиты."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "reestr_stored_file_id": {
                    "type": "string",
                    "format": "uuid",
                    "title": "Файл реестра (.xlsx) в хранилище",
                    "description": "Загрузите шаблон реестра в «Файлы» и укажите UUID.",
                },
                "robot_person_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "ID физлица робота",
                    "description": "Из API persons — для логина API и веб.",
                },
                "user_group_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Группа «На загрузку» (mediaUserGroups)",
                },
                "user_group_id_itog": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Группа «Обработано»",
                },
                "user_measure_group_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Группа мероприятий (саморегистрация)",
                },
                "reestr_resource_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "ID ресурса реестра в СДО",
                },
                "end_date_deadline": {
                    "type": "string",
                    "format": "date-time",
                    "default": "2026-12-31T23:59:59",
                    "title": "Контрольная дата окончания",
                    "description": "Строки с датой окончания позже — ошибка (для варианта ФПК задайте конец 2025).",
                },
            },
            "required": [
                "reestr_stored_file_id",
                "robot_person_id",
                "user_group_id",
                "user_group_id_itog",
                "user_measure_group_id",
                "reestr_resource_id",
            ],
        },
        "ui_meta": {
            "guide": {
                "summary": (
                    "# УЦПК — создание мероприятий из Excel\n\n"
                    "Сценарий заменяет локальный запуск `Doc/УЦПК/tests.py`: подключение СДО, секреты и веб-логин — из записи подключения; "
                    "реестр — файл, загруженный в SmartLMS."
                ),
                "warnings": (
                    "Для варианта «ФПК» (tests_fpk.py) задайте свои ID групп и **reestr_resource_id**, "
                    "при необходимости уменьшите **end_date_deadline** (в legacy для ФПК был конец 2025)."
                ),
            },
            "sdo_usage": "required",
        },
    },
    {
        "slug": "archive-persons-from-report",
        "category": "users",
        "title": "Архивация персон из отчёта (РПА-РОБИН, SDO)",
        "description": (
            "GET **reportTemplates/{id}/report/json**, затем для каждого person id — **PUT persons/{id}** с **pstatus=1** "
            "(как в Doc/РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ.txt). Нужны **App ID** и **secret key**. "
            "ESPP и «робот 70» в этом сценарии не вызываются."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "report_template_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Номер шаблона отчёта в СДО",
                    "description": "Целое число из URL reportTemplates/{id}/report/json в Mirapolis.",
                },
                "person_id_column": {
                    "type": "string",
                    "default": "ID",
                    "maxLength": 64,
                    "title": "Колонка с ID персоны",
                },
                "max_report_rows": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 2000,
                    "default": 500,
                    "title": "Макс. строк отчёта (после строки-заголовка)",
                },
            },
            "required": ["report_template_id"],
        },
    },
    {
        "slug": "rpa-robin-run",
        "category": "orchestrator",
        "title": "РПА-РОБИН: отчёт СДО + архивация + робот 70 + ESPP",
        "description": (
            "Цепочка из **Doc/РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ.txt**: опционально **блокировка/старт/стоп робота 70**, "
            "затем тот же отчёт и **PUT persons** что и в **archive-persons-from-report**, опционально **ESPP** "
            "(GetTaskList → SaveTask → AddMTNK → SaveTask). Пароль ESPP в журнал аудита не пишется."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "report_template_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Номер шаблона отчёта в СДО",
                    "description": "Тот же ID, что в reportTemplates/{id}/report/…",
                },
                "person_id_column": {
                    "type": "string",
                    "default": "ID",
                    "maxLength": 64,
                    "title": "Имя колонки с person id в таблице отчёта",
                },
                "max_report_rows": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 2000,
                    "default": 500,
                    "title": "Сколько строк отчёта обработать (сверху)",
                },
                "robot70_enabled": {
                    "type": "boolean",
                    "default": False,
                    "title": "Включить робота 70 (serviceblock / servicestart)",
                },
                "robot70_base_url": {
                    "type": "string",
                    "default": "",
                    "maxLength": 512,
                    "title": "Базовый URL робота 70 (до serviceblock.php)",
                },
                "robot_conf_el": {
                    "type": "string",
                    "default": "",
                    "maxLength": 256,
                    "title": "conf_el (код элемента, как EK_ROBOT)",
                },
                "robot_client_ip": {
                    "type": "string",
                    "default": "",
                    "maxLength": 64,
                    "title": "IP для робота (пусто = авто с хоста)",
                },
                "espp_enabled": {
                    "type": "boolean",
                    "default": False,
                    "title": "Включить ESPP после успешного отчёта СДО",
                },
                "espp_base_url": {
                    "type": "string",
                    "default": "",
                    "maxLength": 512,
                    "title": "Базовый URL ESPP (каталог или …/OperationExecutor/)",
                },
                "espp_user": {
                    "type": "string",
                    "default": "",
                    "maxLength": 128,
                    "title": "EsppUser",
                },
                "espp_password": {
                    "type": "string",
                    "format": "password",
                    "default": "",
                    "maxLength": 256,
                    "title": "EsppPassword (не в аудит)",
                },
                "ek_robot": {
                    "type": "string",
                    "default": "РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ",
                    "maxLength": 256,
                    "title": "rzdKeRobot (ESPP)",
                },
                "rro_code": {
                    "type": "string",
                    "default": "ЦТС-ПИК-0175",
                    "maxLength": 64,
                    "title": "rzdEventCode (РРО)",
                },
                "assignee": {
                    "type": "string",
                    "default": "АВТО ТЕХНОЛОГ СДО-АРХ-УВОЛ (AUTO-SDO-ARH-UV)",
                    "maxLength": 256,
                    "title": "Исполнитель (assignee)",
                },
                "job_operation": {
                    "type": "string",
                    "default": "Вход в Систему дистанционного обучения",
                    "maxLength": 256,
                    "title": "Операция для AddMTNK",
                },
                "work_time": {
                    "type": "string",
                    "default": "00:02",
                    "maxLength": 32,
                    "title": "Время трудозатрат (AddMTNK)",
                },
                "mtnk_preset": {
                    "type": "string",
                    "enum": ["production", "test"],
                    "default": "production",
                    "title": "Набор MTNK (как MTNK / MTNK_TEST в скрипте)",
                },
                "espp_delay_seconds": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 120,
                    "default": 0,
                    "title": "Пауза между шагами ESPP (с); 0 без задержек, в скрипте было ~8 с",
                },
                "verify_tls_external": {
                    "type": "boolean",
                    "default": True,
                    "title": "Проверять TLS для робота 70 и ESPP",
                },
            },
            "required": ["report_template_id"],
        },
    },
    {
        "slug": "assign-arhan-roles",
        "category": "users",
        "title": "Arhan: роль add + remove",
        "description": (
            "POST roles/{role_add}/addToPerson/{person} и roles/{role_remove}/removeFromPerson/{person}. "
            "Подписанный API v2. По умолчанию role_add=2327, role_remove=28 (как Doc/Arhan.txt); задайте свои ID при необходимости."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "person_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 1,
                    "maxItems": 500,
                    "title": "ID пользователей (person)",
                },
                "role_add_id": {
                    "type": "integer",
                    "default": 2327,
                    "minimum": 1,
                    "title": "ID роли для назначения",
                    "description": "Числовой идентификатор роли в Mirapolis API. По умолчанию 2327 — как в Doc/Arhan.txt.",
                },
                "role_remove_id": {
                    "type": "integer",
                    "default": 28,
                    "minimum": 1,
                    "title": "ID роли для снятия",
                    "description": "По умолчанию 28 — как в Doc/Arhan.txt. Уточните на своём стенде при необходимости.",
                },
            },
            "required": ["person_ids"],
        },
    },
    {
        "slug": "extend-measure-end",
        "category": "measures",
        "title": "Продление мероприятия (дата окончания)",
        "description": (
            "GET measure → contentid, веб Grid секций, Save content с полем даты конструктора, "
            "PUT meenddate. Нужны **веб-логин** и **App ID + secret** (Doc/prodlenie.txt). "
            "Имя поля конструктора по умолчанию из скрипта; на другом стенде укажите своё."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "measure_id": {"type": "integer"},
                            "end_date": {"type": "string", "format": "date"},
                        },
                        "required": ["measure_id", "end_date"],
                    },
                    "minItems": 1,
                    "maxItems": 300,
                    "title": "Строки: ID мероприятия и дата YYYY-MM-DD",
                },
                "constructor_date_field": {
                    "type": "string",
                    "default": "constructorfield0eb4c1dbafb94385ada1",
                    "maxLength": 160,
                    "title": "Какое поле конструктора — дата в Save content",
                    "description": (
                        "Техническое имя POST-параметра (constructorfield…). Даты в таблице ниже подставляются в это поле; "
                        "на другом стенде скопируйте из Network при ручном сохранении контента."
                    ),
                    "x-presets": [
                        {
                            "title": "Как в Doc/prodlenie и роботе Техучеба",
                            "value": "constructorfield0eb4c1dbafb94385ada1",
                        },
                    ],
                },
            },
            "required": ["rows"],
        },
    },
    {
        "slug": "analyze-login-export",
        "category": "reports",
        "title": "Анализ выгрузки логов входа (CSV/TXT)",
        "description": (
            "Разбор pipe-separated файла как в Doc/get_logs.txt (slogintime, snodename, sid и т.д.). "
            "Загрузите **.csv или .txt** через POST /api/files и укажите **ID файла**. "
            "Копирование с UNC в оркестраторе не выполняется — только разбор файла."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "stored_file_id": {
                    "type": "string",
                    "title": "UUID загруженного файла (.csv / .txt)",
                    "description": "После загрузки файла скопируйте id из ответа API",
                },
            },
            "required": ["stored_file_id"],
        },
    },
    {
        "slug": "change-rd-web-password",
        "category": "infra",
        "title": "RD Web: смена пароля учётных записей",
        "description": (
            "POST на страницу **password.aspx** (как Doc/change_robot_password.txt). "
            "Не Mirapolis СДО: свой URL портала, домен для DOMAIN\\\\user, опционально cookie TSWAAuthClientSideCookie. "
            "Пароли не попадают в журнал аудита — только число строк."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "rd_password_page_url": {
                    "type": "string",
                    "title": "URL страницы password.aspx",
                },
                "rd_domain": {"type": "string", "default": "GVC", "title": "Домен AD (префикс DOMAIN\\\\login)"},
                "verify_tls": {"type": "boolean", "default": True, "title": "Проверять TLS-сертификат"},
                "rd_cookie_domain": {
                    "type": "string",
                    "default": "",
                    "title": "Host для cookie TSWA (необязательно)",
                },
                "rd_cookie_value": {
                    "type": "string",
                    "default": "",
                    "title": "Значение TSWAAuthClientSideCookie (необязательно)",
                },
                "accounts_multiline": {
                    "type": "string",
                    "format": "textarea",
                    "title": "Учётные записи: login<TAB>старый<TAB>новый (по строке)",
                },
            },
            "required": ["rd_password_page_url", "accounts_multiline"],
        },
    },
    # ── Sprint 4: новые сценарии ────────────────────────────────────────────────
    {
        "slug": "measure-enroll",
        "category": "measures",
        "title": "Запись / снятие с мероприятия",
        "description": (
            "Массовая запись пользователей на мероприятие (курс) через "
            "POST /measureRegistration, или снятие — DELETE. "
            "Нужны App ID и secret key в подключении (REST v2 с MD5)."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "measure_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "ID мероприятия в СДО",
                },
                "person_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 1,
                    "maxItems": 2000,
                    "title": "Идентификаторы пользователей (person_id)",
                },
                "unenroll": {
                    "type": "boolean",
                    "default": False,
                    "title": "Снять с мероприятия (DELETE вместо POST)",
                },
            },
            "required": ["measure_id", "person_ids"],
        },
    },
    {
        "slug": "report-fetch",
        "category": "reports",
        "title": "Получить данные отчёта",
        "description": (
            "Загрузить JSON-данные произвольного шаблона отчёта (GET /reportTemplates/{id}/report/json) "
            "и вернуть их в виде таблицы (column_names + rows). "
            "Нужны App ID и secret key."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "report_template_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Номер шаблона отчёта в СДО",
                    "description": "Будет вызван GET …/report/json с лимитом max_rows.",
                },
                "max_rows": {
                    "type": "integer",
                    "default": 2000,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Максимум строк в ответе",
                },
            },
            "required": ["report_template_id"],
        },
    },
    {
        "slug": "persons-import-from-file",
        "category": "users",
        "title": "Импорт пользователей из Excel",
        "description": (
            "Читает загруженный .xlsx-файл и обновляет поля пользователей через PUT /persons/{id}. "
            "Первый лист: строка 1 — заголовки, один столбец с именем ID / personId / person_id — "
            "идентификатор; остальные столбцы — поля Mirapolis для обновления. "
            "Нужны App ID и secret key."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "id_column": {
                    "type": "string",
                    "default": "",
                    "maxLength": 64,
                    "title": "Имя столбца с personId (пусто — автоопределение: ID/personId/person_id)",
                },
                "max_rows": {
                    "type": "integer",
                    "default": 2000,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Максимальное число строк для обработки",
                },
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "title": "Dry-run: разбор файла без отправки запросов (preview 5 строк)",
                },
            },
        },
    },
    # ── Sprint 5: сертификаты, оргструктура (группы), прогресс / просрочки ───────
    {
        "slug": "certificates-export",
        "category": "reports",
        "title": "Сертификаты: выгрузка списка",
        "description": (
            "GET **lms/service/v2/certificates** с лимитом строк (параметр **limit** в query). "
            "Опционально фильтр **personId**. Формат JSON зависит от версии стенда — при ошибке 4xx "
            "проверьте документацию v2.47 для своего инстанса."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "max_rows": {
                    "type": "integer",
                    "default": 2000,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Максимум строк",
                },
                "person_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "Фильтр personId (необязательно)",
                },
            },
        },
    },
    {
        "slug": "person-groups-export",
        "category": "users",
        "title": "Группы пользователей (оргструктура)",
        "description": (
            "GET **lms/service/v2/personGroups** — список групп пользователей СДО "
            "(иерархия/оргединицы настраиваются на стенде). Лимит через **limit**."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "max_rows": {
                    "type": "integer",
                    "default": 2000,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Максимум строк",
                },
            },
        },
    },
    {
        "slug": "measure-progress-export",
        "category": "measures",
        "title": "Прогресс по мероприятиям и просрочки",
        "description": (
            "GET **lms/service/v2/measureProgress** (опционально **measureId**). "
            "Режим «только просрочка»: отбор строк, где дата в указанной или авто-определённой колонке "
            "раньше выбранной даты (по умолчанию — сегодня)."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "measure_id": {
                    "type": "integer",
                    "minimum": 1,
                    "title": "ID мероприятия (необязательно)",
                },
                "max_rows": {
                    "type": "integer",
                    "default": 2000,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Максимум строк до фильтра",
                },
                "only_overdue": {
                    "type": "boolean",
                    "default": False,
                    "title": "Только просроченные (дата дедлайна < as_of_date)",
                },
                "deadline_column": {
                    "type": "string",
                    "default": "",
                    "maxLength": 128,
                    "title": "Колонка с датой окончания (пусто — по имени заголовка)",
                },
                "as_of_date": {
                    "type": "string",
                    "format": "date",
                    "title": "Считать просрочку на дату",
                    "description": "Строки с дедлайном раньше этой даты попадут в отбор. Пусто — календарная сегодняшняя дата сервера.",
                },
            },
        },
    },
    # ── Sprint 6: роли из файла ─────────────────────────────────────────────────
    {
        "slug": "roles-import-from-file",
        "category": "users",
        "title": "Роли из Excel (по строкам)",
        "description": (
            "Для каждой строки Excel: POST **roles/{id}/addToPerson/{person}** и **removeFromPerson** "
            "как в Arhan. Столбцы **ID** / **personId** и опционально **role_add_id**, **role_remove_id**; "
            "если столбцов нет — используются значения по умолчанию из формы. Загрузите .xlsx через **/api/files**."
        ),
        "parameters_schema": {
            "type": "object",
            "properties": {
                "id_column": {
                    "type": "string",
                    "default": "",
                    "maxLength": 64,
                    "title": "Имя столбца person id (пусто — авто)",
                },
                "role_add_column": {
                    "type": "string",
                    "default": "",
                    "maxLength": 64,
                    "title": "Столбец ID роли «добавить»",
                },
                "role_remove_column": {
                    "type": "string",
                    "default": "",
                    "maxLength": 64,
                    "title": "Столбец ID роли «снять»",
                },
                "default_role_add_id": {
                    "type": "integer",
                    "default": 2327,
                    "minimum": 0,
                    "title": "Роль add по умолчанию (0 — не вызывать add без столбца)",
                },
                "default_role_remove_id": {
                    "type": "integer",
                    "default": 28,
                    "minimum": 0,
                    "title": "Роль remove по умолчанию (0 — не вызывать remove без столбца)",
                },
                "max_rows": {
                    "type": "integer",
                    "default": 2000,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Макс. строк",
                },
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "title": "Dry-run (preview 5 строк)",
                },
            },
        },
    },
    {
        "slug": "install-courses-simple",
        "category": "content",
        "title": "Установка курсов из Excel (Техучеба)",
        "description": (
            "Перенос Robin INSTALL.itrobot: Excel-шаблон со столбцами B–N, файлы SCORM и обложек в каталоге на сервере "
            "API (или zip в stored_files), веб-загрузка в СДО, ImportCourse, создание мероприятия и привязка к группе. "
            "Нужны веб-логин и App ID + secret в подключении."
        ),
        "parameters_schema": {
            "type": "object",
            "x-propertyOrder": [
                "content_valid_until",
                "course_assets_directory",
                "start_row",
                "skip_if_measure_id",
            ],
            "properties": {
                "content_valid_until": {
                    "type": "string",
                    "format": "date",
                    "title": "Дата актуальности контента",
                    "description": "Пусто — по умолчанию: сегодня + 2 года (как в роботе Техучеба).",
                },
                "course_assets_directory": {
                    "type": "string",
                    "default": "",
                    "maxLength": 4096,
                    "title": "Папка на сервере со SCORM и обложками",
                    "description": (
                        "Путь на машине, где запущен API SmartLMS. "
                        "В каталоге — файлы с именами из столбцов D (SCORM) и J (обложки)."
                    ),
                },
                "start_row": {
                    "type": "integer",
                    "default": 2,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Первая строка данных в Excel",
                    "description": "Номер строки, с которой начинаются записи (строка 1 — заголовок).",
                },
                "skip_if_measure_id": {
                    "type": "boolean",
                    "default": True,
                    "title": "Пропускать строку, если в столбце M уже есть ID мероприятия",
                },
            },
        },
    },
    {
        "slug": "install-courses-folder",
        "category": "content",
        "title": "Загрузка пакетов курсов из папки (Robin INSTALL)",
        "description": (
            "Перенос Robin INSTALL.itrobot: массовая загрузка SCORM из указанной папки по Excel-шаблону "
            "(столбцы B–N), журналирование каждого шага и preflight проверки файлов. "
            "Подключение СДО — URL, App ID, secret, веб-логин; путь к папке — на сервере API."
        ),
        "parameters_schema": {
            "type": "object",
            "x-propertyOrder": [
                "appid_override",
                "secretkey_override",
                "web_login_override",
                "web_password_override",
            ],
            "properties": {
                "appid_override": {
                    "type": "string",
                    "default": "",
                    "maxLength": 128,
                    "title": "App ID (REST v2)",
                    "description": "Пусто — из выбранного подключения СДО; иначе подставляется вместо App ID из подключения.",
                },
                "secretkey_override": {
                    "type": "string",
                    "format": "password",
                    "default": "",
                    "maxLength": 512,
                    "title": "Secret key",
                    "description": "Пусто — из подключения; иначе используется для подписи MD5 вместо secret из подключения.",
                },
                "web_login_override": {
                    "type": "string",
                    "default": "",
                    "maxLength": 256,
                    "title": "Веб-логин (Mirapolis)",
                    "description": "Пусто — из подключения; иначе логин для веб-сессии /lms/Do.",
                },
                "web_password_override": {
                    "type": "string",
                    "format": "password",
                    "default": "",
                    "maxLength": 512,
                    "title": "Веб-пароль",
                    "description": "Пусто — из подключения; иначе пароль для веб-сессии.",
                },
            },
        },
    },
    {
        "slug": "install-courses-full",
        "category": "content",
        "title": "Установка курсов из Excel (расширенный, КДК/апробация)",
        "description": (
            "Перенос Robin «ТУ new»: направления, теги, компетенции, КДК, статусы «На установку» / "
            "«После апробации», уведомления/опрос/сертификат, зачисление тестировщиков. "
            "Шаблон Excel с колонками B–Y, AA как в исходном роботе."
        ),
        "parameters_schema": {
            "type": "object",
            "x-propertyOrder": [
                "standard_access_schema",
                "kdk_base_url",
                "start_row",
            ],
            "properties": {
                "standard_access_schema": {
                    "type": "boolean",
                    "default": True,
                    "title": "Стандартная схема доступа",
                    "description": "Включено: стандартный доступ (asid=2). Выключено: нестандартная схема (asid=4).",
                },
                "kdk_base_url": {
                    "type": "string",
                    "default": "https://kdk.rzd",
                    "maxLength": 256,
                    "title": "Сервер КДК для скачивания SCORM",
                    "description": "Базовый URL до /download/{id}. По умолчанию — продуктивный КДК.",
                },
                "start_row": {
                    "type": "integer",
                    "default": 21,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Первая строка данных в Excel",
                    "description": "Строка, с которой начинаются записи (по умолчанию 21 как в роботе).",
                },
            },
        },
    },
    {
        "slug": "upload-courses-browser",
        "category": "orchestrator",
        "scenario_type": "browser",
        "title": "Загрузка курсов (Playwright, Robin «Интерфейсный RPA»)",
        "description": (
            "Excel + UI Mirapolis (Playwright). По умолчанию раскладка как **install-courses-simple** "
            "(шаблон «Техучеба» / INSTALL: **D** файл пакета, **E** код раздела, **G** группа мероприятий, **K/L** даты; "
            "ID курса в **N**; после строки очищается маркер **A**). Альтернатива — раскладка Robin «Интерфейсный RPA» "
            "(**C,F,J,N,O** → ID в **Q**). Пакеты — **папка на ПК пользователя** (при запуске загрузка на API) или путь на диске сервера; "
            "сценарий — **фон (Celery)**, прогресс и журнал — Мониторинг. Для продакшена надёжнее **install-courses-simple/full** (HTTP)."
        ),
        "parameters_schema": {
            "type": "object",
            "x-propertyOrder": [
                "scorm_files_directory",
                "excel_layout",
                "excel_sheet_name",
                "start_row",
                "max_rows",
            ],
            "properties": {
                "excel_layout": {
                    "type": "string",
                    "title": "Раскладка столбцов Excel",
                    "enum": [
                        "install_simple",
                        "interface_rpa",
                        "install_simple_by_filename",
                    ],
                    "default": "install_simple",
                    "x-enumLabels": {
                        "install_simple": "Техучеба / INSTALL (D,E,G,K,L; ID в N; строка при непустом A)",
                        "interface_rpa": "Интерфейсный RPA (C,F,J,N,O; ID в Q; строка при непустом A)",
                        "install_simple_by_filename": "Техучеба без A: строка при непустом D",
                    },
                    "description": (
                        "Тот же шаблон, что для **install-courses-simple** (столбцы B–N), выберите **install_simple**. "
                        "Файл как в `Doc/Загрузка курсов — Интерфейсный RPA` — **interface_rpa**. "
                        "После загрузки Excel раскладка подбирается автоматически (по заголовкам и первым строкам); при сомнении поправьте вручную."
                    ),
                },
                "excel_sheet_name": {
                    "type": "string",
                    "default": "",
                    "maxLength": 128,
                    "title": "Имя листа (необязательно)",
                    "description": (
                        "Пусто — активный лист книги. Если задано до загрузки Excel, автоанализ раскладки использует этот лист."
                    ),
                },
                "content_root_url": {
                    "type": "string",
                    "default": UPLOAD_COURSES_BROWSER_DEFAULT_CONTENT_ROOT_URL,
                    "maxLength": 4096,
                    "title": "URL раздела контента (после входа)",
                    "x-uiHidden": True,
                    "description": (
                        "По умолчанию — как **Web.Navigate** в `Загрузка курсов в СДО v2.itrobot` перед «Импортировать курс» "
                        "(тестовый стенд). Для другого Mirapolis замените в блоке «Другой стенд» на форме сценария."
                    ),
                },
                "scorm_files_directory": {
                    "type": "string",
                    "default": "",
                    "maxLength": 4096,
                    "title": "Каталог пакетов на сервере API (не путь с вашего ПК)",
                    "description": (
                        "Только если пакеты уже лежат на диске той же машины, что и API/worker (например Linux-путь в Docker). "
                        "Путь Windows с вашего ПК сюда не подставлять — используйте кнопку «Выбрать папку на этом ПК» на форме: файлы уйдут на API при запуске."
                    ),
                },
                "start_row": {
                    "type": "integer",
                    "default": 2,
                    "minimum": 1,
                    "maximum": 10000,
                    "title": "Первая строка данных",
                },
                "max_rows": {
                    "type": "integer",
                    "default": 100,
                    "minimum": 1,
                    "maximum": 500,
                    "title": "Максимум строк за запуск",
                },
            },
        },
    },
]

# Снимок slug при импорте модуля (до возможных ``SCENARIOS.append`` в runtime — импорт сценариев в каталог).
BUILTIN_SCENARIO_SLUGS: frozenset[str] = frozenset(s["slug"] for s in SCENARIOS)


def get_scenario(slug: str) -> ScenarioMeta | None:
    for s in SCENARIOS:
        if s["slug"] == slug:
            return s
    return None


def get_scenario_from_db(db: Session, slug: str) -> ScenarioMeta | None:
    """Активное определение сценария из БД (импорт .smartscenario, рекордер) — без in-memory реестра."""
    from app.models.scenario_definition import ScenarioDefinition

    row = db.query(ScenarioDefinition).filter_by(slug=slug, is_active=True).first()
    if not row:
        return None
    return {
        "slug": row.slug,
        "title": row.title,
        "description": row.description,
        "category": row.category,
        "scenario_type": row.scenario_type,
        "parameters_schema": row.parameters_schema or {},
        "source": row.source,
        "execution_config": row.execution_config,
        "connection_requirements": row.connection_requirements,
        "security_policy": row.security_policy,
        "compatibility_spec": row.compatibility_spec,
        "artifacts_spec": row.artifacts_spec,
    }


def get_scenario_with_db(db: Session, slug: str) -> ScenarioMeta | None:
    """Реестр процесса + подмножество из БД (устойчиво к перезапуску API)."""
    s = get_scenario(slug)
    if s:
        return s
    return get_scenario_from_db(db, slug)


def iter_scenario_catalog_metas(db: Session) -> list[ScenarioMeta]:
    """Список для каталога: SCENARIOS и сценарии только из БД (без дубликатов по slug)."""
    from app.models.scenario_definition import ScenarioDefinition

    seen = {s["slug"] for s in SCENARIOS}
    out: list[dict[str, Any]] = [dict(s) for s in SCENARIOS]
    rows = (
        db.query(ScenarioDefinition)
        .filter(ScenarioDefinition.is_active.is_(True))
        .order_by(ScenarioDefinition.created_at.desc())
        .all()
    )
    for row in rows:
        if row.slug in seen:
            continue
        seen.add(row.slug)
        um = row.ui_meta if isinstance(row.ui_meta, dict) else {}
        out.append({
            "slug": row.slug,
            "title": row.title,
            "description": row.description,
            "category": row.category,
            "scenario_type": row.scenario_type,
            "parameters_schema": row.parameters_schema or {},
            "ui_meta": um,
            "source": row.source,
            "execution_config": row.execution_config,
            "connection_requirements": row.connection_requirements,
            "security_policy": row.security_policy,
            "compatibility_spec": row.compatibility_spec,
            "artifacts_spec": row.artifacts_spec,
        })
    return out  # type: ignore[return-value]
