"""
@file: scenario_ui.py
@description: UI-метаданные сценариев (инструкции, sdo_usage) для каталога API и фронтенда.
@dependencies: typing
@created: 2026-03-24
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

SdoUsage = Literal["required", "optional", "none"]
CatalogRisk = Literal["info", "warning", "high"]
TargetSystem = Literal["mirapolis", "multi", "espp", "rd_web", "files"]


class ScenarioGuideDict(TypedDict, total=False):
    summary: str
    prerequisites: str
    steps: str
    warnings: str


class ScenarioUIDict(TypedDict):
    sdo_usage: SdoUsage
    catalog_risk: CatalogRisk
    guide: ScenarioGuideDict


def _g(
    sdo_usage: SdoUsage,
    catalog_risk: CatalogRisk,
    summary: str,
    *,
    prerequisites: str = "",
    steps: str = "",
    warnings: str = "",
) -> ScenarioUIDict:
    return {
        "sdo_usage": sdo_usage,
        "catalog_risk": catalog_risk,
        "guide": {
            "summary": summary,
            "prerequisites": prerequisites,
            "steps": steps,
            "warnings": warnings,
        },
    }


# Ключ — slug из registry.SCENARIOS
SCENARIO_UI: dict[str, ScenarioUIDict] = {
    "delete-loaded-files": _g(
        "required",
        "warning",
        "Массовое удаление загруженных файлов в СДО через веб-форму; операция необратима после подтверждения.",
        prerequisites=(
            "В подключении СДО заданы **веб-логин и пароль**.\n"
            "Список **file_ids** — целые идентификаторы сущностей loadedfile."
        ),
        steps=(
            "1. Выберите подключение СДО.\n"
            "2. Укажите ID вручную или загрузите Excel: первый столбец — ID, нажмите «Извлечь ID из файла».\n"
            "3. Включите чекбокс подтверждения необратимого удаления.\n"
            "4. Запустите **синхронно** или **в фоне (Celery)** и при необходимости следите за прогрессом."
        ),
        warnings="Без отмеченного подтверждения удаление не выполняется.",
    ),
    "set-content-current": _g(
        "required",
        "info",
        "Для каждого ID контента выставляется актуальная версия (веб-цепочка как в Doc/set_current.txt).",
        prerequisites="В подключении — **веб-логин и пароль** СДО.",
        steps=(
            "1. Выберите подключение.\n"
            "2. Задайте список **content_ids** или извлеките их из Excel (первый столбец).\n"
            "3. Нажмите «Установить текущую версию»."
        ),
    ),
    "user-groups-change": _g(
        "required",
        "info",
        "PUT measureUserGroups: параметры отображения подгрупп и каталога (REST v2, MD5).",
        prerequisites="В подключении заданы **App ID** и **secret key**.",
        steps=(
            "1. Выберите подключение с REST-учётными данными.\n"
            "2. Укажите **group_ids** и при необходимости **ugrshowsubgroup** / **ugrshowcatastile**.\n"
            "3. Выполните PUT."
        ),
    ),
    "ucpk-measure-tests": _g(
        "required",
        "warning",
        "УЦПК: Excel из папки медиа — создание мероприятий и обновление реестра (Doc/УЦПК).",
        prerequisites=(
            "Подключение СДО с **App ID**, **secret key**, **веб-логином и паролем**. "
            "Загрузите в **Файлы** шаблон реестра (.xlsx) и укажите его UUID в форме."
        ),
        steps=(
            "1. Задайте ID групп, робота и ресурса реестра (как в legacy tests.py / tests_fpk.py).\n"
            "2. При необходимости измените контрольную дату окончания (**end_date_deadline**).\n"
            "3. Запустите; без Excel COM на сервере: файл не должен быть защищён структурой, либо снимите защиту заранее."
        ),
        warnings="Создаёт мероприятия и меняет ресурсы в СДО; проверьте ID на тестовом стенде.",
    ),
    "archive-persons-from-report": _g(
        "required",
        "warning",
        "Архивация персон (pstatus=1) по строкам отчёта; только СДО, без ESPP и робота 70.",
        prerequisites="**App ID** и **secret key**; известен **ID шаблона отчёта**.",
        steps=(
            "1. Укажите **report_template_id**, при необходимости имя колонки с person id и лимит строк.\n"
            "2. Запустите сценарий; результат и ошибки по строкам смотрите в журнале сценариев."
        ),
        warnings="Изменение статуса персоны в СДО необратимо в рамках бизнес-процесса архивации.",
    ),
    "rpa-robin-run": _g(
        "required",
        "high",
        "Полный цикл РПА-РОБИН: опционально робот 70, отчёт и архивация в СДО, опционально ESPP.",
        prerequisites=(
            "Подключение СДО с **App ID** и **secret**. "
            "При включении ESPP — URL, учётные данные; **пароль ESPP в аудит не пишется**."
        ),
        steps=(
            "1. Заполните параметры отчёта (как в «Архивация из отчёта»).\n"
            "2. При необходимости включите **робот 70** и укажите base URL и **conf_el**.\n"
            "3. При необходимости включите **ESPP** и проверьте поля MTNK/РРО.\n"
            "4. Убедитесь в корректности **verify_tls** для внешних URL.\n"
            "5. Запустите только после проверки параметров на тестовом стенде."
        ),
        warnings=(
            "Внешние системы (робот 70, ESPP). Соблюдайте регламенты ИБ и нарядов. "
            "Ошибки по цепочке смотрите в журнале сценариев."
        ),
    ),
    "assign-arhan-roles": _g(
        "required",
        "info",
        "Назначение и снятие ролей через roles/*/addToPerson и removeFromPerson (подписанный API v2).",
        prerequisites="**App ID** и **secret key** в подключении.",
        steps=(
            "1. Укажите список **person_ids**.\n"
            "2. При необходимости смените **role_add_id** / **role_remove_id** (по умолчанию как в Doc/Arhan.txt: 2327 / 28).\n"
            "3. Нажмите «Назначить роли»."
        ),
    ),
    "extend-measure-end": _g(
        "required",
        "info",
        "Продление даты окончания мероприятий: веб + API (как Doc/prodlenie.txt).",
        prerequisites="**Веб-логин/пароль** и **App ID + secret** в подключении.",
        steps=(
            "1. Заполните строки **measure_id** и **end_date** (YYYY-MM-DD) или вставьте многострочный список.\n"
            "2. При другом стенде уточните **constructor_date_field** для Save content.\n"
            "3. Запустите продление."
        ),
    ),
    "analyze-login-export": _g(
        "none",
        "info",
        "Разбор выгрузки логов входа (pipe-separated); подключение СДО не используется.",
        prerequisites="Файл **.csv** или **.txt** с колонками, разделёнными **|** (как в Doc/get_logs.txt).",
        steps=(
            "1. Загрузите файл через поле загрузки (создаётся stored file).\n"
            "2. Убедитесь, что в форме подставился **stored_file_id**.\n"
            "3. Нажмите «Разобрать файл». Копирование с UNC не выполняется."
        ),
    ),
    "change-rd-web-password": _g(
        "none",
        "warning",
        "Смена паролей на портале **RD Web**, не Mirapolis; пароли в аудит не попадают.",
        prerequisites=(
            "URL страницы **password.aspx**, при необходимости cookie TSWA и домен **DOMAIN\\\\user**."
        ),
        steps=(
            "1. Заполните URL и многострочный список учёток: `login<TAB>старый<TAB>новый`.\n"
            "2. Проверьте **verify_tls** для вашего стенда.\n"
            "3. Запустите смену паролей. Соблюдайте политику ИБ."
        ),
        warnings="Действия выполняются во внешнем портале RD Web.",
    ),
    "measure-enroll": _g(
        "required",
        "info",
        "Массовая запись на мероприятие (POST) или снятие (DELETE) через measureRegistration.",
        prerequisites="**App ID** и **secret key** в подключении.",
        steps=(
            "1. Укажите **measure_id** и список **person_ids**.\n"
            "2. Включите **Снять с мероприятия**, если нужен DELETE вместо POST.\n"
            "3. Запустите сценарий."
        ),
    ),
    "report-fetch": _g(
        "required",
        "info",
        "Получение JSON отчёта по шаблону; результат — таблица в ответе API (фрагмент в журнале).",
        prerequisites="**App ID** и **secret key**.",
        steps=(
            "1. Укажите **report_template_id** и при необходимости **max_rows**.\n"
            "2. Запустите; смотрите тело ответа и запись в журнале сценариев."
        ),
    ),
    "persons-import-from-file": _g(
        "required",
        "warning",
        "Обновление полей пользователей из Excel через PUT /persons/{id}.",
        prerequisites=(
            "Файл **.xlsx**: строка 1 — заголовки; столбец **ID** / **personId** / **person_id**; остальные — поля Mirapolis. "
            "**App ID** и **secret**."
        ),
        steps=(
            "1. Загрузите Excel.\n"
            "2. При необходимости задайте **id_column**, **max_rows**.\n"
            "3. Сначала **Dry-run (preview)** для проверки, затем **Импортировать**."
        ),
    ),
    "certificates-export": _g(
        "required",
        "info",
        "Выгрузка списка сертификатов (GET certificates) с лимитом и опциональным фильтром personId.",
        prerequisites="**App ID** и **secret key**.",
        steps=(
            "1. Задайте **max_rows** и при необходимости **person_id**.\n"
            "2. Запустите выгрузку; таблица в JSON в ответе."
        ),
    ),
    "person-groups-export": _g(
        "required",
        "info",
        "Выгрузка групп пользователей (оргструктура) через GET personGroups.",
        prerequisites="**App ID** и **secret key**.",
        steps="1. Укажите **max_rows**. 2. Запустите выгрузку.",
    ),
    "measure-progress-export": _g(
        "required",
        "info",
        "GET measureProgress; режим «только просрочка» по колонке с датой.",
        prerequisites="**App ID** и **secret key**.",
        steps=(
            "1. При необходимости укажите **measure_id**, **max_rows**.\n"
            "2. Для просрочки включите **only_overdue**, задайте **deadline_column** и **as_of_date**.\n"
            "3. Запустите сценарий."
        ),
    ),
    "roles-import-from-file": _g(
        "required",
        "warning",
        "Назначение и снятие ролей по строкам Excel (как Arhan), с опциональными столбцами ролей.",
        prerequisites="Файл **.xlsx**; столбец person id; при отсутствии столбцов ролей используются значения из формы.",
        steps=(
            "1. Загрузите Excel.\n"
            "2. Настройте имена столбцов и **default_role_add_id** / **default_role_remove_id** (0 — не вызывать без столбца).\n"
            "3. **Dry-run**, затем **Применить роли**."
        ),
    ),
    "install-courses-simple": _g(
        "required",
        "warning",
        "Установка курсов из Excel (Robin INSTALL / Техучеба): загрузка SCORM, импорт, Save контента, мероприятие и группа.",
        prerequisites=(
            "Подключение с **веб-логином**, **App ID** и **secret**. "
            "Файл **Excel** по шаблону робота (столбцы B–N; D — имя файла SCORM). "
            "Файлы SCORM и обложек — в **каталоге на сервере API** (поле формы «Папка на сервере»), "
            "имена как в столбцах D и J; альтернатива — zip в **stored_files** через API."
        ),
        steps=(
            "1. Загрузите Excel через UI. Укажите **путь к папке** на машине, где работает backend (крупные пакеты не проходят через загрузчик файлов).\n"
            "2. Задайте **дату актуальности контента** (календарь) или оставьте пустым (+2 года, как в роботе). "
            "При необходимости смените **report_template** для групп контента/мероприятий.\n"
            "3. **constructor_date_field** — имя POST-параметра поля «дата актуальности» в **Save** для **content** "
            "(префикс **constructorfield** + суффикс из метамодели). По умолчанию как у Техучебы; на другом стенде — из "
            "**POST …/lms/Do** при ручном сохранении (DevTools → Network).\n"
            "4. Запустите сценарий; в Excel дописываются content id, имя мероприятия и measure id (как в роботе)."
        ),
        warnings=(
            "Операции в СДО необратимы в рамках бизнес-процесса. "
            "Проверяйте шаблон отчётов и поля конструктора на тестовом стенде."
        ),
    ),
    "install-courses-folder": _g(
        "required",
        "warning",
        "Массовая установка курсов из папки на сервере API (Robin INSTALL): тот же Excel B–N, детальный журнал шагов и preflight.",
        prerequisites=(
            "Выберите **подключение СДО** (URL стенда). Поля **App ID**, **secret key**, **веб-логин и пароль** "
            "подставляются из подключения и при необходимости **можно заменить** вручную. "
            "Папку с **Excel, SCORM и обложками** можно **выбрать на этом ПК** (копия на сервер API) или указать **путь на сервере**."
        ),
        steps=(
            "1. Подготовьте одну папку: **Excel** (шаблон) и файлы по столбцам **D** (zip) и **J** (обложки).\n"
            "2. Нажмите **«Выбрать папку…»** или введите **путь на сервере API**, если файлы уже там.\n"
            "3. Укажите **файл Excel** (если в папке несколько — выберите из списка).\n"
            "4. Проверьте учётные данные (подставляются из подключения) и запустите сценарий; журнал — в ответе API и в **Журнале сценариев**."
        ),
        warnings=(
            "Отчёты **10416/10414**, поле конструктора и прочие технические параметры — по умолчанию как у Техучебы; при смене стенда используйте API или сценарий **install-courses-simple**."
        ),
    ),
    "install-courses-full": _g(
        "required",
        "high",
        "Расширенная установка курсов (Robin «ТУ new»): КДК, направления, теги, компетенции, апробация, опросы и зачисление.",
        prerequisites=(
            "То же, что для упрощённого сценария, плюс расширенный Excel (B–Y, AA). "
            "Для КДК в zip могут лежать файлы, скачиваемые по URL из столбца D."
        ),
        steps=(
            "1. Подготовьте Excel и zip; задайте **start_row** (часто 21).\n"
            "2. Настройте ID шаблонов отчётов и жёсткие choosing_id при отличии от стенда по умолчанию.\n"
            "3. Строки **На установку** — полный цикл; **После апробации** — обновление мероприятия и снятие с группы апробации."
        ),
        warnings=(
            "Внешний **kdk_base_url**, массовые изменения в СДО. "
            "ЦДИ-логика из исходного робота перенесена частично — сверяйте с регламентом."
        ),
    ),
    "upload-courses-browser": _g(
        "required",
        "warning",
        "Полный UI-цикл по Robin «Загрузка курсов в СДО v2» (папка Doc/«Загрузка курсов — Интерфейсный RPA»): импорт пакета, карточка контента, группа, мероприятие.",
        prerequisites=(
            "Исходник UI-робота: **`Doc/Загрузка курсов — Интерфейсный RPA/…v2.itrobot`**. Частый шаблон Excel совпадает с **install-courses-simple** "
            "(столбцы **D** файл, **E** код раздела, **G** группа мероприятий, **K/L** даты) — в форме раскладка **Техучеба / INSTALL** включена по умолчанию. "
            "Подключение СДО с веб-логином; Excel — в API. **Пакеты** — с локального ПК кнопкой «Выбрать папку» (при запуске копируются на API в фоне) или путь на диске сервера, если worker там же. **Playwright** на backend."
        ),
        steps=(
            "1. Загрузите Excel; **выберите папку с пакетами на своём ПК** (или укажите путь только если API работает на той же машине/томе).\n"
            "2. **Запуск в фоне**: сначала отправка пакетов на API (прогресс), затем Celery/Playwright; журнал — **Мониторинг → Задачи**.\n"
            "3. XPath — из `.itrobot`; при смене вёрстки Mirapolis правьте **upload_courses_browser_flow.py**."
        ),
        warnings=(
            "Хрупкие XPath; длительные ожидания импорта. Для продакшена надёжнее **install-courses-simple** / **install-courses-full**."
        ),
    ),
}

# Группировка каталога сценариев по «системе» (для UI). Остальные slug → mirapolis.
SCENARIO_TARGET_SYSTEM: dict[str, TargetSystem] = {
    "rpa-robin-run": "multi",
    "change-rd-web-password": "rd_web",
    "analyze-login-export": "files",
}


def merge_scenario_for_api(raw: dict[str, Any]) -> dict[str, Any]:
    """Объединяет запись реестра сценария с UI-метаданными для ответа API."""
    slug = raw["slug"]
    ui = SCENARIO_UI.get(slug)
    if ui is None:
        desc = (raw.get("description") or "").strip()
        if desc.lower().startswith("импорт robin:"):
            ui = _g(
                "required",
                "warning",
                desc,
                prerequisites=(
                    "Выберите подключение СДО с веб-доступом. "
                    "Для сценариев с файлами используйте выбор папки на форме запуска."
                ),
                steps=(
                    "1. При необходимости укажите параметры/переменные робота.\n"
                    "2. При файловом сценарии выберите папку на ПК или путь к каталогу на сервере API.\n"
                    "3. Запустите в dry-run для проверки шагов, затем в рабочем режиме."
                ),
                warnings=(
                    "Сценарий транспилирован из Robin. "
                    "Проверьте параметры и стенд перед массовым запуском."
                ),
            )
        else:
            ui = _g(
                "optional",
                "info",
                desc or f"Сценарий «{slug}» (импорт .smartscenario, рекордер или конструктор).",
            )
    st = raw.get("scenario_type") or "api"
    if st not in ("api", "browser", "hybrid"):
        st = "api"
    cat = raw.get("category") or "content"
    if cat not in ("content", "measures", "users", "reports", "infra", "orchestrator"):
        cat = "content"
    ts: TargetSystem = SCENARIO_TARGET_SYSTEM.get(slug, "mirapolis")
    merged = {**raw, **ui, "scenario_type": st, "category": cat, "target_system": ts}
    for uss_key in (
        "execution_config",
        "connection_requirements",
        "compatibility_spec",
        "security_policy",
        "artifacts_spec",
    ):
        if uss_key in raw and raw.get(uss_key) is not None:
            merged[uss_key] = raw[uss_key]
    um = raw.get("ui_meta")
    if isinstance(um, dict):
        if um.get("requires_sdo_connection") is False:
            merged["sdo_usage"] = "none"
        elif um.get("sdo_usage") in ("required", "optional", "none"):
            merged["sdo_usage"] = um["sdo_usage"]
        cr = um.get("catalog_risk")
        if cr in ("info", "warning", "high"):
            merged["catalog_risk"] = cr
        g = um.get("guide")
        if isinstance(g, dict):
            cur = merged.get("guide") or {}
            merged["guide"] = {
                "summary": str(g.get("summary", cur.get("summary", ""))),
                "prerequisites": str(g.get("prerequisites", cur.get("prerequisites", ""))),
                "steps": str(g.get("steps", cur.get("steps", ""))),
                "warnings": str(g.get("warnings", cur.get("warnings", ""))),
            }
    return merged
