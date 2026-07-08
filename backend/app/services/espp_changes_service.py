"""
@file: espp_changes_service.py
@description: Список изменений ЕСПП (GetChangeList через REST OperationExecutor), кеш Redis.
@dependencies: httpx, espp_client, redis (транзитивно от celery[redis])
@created: 2026-03-28
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from typing import Any
from urllib.parse import urlparse

import httpx
import requests

from app.core.config import get_settings
from app.services.espp_client import _executor_url, espp_error_code_ok, get_change_list
from app.services.espp_diag_logging import body_snippet, espp_user_hint, text_fingerprint

logger = logging.getLogger(__name__)

_CACHE_TTL_SEC = 300
_CACHE_PREFIX = "espp_changes"


def _view_query_hash(view_query: str) -> str:
    return hashlib.sha256(view_query.strip().encode("utf-8")).hexdigest()[:24]


def _cache_key(
    connection_id: uuid.UUID,
    view_query: str,
    credential_fingerprint: str | None = None,
) -> str:
    base = f"{_CACHE_PREFIX}:{connection_id}:{_view_query_hash(view_query)}"
    if credential_fingerprint:
        return f"{base}:{credential_fingerprint}"
    return base


def credential_fingerprint_for_cache(rest_login: str, rest_password: str) -> str:
    """Короткий отпечаток пары логин/пароль для ключа Redis (без хранения открытого пароля в ключе как текст)."""
    raw = f"{rest_login.strip()}\0{rest_password}".encode()
    return hashlib.sha256(raw).hexdigest()[:20]


def _parse_get_change_list_json(data: object) -> list[dict[str, Any]]:
    """Достаёт список записей из ответа GetChangeList (массив или обёртка с ErrorCode)."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        if not espp_error_code_ok(data.get("ErrorCode")):
            msg = data.get("Message") or data.get("message") or data.get("error")
            mespp = data.get("MessageESPP") or data.get("messageESPP")
            if mespp:
                msg = f"{msg} [{mespp}]".strip() if msg else str(mespp)
            raise ValueError(
                f"GetChangeList: ErrorCode={data.get('ErrorCode')!r} {msg or ''}".strip()
            )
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
                return [x for x in v if isinstance(x, dict)]
        raise ValueError(
            "GetChangeList: в JSON нет массива изменений (ожидался список или объект со списком)"
        )
    raise ValueError("GetChangeList: ожидался JSON-массив или объект")


def _redis_get_json(key: str) -> list[dict[str, Any]] | None:
    try:
        import redis
    except ImportError:
        return None
    try:
        r = redis.from_url(get_settings().celery_broker_url, decode_responses=True)
        raw = r.get(key)
        if raw is None:
            return None
        data = json.loads(raw)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        return None
    except Exception as e:
        logger.warning("ESPP GetChangeList: пропуск кеша Redis (%s)", e)
        return None


def _redis_set_json(key: str, value: list[dict[str, Any]]) -> None:
    try:
        import redis
    except ImportError:
        return
    try:
        r = redis.from_url(get_settings().celery_broker_url, decode_responses=True)
        r.setex(key, _CACHE_TTL_SEC, json.dumps(value, ensure_ascii=False))
    except Exception as e:
        logger.warning("ESPP GetChangeList: не удалось записать кеш Redis (%s)", e)


