"""
@file: arhan_roles.py
@description: Назначение и снятие ролей пользователю — Doc/Arhan.txt.
@created: 2026-03-25
"""

from app.services.sdo_client import SDOClient


def run_assign_roles_arhan(
    client: SDOClient,
    person_ids: list[int],
    *,
    role_add_id: int,
    role_remove_id: int,
) -> dict[str, object]:
    """Для каждого person_id: addToPerson(role_add), затем removeFromPerson(role_remove)."""
    updated = 0
    errors: list[dict[str, object]] = []
    for pid in person_ids:
        pid_i = int(pid)
        person_ok = True
        try:
            r_add = client.request(
                "POST",
                f"lms/service/v2/roles/{int(role_add_id)}/addToPerson/{pid_i}",
                {},
            )
            if not r_add.is_success:
                errors.append(
                    {
                        "person_id": pid_i,
                        "step": "add_role",
                        "status_code": r_add.status_code,
                        "body_snippet": r_add.text[:200],
                    }
                )
                person_ok = False
            r_rem = client.request(
                "POST",
                f"lms/service/v2/roles/{int(role_remove_id)}/removeFromPerson/{pid_i}",
                {},
            )
            if not r_rem.is_success:
                errors.append(
                    {
                        "person_id": pid_i,
                        "step": "remove_role",
                        "status_code": r_rem.status_code,
                        "body_snippet": r_rem.text[:200],
                    }
                )
                person_ok = False
            if person_ok:
                updated += 1
        except Exception as e:
            errors.append({"person_id": pid_i, "error": str(e)[:300]})
    return {"updated": updated, "total": len(person_ids), "errors": errors[:200]}
