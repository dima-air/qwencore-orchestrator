"""
@file: rpa_robin_run.py
@description: Полный цикл Doc/РПА-РОБИН-СДО-ТС-0006-ОБЩЕЕ.txt: робот 70 (опц.), СДО отчёт+архивация, ESPP (опц.).
@created: 2026-03-23
"""

from __future__ import annotations

from typing import Any

from app.scenarios.users.archive_persons_from_report import run_archive_persons_from_report
from app.services.espp_client import run_espp_order_cycle
from app.services.robot70_client import is_service_blocked, service_start, service_stop
from app.services.sdo_client import SDOClient

# Как MTNK / MTNK_TEST в исходном скрипте (id* — строки для JSON ESPP).
MTNK_PRESETS: dict[str, dict[int, dict[str, str]]] = {
    "production": {
        0: {
            "rzdMTNKprocess": "ТС Выполнение регламентных работ (О3.2.2.8)",
            "rzdMTNKsubprocess": "ТС Выполнение регламентных работ ЦТС ПИК",
            "rzdMTNKtnk": "СДО. Мониторинг ИС/АС. Архивация уволенных сотрудников в СДО (1-49 сотрудников)",
            "rzdMTNKjob": "СДО. Мониторинг ИС/АС. Архивация уволенных сотрудников в СДО (1-49 сотрудников)-робот",
            "idProcess": "31",
            "idSubprocess": "218",
            "idTnk": "1047927",
            "idJob": "1123942",
        },
        50: {
            "rzdMTNKprocess": "ТС Выполнение регламентных работ (О3.2.2.8)",
            "rzdMTNKsubprocess": "ТС Выполнение регламентных работ ЦТС ПИК",
            "rzdMTNKtnk": "СДО. Мониторинг ИС/АС. Архивация уволенных сотрудников в СДО (50-100 сотрудников)",
            "rzdMTNKjob": "СДО. Мониторинг ИС/АС. Архивация уволенных сотрудников в СДО (50-100 сотрудников)-робот",
            "idProcess": "31",
            "idSubprocess": "218",
            "idTnk": "1047332",
            "idJob": "1123341",
        },
    },
    "test": {
        0: {
            "rzdMTNKprocess": "ТС Выполнение регламентных работ (О3.2.2.8)",
            "rzdMTNKsubprocess": "ТС Выполнение регламентных работ ЦТС ПИК",
            "rzdMTNKtnk": "Не учтена в перечне ТНК",
            "rzdMTNKjob": "Не учтена в перечне ТНК",
            "idProcess": "31",
            "idSubprocess": "245",
            "idTnk": "396614",
            "idJob": "420617",
        },
    },
}


def mtnk_fields_for_count(preset: str, count: int) -> dict[str, str]:
    table = MTNK_PRESETS.get(preset) or MTNK_PRESETS["production"]
    keys_sorted = sorted(table.keys(), reverse=True)
    i = 0
    while i < len(keys_sorted) and count < keys_sorted[i]:
        i += 1
    band = keys_sorted[min(i, len(keys_sorted) - 1)]
    row = table[band]
    return {str(k): str(v) for k, v in row.items()}


def _local_ipv4() -> str:
    """Резервный IP для ESPP, если robot_client_ip не задан (без import socket — совместимость с импортом .smartscenario)."""
    return "127.0.0.1"


def run_rpa_robin(
    client: SDOClient,
    *,
    report_template_id: int,
    person_id_column: str = "ID",
    max_report_rows: int = 500,
    robot70_enabled: bool = False,
    robot70_base_url: str = "",
    robot_conf_el: str = "",
    robot_client_ip: str = "",
    espp_enabled: bool = False,
    espp_base_url: str = "",
    espp_user: str = "",
    espp_password: str = "",
    ek_robot: str = "",
    rro_code: str = "",
    assignee: str = "",
    job_operation: str = "Вход в Систему дистанционного обучения",
    work_time: str = "00:02",
    mtnk_preset: str = "production",
    espp_delay_seconds: int = 0,
    verify_tls_external: bool = True,
) -> dict[str, Any]:
    robot_blocked = False
    robot_start_ok: bool | None = None
    robot_end_ok: bool | None = None
    start_payload: dict[str, Any] | None = None

    base_robot = robot70_base_url.strip()
    conf = robot_conf_el.strip()
    ip = robot_client_ip.strip() or _local_ipv4()

    if robot70_enabled and base_robot and conf:
        try:
            robot_blocked = is_service_blocked(
                base_robot,
                conf_el=conf,
                client_ip=ip,
                verify_tls=verify_tls_external,
            )
        except Exception as e:
            return {
                "updated": 0,
                "total": 0,
                "errors": [{"phase": "robot70_block", "error": str(e)[:400]}],
                "report_data_rows": 0,
                "report_fetched_ok": False,
                "robot_blocked": False,
                "robot_start_ok": None,
                "robot_end_ok": None,
                "espp": None,
            }

        if robot_blocked:
            return {
                "updated": 0,
                "total": 0,
                "errors": [],
                "report_data_rows": 0,
                "report_fetched_ok": False,
                "robot_blocked": True,
                "robot_start_ok": None,
                "robot_end_ok": None,
                "espp": None,
            }

        start_payload = service_start(
            base_robot,
            conf_el=conf,
            client_ip=ip,
            verify_tls=verify_tls_external,
        )
        robot_start_ok = start_payload is not None

    robot_end_ok: bool | None = None
    archive: dict[str, Any] = {}
    espp_result: dict[str, Any] | None = None

    try:
        archive = run_archive_persons_from_report(
            client,
            report_template_id=report_template_id,
            person_id_column=person_id_column,
            max_report_rows=max_report_rows,
        )
        report_ok = bool(archive.get("report_fetched_ok"))
        count_rows = int(archive.get("report_data_rows") or 0)

        if espp_enabled and report_ok and espp_base_url.strip() and espp_user and espp_password:
            preset = mtnk_preset if mtnk_preset in MTNK_PRESETS else "production"
            mtnk = mtnk_fields_for_count(preset, count_rows)
            resolution = f"Перемещено в архив {count_rows} пользователей"
            espp_result = run_espp_order_cycle(
                base_url=espp_base_url.strip(),
                user=espp_user,
                password=espp_password,
                assignee=assignee,
                ek_robot=ek_robot,
                rro_code=rro_code,
                mtnk_fields=mtnk,
                job_operation=job_operation,
                work_time=work_time,
                resolution=resolution,
                delay_seconds=espp_delay_seconds,
                verify_tls=verify_tls_external,
            )
    finally:
        if start_payload is not None and base_robot:
            try:
                robot_end_ok = service_stop(base_robot, start_payload, verify_tls=verify_tls_external) is not None
            except Exception:
                robot_end_ok = False

    report_ok = bool(archive.get("report_fetched_ok"))
    count_rows = int(archive.get("report_data_rows") or 0)

    return {
        "updated": int(archive.get("updated", 0)),
        "total": int(archive.get("total", 0)),
        "errors": list(archive.get("errors", [])),
        "report_data_rows": count_rows,
        "report_fetched_ok": report_ok,
        "robot_blocked": robot_blocked,
        "robot_start_ok": robot_start_ok,
        "robot_end_ok": robot_end_ok,
        "espp": espp_result,
    }