def fetch_change_list(
    *,
    rest_base_url: str,
    user: str,
    password: str,
    view_query: str,
    verify_tls: bool = True,
    timeout: float = 120.0,
    cache_connection_id: uuid.UUID | None = None,
    skip_cache: bool = False,
) -> list[dict[str, Any]]:
    """Возвращает список изменений или бросает ValueError.

    При ``cache_connection_id`` и ``skip_cache=False`` результат кешируется в Redis (TTL 5 мин).
    """
    key: str | None = None
    cred_fp = credential_fingerprint_for_cache(user, password)
    rest_pu = urlparse(_executor_url(rest_base_url))
    logger.info(
        "fetch_change_list STAGE_A input: cache_connection_id=%s skip_cache=%s scheme=%s netloc=%s "
        "espp_user=%s password_len=%s view_query_len=%s view_query_fp16=%s cred_fp20=%s",
        cache_connection_id,
        skip_cache,
        rest_pu.scheme,
        rest_pu.netloc,
        espp_user_hint(user),
        len(password) if password else 0,
        len(view_query or ""),
        text_fingerprint(view_query or "", 16),
        cred_fp,
    )
    if cache_connection_id is not None and not skip_cache:
        key = _cache_key(cache_connection_id, view_query, cred_fp)
        cached = _redis_get_json(key)
        if cached is not None:
            logger.info(
                "fetch_change_list STAGE_B redis_HIT connection_id=%s items=%s key_fp=%s",
                cache_connection_id,
                len(cached),
                text_fingerprint(key or "", 12),
            )
            return cached
        logger.info(
            "fetch_change_list STAGE_B redis_MISS connection_id=%s key_fp=%s",
            cache_connection_id,
            text_fingerprint(key or "", 12),
        )

    logger.info("fetch_change_list STAGE_C calling get_change_list (HTTP к ЕСПП)")
    try:
        r = get_change_list(
            rest_base_url,
            user=user,
            password=password,
            view_query=view_query,
            verify_tls=verify_tls,
            timeout=timeout,
        )
    except (httpx.RequestError, requests.RequestException) as e:
        pu = urlparse(_executor_url(rest_base_url))
        logger.error(
            "fetch_change_list: сеть до %s://%s espp_user=%s password_len=%s err=%s",
            pu.scheme,
            pu.netloc,
            espp_user_hint(user),
            len(password) if password else 0,
            e,
        )
        raise ValueError(
            f"Сеть: не удалось обратиться к ЕСПП REST ({pu.scheme}://{pu.netloc}): {e!s}. "
            "Проверьте URL в подключении ЕСПП, DNS и доступность хоста из сети сервера API."
        ) from e
    if not r.is_success:
        logger.error(
            "fetch_change_list: после ответа HTTP %s espp_user=%s body_snippet=%r",
            r.status_code,
            espp_user_hint(user),
            body_snippet(r.text, 800),
        )
        raise ValueError(f"GetChangeList: HTTP {r.status_code}")
    if not (r.text or "").strip():
        logger.error(
            "fetch_change_list: пустое тело при HTTP %s espp_user=%s",
            r.status_code,
            espp_user_hint(user),
        )
        raise ValueError(f"GetChangeList: пустой ответ ЕСПП ({r.status_code})")
    logger.info(
        "fetch_change_list STAGE_D http_ok status=%s response_len=%s",
        r.status_code,
        len(r.text or ""),
    )
    try:
        data = r.json()
    except (ValueError, httpx.DecodingError) as e:
        logger.error(
            "fetch_change_list: JSON.parse error=%s http_status=%s text_snippet=%r",
            e,
            r.status_code,
            body_snippet(r.text, 900),
        )
        raise ValueError("GetChangeList: невалидный JSON") from e
    try:
        out = _parse_get_change_list_json(data)
    except ValueError:
        if isinstance(data, dict):
            logger.error(
                "fetch_change_list: бизнес/разбор JSON ErrorCode=%r Message=%r MessageESPP=%r "
                "json_keys=%s snippet=%r",
                data.get("ErrorCode"),
                data.get("Message") or data.get("message"),
                data.get("MessageESPP") or data.get("messageESPP"),
                sorted(data.keys())[:32],
                body_snippet(r.text, 1200),
            )
        else:
            logger.error(
                "fetch_change_list: разбор ответа json_type=%s snippet=%r",
                type(data).__name__,
                body_snippet(r.text, 1200),
            )
        raise
    logger.info(
        "fetch_change_list STAGE_E parse_ok items=%s http_status=%s",
        len(out),
        r.status_code,
    )
    if key is not None:
        _redis_set_json(key, out)
        logger.info(
            "fetch_change_list STAGE_F redis_SET connection_id=%s items=%s ttl_sec=%s",
            cache_connection_id,
            len(out),
            _CACHE_TTL_SEC,
        )
    return out
