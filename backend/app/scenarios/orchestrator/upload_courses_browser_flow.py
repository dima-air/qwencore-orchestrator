"""
@file: upload_courses_browser_flow.py
@description: UI-цикл Playwright по Robin «Загрузка курсов в СДО v2» (Doc/Загрузка курсов — Интерфейсный RPA).
@dependencies: openpyxl, playwright (extra [browser])
@created: 2026-03-27
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

# XPath и порядок шагов — из Загрузка курсов в СДО v2.itrobot (Интерфейсный RPA).

XP_LOGIN_USER = '//*[@id="login_form_panel"]/table[1]/tbody/tr[1]/td[2]/input'
XP_LOGIN_PASS = '//*[@id="login_form_panel"]/table[1]/tbody/tr[2]/td[2]/div/input'
XP_LOGIN_SUBMIT = '//*[@id="button_submit_login_form"]'

# Эталон из .rfs (тестовый стенд); на других версиях Mirapolis путь к div[4] часто другой — см. _click_import_course_entry.
XP_IMPORT_COURSE_LINK = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[1]/td/div[2]/div/div[2]/div[4]/div/div/div/div/div[3]/div/a/span[2]"
)
XP_FILE_UPLOAD_TRIGGER = "//span[@class='mira-file-field-upload-button mira_file_field_upload_button']"
XP_BTN_IMPORT_COURSE = "//div[@class='mira-button-caption' and text()= 'Импортировать курс']"

_IMPORT_COURSE_NAME_RE = re.compile(r"импортировать\s*курс|import\s*course", re.IGNORECASE)

XP_MSG_INNER = '//*[@id="system-message-main-container"]/div/div[2]'
XP_MSG_OUTER = '//*[@id="system-message-main-container"]/div'

XP_TAB_MAIN_INFO = '//*[@id="tabscontent-content"]/div[2]/div[1]/div'
XP_DATE_VALIDITY = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div[1]/div[2]/div/div/div[2]/div/div/div[2]/div/div/div[2]/div[1]/div[2]/input"
)
XP_GRADE_MODULE_INPUT = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div[1]/div[2]/div/div/div[2]/div/div/div[7]/div/div/div[2]/div[1]/div[2]/input"
)
XP_COMBO_GRADE_MODULE = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div[1]/div[2]/div/div/div[2]/div/div/div[8]/div/div/div[2]/div[1]/div[2]"
)
XP_SEARCH_MODULE_BTN = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div[1]/div[2]/div/div/div[2]/div/div/div[9]/div/div/div[2]/div[1]/div[3]/div[1]/span"
)
XP_SECTION_SEARCH_INPUT = (
    "//table//tbody//tr//td[2]//div//div[2]//div//div//div//div//div//div[2]//div//div//div//div//div//div//"
    "div[1]//span//div//span[1]//div//input"
)
XP_CHOOSE_ONE = "//div[@class='choose-one']"
XP_COMBO_FROM_SECTION = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div[1]/div[2]/div/div/div[2]/div/div/div[13]/div/div/div[2]/div[1]/div[2]/input"
)
XP_SEARCH_SECTION_BTN2 = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div[1]/div[2]/div/div/div[2]/div/div/div[14]/div/div/div[2]/div[1]/div[3]/div[1]/span"
)

XP_SAVE_CONTENT = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[1]/"
    "div/div/div[2]/div/div/div[1]/div/button/div"
)
XP_PARENT_GROUPS = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[1]/div/div/div/div[2]/div[2]/div[2]/div/div"
)
XP_ADD_GROUP = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[2]/div/div[2]/div/div/div[1]/ul/li/button/div"
)
XP_GROUP_SEARCH_INPUT = (
    "//table//tbody//tr//td[3]//div//div[2]//div//div//div//div//div//div[2]//div//div//div//div//div//"
    "div[1]//span//div//span[1]//div//input"
)
XP_GROUP_CLEAR_ROW = (
    "//table//tbody//tr//td[3]//div//div[2]//div//div//div//div//div//div[2]//div//div//div//div//div//"
    "div[1]//span//div//span[1]//div//div[1]"
)

XP_TAB_MEASURES = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[1]/div/div/div/div[2]/div[1]/div[2]/div[4]/div"
)
XP_ADD_MEASURE = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/table/tbody/tr/td[2]/"
    "div/div[1]/div[4]/div[2]/div/div/div[1]/ul/li[1]/button/div"
)
XP_MEASURE_DATE_START = (
    "//div//div//div[2]//div[1]//div//div//div//div//div[2]//div//div//table//tbody//tr//td//div//div//div//div[2]//"
    "div//div//div[2]//div//div//div[7]//div//div//div[2]//div[1]//div[2]//div//input"
)
XP_MEASURE_DATE_END = (
    "//div//div//div[2]//div[1]//div//div//div//div//div[2]//div//div//table//tbody//tr//td//div//div//div//div[2]//"
    "div//div//div[2]//div//div//div[8]//div//div//div[2]//div[1]//div[2]//div//input"
)
XP_SAVE_MEASURE = (
    "//div//div//div[2]//div[1]//div//div//div//div//div[2]//div[1]//div//div//div//div//div[1]//div//div//div[2]//"
    "div//div//div[1]//div//button//div"
)

XP_ID_COURSE_TEXT = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[2]/div/div[1]/div/div[2]/div/div/div[2]/div/div/div[3]/div/div/div[2]/div[1]/div"
)

XP_MEASURE_PARENT_GROUPS = (
    "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
    "div/div/table/tbody/tr/td[1]/div/div/div/div[2]/div[9]/div[2]/div/div"
)


def _cell_str(ws: Any, col: str, row: int) -> str:
    col = str(col).strip().upper()
    cell = ws[f"{col}{row}"]
    v = cell.value
    if v is not None and str(v).strip():
        return str(v).strip()
    for rng in ws.merged_cells.ranges:
        if cell.coordinate in rng:
            top = ws.cell(rng.min_row, rng.min_col)
            if top.value is not None:
                return str(top.value).strip()
            return ""
    return ""


def _validity_plus_two_years() -> str:
    return (datetime.now() + timedelta(days=730)).strftime("%d.%m.%Y")


def _loc(page: Any, xpath: str) -> Any:
    return page.locator(f"xpath={xpath}").first


async def _sleep_ms(page: Any, ms: int) -> None:
    await page.wait_for_timeout(ms)


async def _login_mirapolis(page: Any, do_url: str, web_login: str, web_password: str) -> None:
    await page.goto(do_url, wait_until="domcontentloaded")
    u = _loc(page, XP_LOGIN_USER)
    if await u.count() == 0:
        for user_sel, pass_sel in (
            ('input[name="user"]', 'input[name="password"]'),
            ("input#user", "input#password"),
        ):
            ul = page.locator(user_sel)
            if await ul.count() > 0:
                await ul.fill(web_login)
                await page.locator(pass_sel).fill(web_password)
                sub = page.locator('input[type="submit"], button[type="submit"]').first
                await sub.click(timeout=15_000)
                await page.wait_for_load_state("networkidle", timeout=120_000)
                return
        raise ValueError("Не найдена форма входа СДО (Robin XPath или user/password)")
    await u.fill(web_login)
    await _loc(page, XP_LOGIN_PASS).fill(web_password)
    await _loc(page, XP_LOGIN_SUBMIT).click()
    await page.wait_for_load_state("networkidle", timeout=120_000)


async def _file_upload_trigger_visible(page: Any) -> bool:
    """После клика «Импортировать курс» должен появиться выбор файла Mirapolis."""
    candidates = (
        "//span[contains(@class,'mira-file-field-upload-button')]",
        "//span[contains(@class,'mira_file_field_upload_button')]",
        "//span[contains(@class,'mira-file-field') and contains(@class,'upload')]",
    )
    for xp in candidates:
        loc = page.locator(f"xpath={xp}").first
        try:
            if await loc.count() > 0 and await loc.is_visible():
                return True
        except Exception:
            continue
    return False


async def _click_import_course_entry(page: Any) -> None:
    """
    Первый клик на странице раздела контента — открыть блок импорта пакета.
    Не полагаемся только на абсолютный XPath из Robin: ищем по роли/тексту, затем эталон.
    """
    try:
        await page.wait_for_load_state("networkidle", timeout=45_000)
    except Exception:
        pass
    await _sleep_ms(page, 600)
    try:
        await page.locator("table tbody").first.wait_for(state="attached", timeout=30_000)
    except Exception:
        pass

    strategy_builders: list[tuple[str, Any]] = [
        ("link_role", lambda: page.get_by_role("link", name=_IMPORT_COURSE_NAME_RE).first),
        ("button_role", lambda: page.get_by_role("button", name=_IMPORT_COURSE_NAME_RE).first),
        ("a_has_text", lambda: page.locator('a:has-text("Импортировать курс")').first),
        (
            "span_to_anchor",
            lambda: page.locator(
                "//*[self::span or self::div][contains(normalize-space(.),'Импортировать курс')]"
                "/ancestor-or-self::a[1]"
            ).first,
        ),
        (
            "clickable_text",
            lambda: page.locator(
                "//*[@role='link' or self::a][contains(normalize-space(.),'Импортировать курс')]"
            ).first,
        ),
        ("robin_xpath", lambda: page.locator(f"xpath={XP_IMPORT_COURSE_LINK}")),
    ]
    errors: list[str] = []
    for label, factory in strategy_builders:
        try:
            loc = factory()
            await loc.wait_for(state="visible", timeout=14_000)
            await loc.scroll_into_view_if_needed()
            await loc.click(timeout=50_000)
            await _sleep_ms(page, 600)
            if await _file_upload_trigger_visible(page):
                return
            errors.append(f"{label}: клик без появления поля файла")
        except Exception as e:
            errors.append(f"{label}: {e!s}"[:240])
    raise ValueError(
        "Не удалось открыть импорт курса: на странице нет ожидаемой ссылки/кнопки «Импортировать курс» "
        "или вёрстка Mirapolis отличается от эталона. Проверьте URL раздела контента и права пользователя. "
        f"Детали: {' | '.join(errors[:5])}"
    )


async def _click_file_upload_trigger(page: Any) -> None:
    """Кнопка выбора файла (Robin XPath или частичный class)."""
    builders = [
        lambda: page.locator("//span[contains(@class,'mira-file-field-upload-button')]").first,
        lambda: page.locator("//span[contains(@class,'mira_file_field_upload_button')]").first,
        lambda: page.locator(f"xpath={XP_FILE_UPLOAD_TRIGGER}").first,
    ]
    last: Exception | None = None
    for b in builders:
        loc = b()
        try:
            await loc.wait_for(state="visible", timeout=20_000)
            await loc.click(timeout=30_000)
            return
        except Exception as e:
            last = e
    raise ValueError(f"Не найден элемент выбора файла пакета (mira-file-field-upload): {last!s}")


async def _click_confirm_import_course_button(page: Any) -> None:
    """Вторая кнопка «Импортировать курс» после загрузки файла (подпись mira-button-caption)."""
    builders = [
        lambda: page.locator(
            "//div[contains(@class,'mira-button-caption')]"
            "[contains(normalize-space(.),'Импортировать курс')]"
        ).first,
        lambda: page.locator(f"xpath={XP_BTN_IMPORT_COURSE}").first,
        lambda: page.get_by_role("button", name=_IMPORT_COURSE_NAME_RE).first,
    ]
    last: Exception | None = None
    for b in builders:
        loc = b()
        try:
            await loc.wait_for(state="visible", timeout=30_000)
            await loc.click(timeout=90_000)
            return
        except Exception as e:
            last = e
    raise ValueError(f"Не нажата кнопка подтверждения импорта: {last!s}")


async def _wait_message_gone(page: Any, xpath: str, timeout_ms: int) -> None:
    loc = page.locator(f"xpath={xpath}")
    try:
        await loc.wait_for(state="visible", timeout=5000)
    except Exception:
        return
    await loc.wait_for(state="hidden", timeout=timeout_ms)


async def _upload_scorm_package(page: Any, scorm_path: Path) -> None:
    await _click_import_course_entry(page)
    await _sleep_ms(page, 400)
    async with page.expect_file_chooser(timeout=90_000) as fc:
        await _click_file_upload_trigger(page)
    chooser = await fc.value
    await chooser.set_files(str(scorm_path.resolve()))
    await _sleep_ms(page, 1000)
    await _wait_message_gone(page, XP_MSG_INNER, 300_000)
    await _click_confirm_import_course_button(page)
    await _sleep_ms(page, 500)
    await _wait_message_gone(page, XP_MSG_OUTER, 600_000)


async def _fill_section_search(page: Any, kod: str) -> None:
    inp = page.locator(f"xpath={XP_SECTION_SEARCH_INPUT}").first
    await inp.wait_for(state="visible", timeout=60_000)
    await inp.fill(kod)
    await _sleep_ms(page, 500)
    await _loc(page, XP_CHOOSE_ONE).click(timeout=60_000)


async def _pick_combo_text(page: Any, container_xpath: str, text: str) -> None:
    await page.locator(f"xpath={container_xpath}").first.click(timeout=30_000)
    await _sleep_ms(page, 500)
    await page.get_by_text(text, exact=True).first.click(timeout=30_000)


async def _post_import_wizard(
    page: Any,
    *,
    kod_razdela: str,
    group_measure: str,
    date_start: str,
    date_stop: str,
) -> str:
    await _loc(page, XP_TAB_MAIN_INFO).click(timeout=30_000)
    await _sleep_ms(page, 500)
    await _loc(page, XP_DATE_VALIDITY).fill(_validity_plus_two_years())
    await _sleep_ms(page, 500)
    await _loc(page, XP_GRADE_MODULE_INPUT).fill("")
    await _sleep_ms(page, 500)
    await _pick_combo_text(page, XP_COMBO_GRADE_MODULE, "Брать оценку из указанного модуля")
    await _sleep_ms(page, 1000)
    await _loc(page, XP_SEARCH_MODULE_BTN).click()
    await _sleep_ms(page, 500)
    await _fill_section_search(page, kod_razdela)
    await _sleep_ms(page, 1000)
    await _pick_combo_text(page, XP_COMBO_FROM_SECTION, "Берется из раздела")
    await _sleep_ms(page, 1000)
    await _loc(page, XP_SEARCH_SECTION_BTN2).click()
    await _sleep_ms(page, 400)
    await _wait_message_gone(page, XP_MSG_OUTER, 30_000)
    await _fill_section_search(page, kod_razdela)
    await _sleep_ms(page, 1000)
    await _loc(page, XP_SAVE_CONTENT).click()
    await _sleep_ms(page, 500)

    await _loc(page, XP_PARENT_GROUPS).click()
    await _sleep_ms(page, 500)
    await _loc(page, XP_ADD_GROUP).click()
    await _sleep_ms(page, 500)
    await page.locator(f"xpath={XP_GROUP_SEARCH_INPUT}").first.click(timeout=30_000)
    await _sleep_ms(page, 500)
    await page.locator(f"xpath={XP_GROUP_CLEAR_ROW}").first.click(timeout=30_000)
    await _sleep_ms(page, 500)
    await page.locator(f"xpath={XP_GROUP_SEARCH_INPUT}").first.fill(group_measure)
    await _sleep_ms(page, 500)
    await _wait_message_gone(page, XP_MSG_OUTER, 30_000)
    await _loc(page, XP_CHOOSE_ONE).click()
    await _sleep_ms(page, 500)

    await _loc(page, XP_TAB_MEASURES).click()
    await _sleep_ms(page, 500)
    await _loc(page, XP_ADD_MEASURE).click()
    await _sleep_ms(page, 500)
    await page.locator(f"xpath={XP_MEASURE_DATE_START}").first.fill(date_start)
    await _sleep_ms(page, 500)
    await page.locator(f"xpath={XP_MEASURE_DATE_END}").first.fill(date_stop)
    await _sleep_ms(page, 500)
    await page.locator(f"xpath={XP_SAVE_MEASURE}").first.click()
    await _sleep_ms(page, 400)
    await _wait_message_gone(page, XP_MSG_OUTER, 30_000)

    raw = (await _loc(page, XP_ID_COURSE_TEXT).inner_text(timeout=30_000)).strip()
    digits = re.sub(r"\D+", "", raw)
    if not digits:
        raise ValueError(f"Не удалось прочитать ID курса из UI: {raw[:120]!r}")
    return digits


async def _attach_measure_group(page: Any, group_measure: str) -> None:
    """Привязка мероприятия к группе (родительские группы) — упрощённо по мотивам Robin."""
    await _loc(page, XP_MEASURE_PARENT_GROUPS).click()
    await _sleep_ms(page, 500)
    await _wait_message_gone(page, XP_MSG_OUTER, 30_000)
    combo_span = (
        "/html/body/div[1]/div/div[2]/table/tbody/tr[2]/td[3]/div/div/div[2]/div/div/div/div/div/div[2]/"
        "div/div/table/tbody/tr/td[2]/div/div[9]/div/div[2]/div/div/div[1]/ul/li[1]/div/div[2]/div[1]/div[1]/div/span/span"
    )
    await page.locator(f"xpath={combo_span}").first.click(timeout=30_000)
    await _sleep_ms(page, 500)
    await page.get_by_text("Выбрать одну", exact=True).first.click(timeout=30_000)
    await _sleep_ms(page, 500)
    g_in = page.locator(f"xpath={XP_GROUP_SEARCH_INPUT}").first
    await g_in.click(timeout=30_000)
    await _sleep_ms(page, 500)
    clr = page.locator(f"xpath={XP_GROUP_CLEAR_ROW}")
    if await clr.count() > 0:
        await clr.first.click(timeout=15_000)
    await g_in.fill(group_measure)
    await _sleep_ms(page, 500)
    await _wait_message_gone(page, XP_MSG_OUTER, 30_000)
    await _loc(page, XP_CHOOSE_ONE).click()


async def run_row_upload_courses_ui(
    page: Any,
    *,
    content_root_url: str,
    scorm_path: Path,
    kod_razdela: str,
    group_measure: str,
    date_start: str,
    date_stop: str,
) -> str:
    await page.goto(content_root_url, wait_until="domcontentloaded", timeout=120_000)
    await _sleep_ms(page, 500)
    if not scorm_path.is_file():
        raise FileNotFoundError(f"Нет файла пакета: {scorm_path}")
    await _upload_scorm_package(page, scorm_path)
    cid = await _post_import_wizard(
        page,
        kod_razdela=kod_razdela,
        group_measure=group_measure,
        date_start=date_start,
        date_stop=date_stop,
    )
    await _attach_measure_group(page, group_measure)
    return cid


def iter_excel_rows(
    excel_path: Path,
    *,
    start_row: int,
    max_rows: int,
    sheet_name: str | None = None,
) -> tuple[Any, Any, list[int]]:
    wb = load_workbook(excel_path, read_only=False, data_only=True)
    if sheet_name and sheet_name.strip():
        sn = sheet_name.strip()
        if sn not in wb.sheetnames:
            names = ", ".join(wb.sheetnames)
            wb.close()
            raise ValueError(f"Лист «{sn}» не найден. Доступны: {names}")
        ws = wb[sn]
    else:
        ws = wb.active
    last = int(ws.max_row or 0)
    end = min(last, start_row + max_rows - 1)
    rows = list(range(start_row, end + 1))
    return wb, ws, rows


def apply_row_result(
    ws: Any,
    row: int,
    course_id: str,
    *,
    gate_col: str,
    course_id_col: str,
) -> None:
    g = str(gate_col).strip().upper()
    q = str(course_id_col).strip().upper()
    ws[f"{g}{row}"] = None
    ws[f"{q}{row}"] = course_id
