"""AccountRepository — durable approval state for sign-in review.

Uses the existing lasermcp_projects table (id prefix account:) so serverless
instances share the same review queue without a new migration.
"""

from __future__ import annotations

from typing import Any

from persist.env import uses_supabase_app_db
from persist.supabase_rest import rest, rows, upsert

_PREFIX = "account:"
_TABLE = "lasermcp_projects"


def _project_id(user_id: str) -> str:
    return f"{_PREFIX}{user_id}"


def _from_project(row: dict[str, Any]) -> dict[str, Any] | None:
    payload = row.get("payload")
    if not isinstance(payload, dict):
        return None
    account = dict(payload)
    uid = str(account.get("id") or str(row.get("id") or "")[len(_PREFIX) :])
    if not uid:
        return None
    account["id"] = uid
    return account


def list_accounts() -> list[dict[str, Any]]:
    if not uses_supabase_app_db():
        return []
    found = rows(_TABLE, id=f"like.{_PREFIX}*", limit=1000)
    out: list[dict[str, Any]] = []
    for row in found:
        account = _from_project(row)
        if account:
            out.append(account)
    return out


def get_account(user_id: str) -> dict[str, Any] | None:
    uid = str(user_id or "").strip()
    if not uid or not uses_supabase_app_db():
        return None
    found = rows(_TABLE, id=f"eq.{_project_id(uid)}", limit=1)
    if not found:
        return None
    return _from_project(found[0])


def upsert_account(account: dict[str, Any]) -> dict[str, Any]:
    if not uses_supabase_app_db():
        raise RuntimeError("supabase app db is not configured")
    uid = str(account.get("id") or "").strip()
    if not uid:
        raise ValueError("account id required")
    body = {"id": _project_id(uid), "payload": dict(account)}
    saved = upsert(_TABLE, body, conflict="id")
    if isinstance(saved, list) and saved:
        return _from_project(saved[0]) or dict(account)
    return dict(account)


def delete_account(user_id: str) -> None:
    uid = str(user_id or "").strip()
    if not uid or not uses_supabase_app_db():
        return
    rest(_TABLE, method="DELETE", params={"id": f"eq.{_project_id(uid)}"})
