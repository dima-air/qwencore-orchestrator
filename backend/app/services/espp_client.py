"""
@file: espp_client.py
@description: Клиент ESPP OperationExecutor (XML-тело POST, заголовки EsppUser/EsppPassword).
@dependencies: httpx, requests
@created: 2026-03-23
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
import requests

from app.services.espp_diag_logging import body_snippet, espp_user_hint, log_url_parts
from app.services.httpx_tls import effective_sdo_ca_bundle, httpx_verify

logger = logging.getLogger(__name__)


def espp_error_code_ok(value: object) -> bool:
    """True, если ErrorCode в ответе ЕСПП считается успехом (в т.ч. пустая строка)."""
    if value is None or value is False:
        return True
    if isinstance(value, int) and value == 0:
        return True
    if isinstance(value, str) and value.strip() in ("", "0"):
        return True
    return False


def check_response_espp(response: httpx.Response) -> bool:
    """Проверка ответа ESPP (исправление бага в исходнике: всегда передавать response)."""
    if not response.is_success:
        return False
    if not response.text.strip():
        return False
    try:
        data = response.json()
    except ValueError:
        return False
    if isinstance(data, dict) and not espp_error_code_ok(data.get("ErrorCode")):
        return False
    return True


class _RequestsAsHttpx:
    """Совместимость с полями httpx.Response для кода, вызывающего GetChangeList."""

    __slots__ = ("_raw",)

    def __init__(self, raw: requests.Response) -> None:
        self._raw = raw

    @property
    def is_success(self) -> bool:
        return bool(self._raw.ok)

    @property
    def status_code(self) -> int:
        return int(self._raw.status_code)

    @property
    def text(self) -> str:
        return str(self._raw.text)

    def json(self) -> Any:
        return self._raw.json()


def _executor_url(base: str) -> str:
    b = base.strip().rstrip("/") + "/"
    if b.lower().endswith("operationexecutor/"):
        return b
    return urljoin(b, "OperationExecutor/")


def espp_post(
    base_url: str,
    *,
    user: str,
    password: str,
    operation: str,
    params_obj: dict[str, Any],
    verify_tls: bool = True,
    timeout: float = 120.0,
) -> httpx.Response:
    url = _executor_url(base_url)
    inner = json.dumps(params_obj, ensure_ascii=False)
    body = f'<ROOT operation="{operation}" returnFormat="json">{inner}</ROOT>'
    # Без Content-Type — как requests.post(..., data=bytes) во Flask hello.py.
    headers = {
        "EsppUser": user,
        "EsppPassword": password,
    }
    verify = httpx_verify(verify_tls, effective_sdo_ca_bundle())
    with httpx.Client(verify=verify, timeout=timeout, trust_env=False) as client:
        return client.post(url, content=body.encode("utf-8"), headers=headers)


def _get_change_list_log_step4_json(data: object) -> None:
    """STEP4: краткий бизнес-итог по уже распарсенному JSON (без повторного разбора списка изменений)."""
    if isinstance(data, dict):
        ec = data.get("ErrorCode")
        if not espp_error_code_ok(ec):
            logger.error(
                "ESPP GetChangeList STEP4: business_error ErrorCode=%r Message=%r MessageESPP=%r",
                ec,
                data.get("Message") or data.get("message"),
                data.get("MessageESPP") or data.get("messageESPP"),
            )
            return
        for key in (
            "data",
            "Data",
            "items",
            "result",
            "changes",
            "rows",
            "Records",
            "value",
            "body",
        ):
            v = data.get(key)
            if isinstance(v, list):
                logger.info("ESPP GetChangeList STEP4: ok nested_key=%r items=%s", key, len(v))
                return
        logger.info(
            "ESPP GetChangeList STEP4: ok dict without known list keys json_keys=%s",
            sorted(data.keys())[:24],
        )
    elif isinstance(data, list):
        logger.info("ESPP GetChangeList STEP4: ok top_level_list items=%s", len(data))
    else:
        logger.warning(
            "ESPP GetChangeList STEP4: unexpected json root type=%s", type(data).__name__
        )


def get_change_list(
    base_url: str,
    *,
    user: str,
    password: str,
    view_query: str,
    verify_tls: bool = True,
    timeout: float = 120.0,
) -> _RequestsAsHttpx:
    """GetChangeList — прямой ``requests.post`` без Session, как в hello1.py (только EsppUser/EsppPassword)."""
    url = _executor_url(base_url)
    inner = json.dumps({"VIEW_QUERY": view_query}, ensure_ascii=False)
    body = (
        '<ROOT operation="GetChangeList" fieldList="recordid,title" '
        f'returnFormat="json">{inner}</ROOT>'
    )
    body_b = body.encode("utf-8")
    headers = {
        "EsppUser": user,
        "EsppPassword": password,
    }
    pu = urlparse(url)
    pwd_len = len(password) if password else 0
    post_kwargs: dict[str, Any] = {"data": body_b, "headers": headers, "timeout": timeout}
    https = pu.scheme.lower() == "https"
    if https:
        post_kwargs["verify"] = httpx_verify(verify_tls, effective_sdo_ca_bundle())
        verify_note = f"{type(post_kwargs['verify']).__name__}"
    else:
        verify_note = "omit_http_like_hello1"
    logger.info(
        "ESPP GetChangeList STEP1: url_len=%s scheme=%s netloc=%s path=%s body_bytes=%s inner_json_len=%s "
        "timeout=%s verify_tls_setting=%s https_verify=%s espp_user=%s password_len=%s view_query_len=%s",
        len(url),
        pu.scheme,
        pu.netloc,
        (pu.path or "/")[:120],
        len(body_b),
        len(inner),
        timeout,
        verify_tls,
        verify_note,
        espp_user_hint(user),
        pwd_len,
        len(view_query or ""),
    )
    log_url_parts(logger, logging.INFO, "ESPP GetChangeList STEP1 target", url)
    t0 = time.monotonic()
    try:
        raw = requests.post(url, **post_kwargs)
    except requests.RequestException as e:
        elapsed_ms = (time.monotonic() - t0) * 1000
        logger.error(
            "ESPP GetChangeList STEP2 network_error after %.0f ms: %s scheme=%s netloc=%s espp_user=%s "
            "password_len=%s",
            elapsed_ms,
            e,
            pu.scheme,
            pu.netloc,
            espp_user_hint(user),
            pwd_len,
        )
        raise
    elapsed_ms = (time.monotonic() - t0) * 1000
    ct = raw.headers.get("Content-Type", "")
    rlen = len(raw.text or "")
    logger.info(
        "ESPP GetChangeList STEP2: http_status=%s elapsed_ms=%.0f content_type=%r response_len=%s http_ok=%s",
        raw.status_code,
        elapsed_ms,
        ct,
        rlen,
        raw.ok,
    )
    if not raw.ok:
        logger.error(
            "ESPP GetChangeList STEP2: HTTP error espp_user=%s password_len=%s body_snippet=%r",
            espp_user_hint(user),
            pwd_len,
            body_snippet(raw.text, 900),
        )
    elif 0 < rlen < 80000:
        logger.debug("ESPP GetChangeList STEP2: body_head=%r", body_snippet(raw.text, 400))

    try:
        parsed = raw.json()
    except ValueError as e:
        logger.warning(
            "ESPP GetChangeList STEP3: json_parse_failed err=%s http_status=%s snippet=%r",
            e,
            raw.status_code,
            body_snippet(raw.text, 500),
        )
    else:
        if isinstance(parsed, dict):
            logger.info(
                "ESPP GetChangeList STEP3: json_ok type=dict keys=%s ErrorCode=%r",
                sorted(parsed.keys())[:32],
                parsed.get("ErrorCode"),
            )
        elif isinstance(parsed, list):
            logger.info("ESPP GetChangeList STEP3: json_ok type=list len=%s", len(parsed))
        else:
            logger.info("ESPP GetChangeList STEP3: json_ok type=%s", type(parsed).__name__)
        _get_change_list_log_step4_json(parsed)

    return _RequestsAsHttpx(raw)


def get_task_list(
    base_url: str,
    *,
    user: str,
    password: str,
    view_name: str = ".Регламентные работы и поручения мои",
    verify_tls: bool = True,
    timeout: float = 120.0,
) -> httpx.Response:
    """GetTaskList — в исходнике у ROOT есть fieldList=recordid,status."""
    url = _executor_url(base_url)
    inner = json.dumps({"VIEW_NAME": view_name}, ensure_ascii=False)
    body = (
        f'<ROOT operation="GetTaskList" fieldList="recordid,status" '
        f'returnFormat="json">{inner}</ROOT>'
    )
    headers = {
        "EsppUser": user,
        "EsppPassword": password,
    }
    verify = httpx_verify(verify_tls, effective_sdo_ca_bundle())
    with httpx.Client(verify=verify, timeout=timeout, trust_env=False) as client:
        return client.post(url, content=body.encode("utf-8"), headers=headers)


def save_task(
    base_url: str,
    *,
    user: str,
    password: str,
    fields: dict[str, Any],
    verify_tls: bool = True,
) -> httpx.Response:
    return espp_post(
        base_url,
        user=user,
        password=password,
        operation="SaveTask",
        params_obj=fields,
        verify_tls=verify_tls,
    )


def add_mtnk(
    base_url: str,
    *,
    user: str,
    password: str,
    recordid: str,
    joboperation: str,
    time: str,
    workscope: str = "1",
    verify_tls: bool = True,
) -> httpx.Response:
    payload = {
        "recordid": recordid,
        "joboperation": joboperation,
        "time": time,
        "workscope": workscope,
    }
    return espp_post(
        base_url,
        user=user,
        password=password,
        operation="AddMTNK",
        params_obj=payload,
        verify_tls=verify_tls,
    )


def run_espp_order_cycle(
    *,
    base_url: str,
    user: str,
    password: str,
    assignee: str,
    ek_robot: str,
    rro_code: str,
    mtnk_fields: dict[str, str],
    job_operation: str,
    work_time: str,
    resolution: str,
    delay_seconds: int = 0,
    verify_tls: bool = True,
) -> dict[str, Any]:
    """
    Цикл как в Doc/РПА-РОБИН: GetTaskList → для каждого наряда SaveTask (в работу) → AddMTNK → SaveTask (выполнен).
    """
    notes: list[str] = []
    errors: list[dict[str, Any]] = []
    completed = 0

    r_list = get_task_list(base_url, user=user, password=password, verify_tls=verify_tls)
    if not check_response_espp(r_list):
        return {
            "ok": False,
            "completed": 0,
            "notes": notes,
            "errors": [{"phase": "GetTaskList", "body_snippet": r_list.text[:400]}],
        }

    try:
        orders = r_list.json()
    except ValueError as e:
        return {
            "ok": False,
            "completed": 0,
            "notes": notes,
            "errors": [{"phase": "GetTaskList", "error": str(e)}],
        }

    if not isinstance(orders, list):
        return {
            "ok": False,
            "completed": 0,
            "notes": notes,
            "errors": [{"phase": "GetTaskList", "error": "ожидался JSON-массив нарядов"}],
        }

    if delay_seconds > 0:
        time.sleep(float(delay_seconds))

    for order in orders:
        if not isinstance(order, dict):
            continue
        rid = order.get("recordid")
        status = order.get("status")
        if rid is None:
            continue
        rid_s = str(rid)
        notes.append(f"наряд {rid_s}: статус {status!r}")

        if status == "1-Направлен в группу":
            take_fields: dict[str, Any] = {
                "recordid": rid_s,
                "assignee": assignee,
                "status": "2-В работе",
                "rzdKeRobot": ek_robot,
                "rzdEventCode": rro_code,
            }
            take_fields.update(mtnk_fields)
            r_take = save_task(
                base_url,
                user=user,
                password=password,
                fields=take_fields,
                verify_tls=verify_tls,
            )
            if delay_seconds > 0:
                time.sleep(delay_seconds)
            if not check_response_espp(r_take):
                errors.append(
                    {
                        "recordid": rid_s,
                        "phase": "take_order",
                        "body_snippet": r_take.text[:400],
                    }
                )
                continue
            notes.append(f"наряд {rid_s}: взят в работу")

        r_mtnk = add_mtnk(
            base_url,
            user=user,
            password=password,
            recordid=rid_s,
            joboperation=job_operation,
            time=work_time,
            verify_tls=verify_tls,
        )
        if delay_seconds > 0:
            time.sleep(float(delay_seconds))
        if not check_response_espp(r_mtnk):
            errors.append(
                {
                    "recordid": rid_s,
                    "phase": "AddMTNK",
                    "body_snippet": r_mtnk.text[:400],
                }
            )
            continue
        notes.append(f"наряд {rid_s}: трудозатраты")

        r_done = save_task(
            base_url,
            user=user,
            password=password,
            fields={
                "recordid": rid_s,
                "status": "4-Выполнен",
                "resolution": resolution,
                "resolutionCode": "выполнен при помощи средств автоматизации",
                "rzdKeRobot": ek_robot,
                "rzdEventCode": rro_code,
            },
            verify_tls=verify_tls,
        )
        if not check_response_espp(r_done):
            errors.append(
                {
                    "recordid": rid_s,
                    "phase": "complete_order",
                    "body_snippet": r_done.text[:400],
                }
            )
            continue
        completed += 1
        notes.append(f"наряд {rid_s}: выполнен")

    return {
        "ok": len(errors) == 0,
        "completed": completed,
        "notes": notes,
        "errors": errors[:50],
    }
