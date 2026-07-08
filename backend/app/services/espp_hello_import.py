"""
@file: espp_hello_import.py
@description: Импорт URL, VIEW_QUERY и REST-учётки из Doc/hello.py в запись espp_connections.
@dependencies: pathlib, json, re, sqlalchemy
@created: 2026-03-25
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from sqlalchemy.orm import Session

from app.models.espp_connection import EsppConnection
from app.services.encryption import encrypt_secret

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[4]


def resolve_default_hello_py_path() -> Path:
    """Путь к hello.py из репозитория (как в описании API sync-doc-hello)."""
    return _REPO_ROOT / "Doc" / "Сервер — копия" / "hello.py"


_GET_CHANGE_POST_RE = re.compile(
    r'requests\.post\(\s*"(?P<url>[^"]+)"\s*,\s*'
    r"data='(?P<xml><ROOT\s+operation=\"GetChangeList\"[^>]*>.*?</ROOT>)'"
    r"\.encode\([^)]*\)\s*,\s*"
    r'headers=\{\s*"(?P<hu>EsppUser|EsppPassword)"\s*:\s*"(?P<vu>[^"]*)"\s*,\s*'
    r'"(?P<hp>EsppPassword|EsppUser)"\s*:\s*"(?P<vp>[^"]*)"\s*\}\s*\)',
    re.DOTALL,
)


def _web_base_from_executor(executor_url: str) -> str:
    p = urlparse(executor_url.strip())
    path = (p.path or "").rstrip("/")
    low = path.lower()
    if low.endswith("/operationexecutor"):
        path = path[: -len("/OperationExecutor")]
    if not path or path == "/":
        path = ""
    return urlunparse((p.scheme, p.netloc, path or "/", "", "", "")).rstrip("/") or (
        f"{p.scheme}://{p.netloc}"
    )


def _parse_espp_get_change_list_from_hello(text: str) -> tuple[str, str, str, str]:
    m = _GET_CHANGE_POST_RE.search(text)
    if not m:
        raise ValueError(
            "В hello.py не найден вызов requests.post с operation=GetChangeList "
            "(ожидается шаблон как в Doc/Сервер — копия/hello.py)."
        )
    url = m.group("url").strip()
    xml = m.group("xml")
    jm = re.search(r">(\{.*\})</ROOT>\s*$", xml, re.DOTALL)
    if not jm:
        raise ValueError("Не извлечён JSON из тела ROOT GetChangeList в hello.py.")
    inner_json = jm.group(1)
    # В исходном hello.py внутри data='...' кавычки VIEW_QUERY экранированы как \\"
    # для Python-строки; для json.loads нужна одна обратная косая перед ".
    inner_json = re.sub(r'\\{2}"', r'\\"', inner_json)
    try:
        payload = json.loads(inner_json)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON во фрагменте VIEW_QUERY в hello.py не разобран: {e}") from e
    if not isinstance(payload, dict) or "VIEW_QUERY" not in payload:
        raise ValueError("В JSON внутри GetChangeList нет ключа VIEW_QUERY.")
    view_query = str(payload["VIEW_QUERY"])
    hk1, v1, _hk2, v2 = m.group("hu"), m.group("vu"), m.group("hp"), m.group("vp")
    user = v1 if hk1 == "EsppUser" else v2
    password = v2 if hk1 == "EsppUser" else v1
    if not user.strip() or not password.strip():
        raise ValueError("EsppUser или EsppPassword пусты в hello.py.")
    return url, view_query, user.strip(), password.strip()


def sync_connection_by_id_from_hello_file(
    db: Session,
    *,
    connection_id: uuid.UUID,
    hello_path: Path,
    verify_tls_override: bool | None,
) -> EsppConnection:
    raw = hello_path.read_text(encoding="utf-8", errors="replace")
    rest_url, view_query, user, password = _parse_espp_get_change_list_from_hello(raw)
    row = db.get(EsppConnection, connection_id)
    if row is None:
        raise ValueError("Подключение не найдено")
    row.rest_base_url = rest_url
    row.default_view_query = view_query
    row.rest_user_enc = encrypt_secret(user)
    row.rest_password_enc = encrypt_secret(password)
    row.web_base_url = _web_base_from_executor(rest_url)
    if verify_tls_override is not None:
        row.verify_tls = verify_tls_override
    else:
        row.verify_tls = rest_url.lower().startswith("https://")
    logger.info(
        "hello import: connection_id=%s rest_base_len=%s view_query_len=%s",
        connection_id,
        len(rest_url),
        len(view_query),
    )
    return row
