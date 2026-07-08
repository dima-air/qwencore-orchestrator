"""
@file: espp_sm9_flow.py
@description: Асинхронная цепочка SM9 (создание наряда ЕСПП) — общая логика для httpx и Playwright APIRequest.
@dependencies: json, re, urllib.parse
@created: 2026-03-25
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from typing import Any, Protocol
from urllib.parse import urljoin

import httpx


class Sm9HttpPort(Protocol):
    """Транспорт POST/GET для SM9 (cookies/сессия — на стороне реализации)."""

    async def post(self, url: str, *, data: dict[str, Any] | None = None) -> tuple[bool, str]:
        ...

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[bool, str]:
        ...


class HttpxSm9Port:
    """Обертка над синхронным httpx.Client (to_thread на каждый вызов)."""

    def __init__(self, session: httpx.Client) -> None:
        self._s = session

    async def post(self, url: str, *, data: dict[str, Any] | None = None) -> tuple[bool, str]:
        def _do() -> tuple[bool, str]:
            r = self._s.post(url, data=data or {})
            return r.is_success, r.text

        return await asyncio.to_thread(_do)

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[bool, str]:
        def _do() -> tuple[bool, str]:
            r = self._s.get(url, params=params or {}, headers=headers or {})
            return r.is_success, r.text

        return await asyncio.to_thread(_do)


class PlaywrightSm9Port:
    """Playwright APIRequestContext (cookie jar контекста браузера)."""

    def __init__(self, request: Any) -> None:
        self._rq = request

    async def post(self, url: str, *, data: dict[str, Any] | None = None) -> tuple[bool, str]:
        resp = await self._rq.post(url, form=data or {})
        return resp.ok, await resp.text()

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[bool, str]:
        resp = await self._rq.get(url, params=params or {}, headers=headers or {})
        return resp.ok, await resp.text()


def _sm9_root(url: str) -> str:
    return url.strip().rstrip("/")


def _sm9_response_snippet(text: str, max_len: int = 140) -> str:
    """Короткий фрагмент ответа SM9 для сообщения об ошибке (без утечки больших тел)."""
    t = text.replace("\ufeff", "").replace("\r", " ").replace("\n", " ").strip()
    if not t:
        return "(пусто)"
    if len(t) > max_len:
        return f"{t[:max_len]}…"
    return t


def _fix_sm9_pseudo_json(text: str) -> dict[str, Any]:
    """SM9 list.do returns JS-like objects with bare `messages` and `items` keywords.
    Safely quote only bare (unquoted) occurrences, guard against empty/HTML responses."""
    raw = text.replace("\ufeff", "")
    stripped = raw.strip()
    if not stripped:
        raise ValueError("SM9 вернул пустой ответ при запросе списка ТНК (list.do)")
    if stripped.startswith("<"):
        raise ValueError(
            "SM9 вернул HTML вместо JSON при запросе списка ТНК (возможно, сессия истекла). "
            f"Фрагмент: {_sm9_response_snippet(stripped)}"
        )
    fixed = re.sub(r'(?<!["\w])messages(?!["\w])', '"messages"', stripped)
    fixed = re.sub(r'(?<!["\w])items(?!["\w])', '"items"', fixed)
    try:
        return json.loads(fixed)
    except json.JSONDecodeError as e:
        raise ValueError(
            "SM9 list.do: ответ не похож на JSON (часто пустое тело, пока список ТНК не готов). "
            f"Ошибка разбора: {e}. Фрагмент: {_sm9_response_snippet(fixed)}"
        ) from e


async def _fetch_sm9_tnk_list_json(
    port: Sm9HttpPort,
    *,
    base: str,
    token: str,
    key: str,
    start_idx: int,
    limit: int,
    do_refocus: Callable[[], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """
    GET sm/list.do с повторами: SM9 иногда отдаёт пустое/не-JSON тело сразу после focus
    на поле подпроцесса — нужна задержка и повторы (иногда повторный event 9).
    """
    params: dict[str, Any] = {"start": start_idx, "limit": limit, "thread": 1, token: key}
    headers = {"X-client": "extclient"}
    last_body = ""
    refocus_used = False
    for attempt in range(12):
        ok_l, last_body = await port.get(
            f"{base}/sm/list.do",
            params=params,
            headers=headers,
        )
        if not ok_l:
            await asyncio.sleep(0.35 + attempt * 0.22)
            continue
        try:
            return _fix_sm9_pseudo_json(last_body)
        except ValueError:
            if (
                do_refocus is not None
                and not refocus_used
                and attempt >= 5
                and start_idx == 0
            ):
                refocus_used = True
                await do_refocus()
            await asyncio.sleep(0.45 + attempt * 0.28)
            continue
    raise ValueError(
        "Не удалось получить список ТНК (list.do) после нескольких попыток. "
        f"Фрагмент последнего ответа: {_sm9_response_snippet(last_body)}"
    )


async def run_sm9_order(
    port: Sm9HttpPort,
    *,
    web_base_url: str,
    login: str,
    password: str,
    recordid: str,
    process: str,
    subprocess: str,
    tnk_name: str,
    assignment: str,
    assignee: str,
    resolution: str,
    full_description: str,
    short_description: str,
) -> dict[str, Any]:
    """
    Возвращает dict: result_status (0=ESPP down, 1=error, 2=success), result_text, orderid.
    """
    base = _sm9_root(web_base_url)
    result_status = 1
    result_text = ""
    orderid: str | None = None
    token = ""
    key = ""
    transaction = 0

    ok0, t0 = await port.post(
        f"{base}/sm/index.do",
        data={
            "user.id": login,
            "L.language": "ru",
            "type": "login",
            "old.password": password,
            "xHtoken": "",
            "event": 0,
        },
    )
    if not ok0:
        return {"result_status": 0, "result_text": "ЕСПП недоступно", "orderid": None}

    tokens = re.findall(r"csrfToken.+ = '.+'", t0)
    if len(tokens) != 2:
        return {
            "result_status": 1,
            "result_text": "Произошла ошибка: не удалось войти в ЕСПП. Попробуйте ещё раз.",
            "orderid": None,
        }

    token = tokens[0][17 : len(tokens[0]) - 1]
    key = tokens[1][18 : len(tokens[1]) - 1]

    try:
        transaction = 0
        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "list",
                "tablename": "Todo",
                "formname": "sc.manage.ToDo.g",
                "var/L.switch.inbox": "Todo",
                token: key,
                "thread": 0,
                "event": 21,
                "transaction": transaction,
            },
        )

        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                "formname": "FilterAdvFind",
                "var/L.tablename": "cm3r",
                token: key,
                "thread": 1,
                "event": 273,
                "transaction": transaction,
            },
        )
        transaction += 1

        ok_find, r_find_t = await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                "instance/header/number": recordid,
                "var/L.tablename": "cm3r",
                token: key,
                "formname": "FilterAdvFind",
                "event": 6,
                "transaction": transaction,
                "thread": 1,
            },
        )
        if not ok_find:
            raise ValueError("Ошибка поиска изменения")
        transaction += 1
        r_find_text = r_find_t

        end_m = re.findall(
            r'name="instance/requestedDate".+?value="(\d\d/\d\d/\d\d \d\d:\d\d:\d\d)"',
            r_find_text.replace("\n", ""),
        )
        if len(end_m) != 0:
            end = end_m[0]
            result_text += f"Найден срок реализации: {end}<br>"
        else:
            raise ValueError("Не удалось найти срок реализации")

        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                token: key,
                "formname": "hpc.CM.change",
                "event": 23,
                "transaction": transaction,
                "thread": 1,
            },
        )
        transaction += 1

        data_dict: dict[str, Any] = {
            "type": "detail",
            "instance/header/assign.dept": assignment,
            "instance/hpc.assignee": assignee,
            "instance/hpc.resolution.code": "выполнен",
            "instance/close/closing.comments/closing.comments": resolution,
            "instance/rzd.process": process,
            "instance/rzd.subprocess": subprocess,
            "instance/hpc.status": "1-Направлен в группу",
            token: key,
            "formname": "hpc.CM.task",
            "event": 4,
            "transaction": transaction,
            "thread": 1,
        }
        data_dict["instance/header/planned.end"] = end
        if short_description:
            data_dict["instance/middle/brief.desc"] = short_description
        if full_description:
            data_dict["instance/description.structure/description/description"] = full_description

        ok_o, r_order_t = await port.post(f"{base}/sm/detail.do", data=data_dict)
        if not ok_o:
            raise ValueError("Ошибка создания наряда")
        transaction += 1
        orderid_m = re.findall(r"НАР\d+\-\d+-ИЗМ", r_order_t)
        if len(orderid_m) != 0:
            orderid = orderid_m[0]
            result_text += f"Создан наряд по изменению: {orderid}<br>"
        else:
            result_text += (
                "Не удалось создать наряд по изменению с первого раза. "
                "Будет осуществлена 2 попытка<br>"
            )
            data_dict["transaction"] = transaction
            ok_o2, r_order2_t = await port.post(f"{base}/sm/detail.do", data=data_dict)
            if not ok_o2:
                raise ValueError("Ошибка второй попытки создания наряда")
            transaction += 1
            orderid_m2 = re.findall(r"НАР\d+\-\d+-ИЗМ", r_order2_t)
            if len(orderid_m2) != 0:
                orderid = orderid_m2[0]
                result_text += f"Создан наряд по изменению со 2 попытки: {orderid}<br>"
            else:
                raise ValueError("Не удалось создать наряд по изменению, даже со 2 попытки")
        assert orderid is not None

        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                token: key,
                "focus": "instance/rzd.subprocess",
                "formname": "hpc.CM.task",
                "event": 9,
                "transaction": transaction,
                "thread": 1,
            },
        )
        transaction += 1

        await asyncio.sleep(1.0)

        async def refocus_subprocess_field() -> None:
            nonlocal transaction
            await port.post(
                f"{base}/sm/detail.do",
                data={
                    "type": "detail",
                    token: key,
                    "focus": "instance/rzd.subprocess",
                    "formname": "hpc.CM.task",
                    "event": 9,
                    "transaction": transaction,
                    "thread": 1,
                },
            )
            transaction += 1
            await asyncio.sleep(0.8)

        more_recs = True
        start_idx = 0
        limit = 100
        tnk_num = -1
        while more_recs:
            response = await _fetch_sm9_tnk_list_json(
                port,
                base=base,
                token=token,
                key=key,
                start_idx=start_idx,
                limit=limit,
                do_refocus=refocus_subprocess_field if start_idx == 0 else None,
            )
            more_recs = response["model"]["moreRecs"]
            tnk_list = response["model"]["instance"]
            tnk_hit = [t for t in tnk_list if t.get("name") == tnk_name]
            if len(tnk_hit) > 0:
                tnk_num = tnk_hit[0]["___rowid"]
                more_recs = False
            else:
                result_text += (
                    f"Не удалось найти ТНК в списке с {start_idx} по {start_idx + limit - 1}. "
                    "Переход на следующую страницу списка ТНК<br>"
                )
                start_idx += limit
        if tnk_num >= 0:
            result_text += f"ТНК найдена в строке №{tnk_num}<br>"
        else:
            raise ValueError("Не удалось найти ТНК")

        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "list",
                token: key,
                "formname": "rzdpmodtechmap.qbe",
                "tablename": "rzdpmodtechmap",
                "row": tnk_num,
                "event": 0,
                "transaction": transaction,
                "thread": 1,
            },
        )
        transaction += 1

        ok_w, r_work_t = await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                token: key,
                "formname": "hpc.CM.task",
                "event": 14,
                "instance/header/planned.end": end,
                "transaction": transaction,
                "thread": 1,
            },
        )
        if not ok_w:
            raise ValueError("Ошибка взятия в работу")
        transaction += 1
        status_m = re.findall(r'id="X147Readonly".+?value="(.+?)"', r_work_t)
        if len(status_m) == 0:
            raise ValueError("Не удалось найти статус после взятия в работу")
        st = status_m[0]
        result_text += f"Статус наряда по изменению: {st}<br>"
        if st != "2-В работе":
            raise ValueError("Ошибка перехода в статус 2-В работе")

        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                token: key,
                "formname": "hpc.CM.task",
                "event": 29,
                "transaction": transaction,
                "thread": 1,
            },
        )
        transaction += 1

        await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "messagebox",
                token: key,
                "event": 0,
                "transaction": transaction,
                "thread": 1,
            },
        )
        transaction += 1

        ok_d, r_done_t = await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                token: key,
                "formname": "hpc.CM.task",
                "event": 19,
                "transaction": transaction,
                "thread": 1,
            },
        )
        if not ok_d:
            raise ValueError("Ошибка выполнения")
        transaction += 1
        status_m = re.findall(r'id="X147Readonly".+?value="(.+?)"', r_done_t)
        if len(status_m) == 0:
            raise ValueError("Не удалось найти статус после выполнения")
        st = status_m[0]
        result_text += f"Статус наряда по изменению: {st}<br>"
        if st != "4-Выполнен":
            raise ValueError("Ошибка перехода в статус 4-Выполнен")

        ok_c, r_close_t = await port.post(
            f"{base}/sm/detail.do",
            data={
                "type": "detail",
                token: key,
                "formname": "hpc.CM.task",
                "event": 20,
                "transaction": transaction,
                "thread": 1,
            },
        )
        if not ok_c:
            raise ValueError("Ошибка закрытия")
        transaction += 1
        status_m = re.findall(
            rf"<tr.+?{re.escape(str(orderid))}.+?hpc.status.+?\>(.+?)\<",
            r_close_t.replace("\n", ""),
        )
        if len(status_m) == 0:
            raise ValueError("Не удалось закрыть наряд")
        st = status_m[0]
        if st != "5-Закрыт":
            raise ValueError("Ошибка перехода в статус 5-Закрыт")
        result_text += "Статус наряда по изменению: 5-Закрыт"
        result_status = 2

    except Exception as err:
        result_text += f"Произошла ошибка: {err}"
        result_status = 1

    if token and key:
        try:
            await port.post(
                f"{base}/sm/detail.do",
                data={
                    "type": "detail",
                    "event": 999,
                    "_tpzEventSource": "x",
                    "formname": "hpc.RQ.update",
                    token: key,
                    "transaction": transaction,
                    "thread": 1,
                },
            )
            await port.get(urljoin(base, "/sm/cwc/logoutcleanup.jsp"))
        except Exception:
            pass

    return {"result_status": result_status, "result_text": result_text, "orderid": orderid}
