"""
@file: sdo_client.py
@description: HTTP-клиент API Mirapolis СДО (MD5 sign по образцу Doc/api_sdo.txt).
@dependencies: httpx
@created: 2026-03-23
"""

import hashlib
from typing import Any
from urllib.parse import urljoin

import httpx

from app.services.httpx_tls import httpx_verify


def _md5_sign(url: str, query_string: str) -> str:
    return hashlib.md5(f"{url}?{query_string}".encode()).hexdigest().upper()


def _query_string_for_sign(sort_data: dict[str, Any]) -> str:
    """
    Строка key=value&... для MD5(sign) в том же порядке, что Doc/api_sdo.txt:
    сначала ключи исходного data (по алфавиту), затем appid и secretkey — не полная
    лексикографическая сортировка всех полей (иначе limit окажется между appid и secretkey).
    """
    return "&".join(f"{k}={v}" for k, v in sort_data.items())


class SDOClient:
    """Клиент вызовов API СДО с подписью MD5."""

    def __init__(
        self,
        base_url: str,
        appid: str,
        secretkey: str,
        *,
        verify_tls: bool = True,
        ca_bundle: str = "",
        node_cookie: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self._base = base_url.rstrip("/") + "/"
        self._appid = appid
        self._secretkey = secretkey
        self._verify = httpx_verify(verify_tls, ca_bundle)
        self._node = node_cookie
        self._timeout = timeout
        self._http: httpx.Client | None = None

    def absolute_request_url(self, path: str) -> str:
        """Полный URL пути API без query (для диагностики теста подключения)."""
        return urljoin(self._base, path.lstrip("/"))

    def _client(self) -> httpx.Client:
        if self._http is None:
            self._http = httpx.Client(
                verify=self._verify,
                timeout=self._timeout,
                limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
            )
        return self._http

    def close(self) -> None:
        if self._http is not None:
            self._http.close()
            self._http = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def _build_signed_params(self, path: str, data: dict[str, Any]) -> dict[str, Any]:
        url = urljoin(self._base, path.lstrip("/"))
        sort_data: dict[str, Any] = {}
        for key in sorted(data.keys()):
            sort_data[key] = data[key]
        sort_data["appid"] = self._appid
        sort_data["secretkey"] = self._secretkey
        url_data = _query_string_for_sign(sort_data)
        sign = _md5_sign(url, url_data)
        out = {k: v for k, v in sort_data.items() if k != "secretkey"}
        out["sign"] = sign
        return out

    def request(
        self,
        method: str,
        path: str,
        data: dict[str, Any] | None = None,
    ) -> httpx.Response:
        payload = dict(data or {})
        params = self._build_signed_params(path, payload)
        url = urljoin(self._base, path.lstrip("/"))
        cookies: dict[str, str] = {}
        if self._node:
            cookies["SRVNAME"] = self._node
        m = method.upper()
        client = self._client()
        if m == "GET":
            return client.get(url, params=params, cookies=cookies)
        if m in ("POST", "PUT", "DELETE"):
            return client.request(m, url, data=params, cookies=cookies)
        raise ValueError(f"Неподдерживаемый метод: {method}")
