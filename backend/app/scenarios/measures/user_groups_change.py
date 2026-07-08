"""
@file: user_groups_change.py
@description: PUT measureUserGroups — Doc/user_groups_change.txt.
@created: 2026-03-25
"""

from app.services.sdo_client import SDOClient


def run_user_groups_change(
    client: SDOClient,
    group_ids: list[int],
    *,
    ugrshowsubgroup: str = "2",
    ugrshowcatastile: str = "1",
) -> dict[str, object]:
    updated = 0
    errors: list[dict[str, object]] = []
    payload = {
        "ugrshowsubgroup": ugrshowsubgroup,
        "ugrshowcatastile": ugrshowcatastile,
    }
    for gid in group_ids:
        path = f"lms/service/v2/measureUserGroups/{int(gid)}"
        try:
            r = client.request("PUT", path, payload)
            if r.is_success:
                updated += 1
            else:
                errors.append(
                    {
                        "group_id": gid,
                        "status_code": r.status_code,
                        "body_snippet": r.text[:240],
                    }
                )
        except Exception as e:
            errors.append({"group_id": gid, "error": str(e)[:300]})
    return {"updated": updated, "total": len(group_ids), "errors": errors[:100]}
