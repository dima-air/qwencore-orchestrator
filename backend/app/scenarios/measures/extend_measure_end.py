"""
@file: extend_measure_end.py
@description: Продление мероприятия — web Save + API measures (Doc/prodlenie.txt).
@created: 2026-03-25
"""

from __future__ import annotations

from datetime import date

import httpx

from app.services.sdo_client import SDOClient


def _fmt_constructor_day(d: date) -> str:
    return f"{d.strftime('%Y-%m-%d')} 00:00:00.000"


def _fmt_measure_end(d: date) -> str:
    return f"{d.strftime('%Y-%m-%d')} 23:59:59.000"


def run_extend_measure_end(
    web_client: httpx.Client,
    do_url: str,
    api_client: SDOClient,
    rows: list[tuple[int, date]],
    *,
    constructor_date_field: str = "constructorfield0eb4c1dbafb94385ada1",
    timeout: float = 60.0,
) -> dict[str, object]:
    """
    Для каждой строки: GET measure → contentid; Grid секций; Save content;
    PUT meenddate. Поле даты в Save задаётся constructor_date_field (зависит от инстанса СДО).
    """
    ok = 0
    errors: list[dict[str, object]] = []

    for measure_id, end_d in rows:
        mid = int(measure_id)
        try:
            r_get = api_client.request(
                "GET",
                f"lms/service/v2/measures/{mid}",
                {"bean_add_fields": "contentid"},
            )
            if not r_get.is_success:
                errors.append(
                    {
                        "measure_id": mid,
                        "step": "get_measure",
                        "status_code": r_get.status_code,
                    }
                )
                continue
            try:
                payload = r_get.json()
            except Exception:
                errors.append({"measure_id": mid, "step": "get_measure_json"})
                continue
            contentid = payload.get("contentid")
            if contentid is None:
                errors.append({"measure_id": mid, "step": "no_contentid"})
                continue
            cid = str(contentid)

            r_grid = web_client.post(
                do_url,
                data={
                    "doaction": "Grid",
                    "type": "contentsectionlist",
                    "id": cid,
                },
                timeout=timeout,
            )
            if not r_grid.is_success:
                errors.append(
                    {
                        "measure_id": mid,
                        "step": "grid_sections",
                        "status_code": r_grid.status_code,
                    }
                )
                continue
            try:
                sections = r_grid.json().get("dataset") or []
            except Exception:
                errors.append({"measure_id": mid, "step": "grid_json"})
                continue

            section_autonumber = ""
            for section in sections:
                if section.get("type") == "modulecontentsection":
                    section_autonumber = str(section.get("csautonumber", ""))
                    break
            if not section_autonumber:
                errors.append({"measure_id": mid, "step": "no_module_section"})
                continue

            save_data = {
                "doaction": "Save",
                "savetype": "content",
                "contentscorecalctype": "3",
                "contentstatuscalctype": "1",
                constructor_date_field: _fmt_constructor_day(end_d),
                "contentid": cid,
                "contentpassscore": "",
                "scorecalcsectionid": section_autonumber,
                "contentstatuscalcsectionid": section_autonumber,
                "cviscurrent": "1",
            }
            r_save = web_client.post(do_url, data=save_data, timeout=timeout)
            if not r_save.is_success:
                errors.append(
                    {
                        "measure_id": mid,
                        "step": "save_content",
                        "status_code": r_save.status_code,
                    }
                )
                continue
            if "Error" in r_save.text:
                errors.append(
                    {
                        "measure_id": mid,
                        "step": "save_content",
                        "error": r_save.text[:400],
                    }
                )
                continue

            r_put = api_client.request(
                "PUT",
                f"lms/service/v2/measures/{mid}",
                {"meenddate": _fmt_measure_end(end_d)},
            )
            if not r_put.is_success:
                errors.append(
                    {
                        "measure_id": mid,
                        "step": "put_meenddate",
                        "status_code": r_put.status_code,
                    }
                )
                continue
            ok += 1
        except Exception as e:
            errors.append({"measure_id": mid, "error": str(e)[:400]})

    return {"updated": ok, "total": len(rows), "errors": errors[:150]}
