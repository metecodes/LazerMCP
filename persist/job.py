"""Attach durable artifacts after CAD write. Does not change geometry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import time

from persist.artifacts import ArtifactRepository
from persist.authz import principal_org_id
from persist.cleanup import cleanup_expired
from persist.orgs import ensure_personal_org
from persist.storage import StorageService, expires_in_hours, ext_for, maybe_webp, sha256_hex, ARTIFACT_TTL_HOURS

_last_gc = 0.0

from keys import current_auth
from persist.env import uses_supabase_app_db
from persist.authz import PUBLIC_ORG_ID

# Files of a saved project version live as long as the version (no 24 h expiry).
# Everything else (guests, drafts, unsaved results) stays temporary for 24 hours.


def _principal() -> dict[str, Any] | None:
    return current_auth.get()


def _org_id(principal: dict[str, Any] | None) -> str:
    if not principal:
        return ""
    oid = principal_org_id(principal)
    if oid:
        return oid
    uid = str(principal.get("id") or principal.get("owner") or "")
    if uid and uid != "admin":
        return ensure_personal_org(uid, str(principal.get("name") or ""))
    return ""


def persist_bytes(
    *,
    organization_id: str,
    kind: str,
    data: bytes,
    mime_type: str,
    source_file_id: str = "",
    durable: bool = True,
    name: str = "",
    project_id: str | None = None,
    version_id: str | None = None,
) -> dict[str, Any]:
    if not data:
        raise ValueError("empty artifact")
    store = StorageService()
    digest = sha256_hex(data)
    ext = ext_for(mime_type, name)
    repo = ArtifactRepository()
    import uuid

    artifact_id = str(uuid.uuid4())
    if durable:
        path = store.durable_path(organization_id, artifact_id, digest, ext)
    else:
        path = store.tmp_path(organization_id, ext)
    expires = None if durable else expires_in_hours(ARTIFACT_TTL_HOURS)
    try:
        store.put(path, data, mime_type)
    except Exception:
        store.put(path, data, mime_type)  # one retry; a second failure reaches the caller
    meta = repo.insert(
        {
            "id": artifact_id,
            "organization_id": organization_id,
            "kind": kind,
            "storage_path": path,
            "file_size": len(data),
            "mime_type": mime_type,
            "hash": digest,
            "expires_at": expires,
            "source_file_id": source_file_id or None,
            "project_id": (project_id or None) if durable else None,
            "version_id": (version_id or None) if durable else None,
        }
    )
    if any(k in meta for k in ("svg", "svg_bytes", "content")):
        raise RuntimeError("artifact metadata must not contain file bodies")
    return meta


def attach_durable_artifacts(result: dict[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Best-effort durable save. Generation success is independent."""
    extra = extra or {}
    global _last_gc
    if time.time() - _last_gc > 3600:
        _last_gc = time.time()
        try:
            cleanup_expired()
        except Exception:
            pass
    principal = _principal()
    org = _org_id(principal) or "public"
    if org == "public" and uses_supabase_app_db():
        org = PUBLIC_ORG_ID
    result["design_generation"] = "DESIGN_GENERATION_SUCCESS"
    result["durable_persistence"] = False
    
    project = result.get("project") or extra.get("project") or {}
    pid = str(project.get("project_id") or "") if isinstance(project, dict) else ""
    vid = str(project.get("version") or "") if pid else ""
    # Kept only for a signed-in owner whose version was saved; guest files stay temporary.
    durable = bool(pid) and org not in ("public", PUBLIC_ORG_ID)
    from boxes_adapter import OUTPUT_DIR, _safe_output_file

    saved: list[dict[str, Any]] = []
    try:
        file_id = str(result.get("file_id") or "")
        if file_id:
            svg = Path(_safe_output_file(file_id)).read_bytes()
            saved.append(
                persist_bytes(
                    organization_id=org,
                    kind="svg",
                    data=svg,
                    mime_type="image/svg+xml",
                    source_file_id=file_id,
                    durable=durable, project_id=pid, version_id=vid,
                    name=file_id,
                )
            )
        preview_id = str(result.get("preview_id") or "")
        if preview_id:
            raw = (OUTPUT_DIR / preview_id).read_bytes()
            data, mime = maybe_webp(raw)
            kind = "preview_webp" if mime == "image/webp" else "preview_png"
            saved.append(
                persist_bytes(
                    organization_id=org,
                    kind=kind,
                    data=data,
                    mime_type=mime,
                    source_file_id=preview_id,
                    durable=durable, project_id=pid, version_id=vid,
                    name=preview_id,
                )
            )
        dxf_id = str(result.get("dxf_id") or "")
        if dxf_id:
            dxf = (OUTPUT_DIR / dxf_id).read_bytes()
            saved.append(
                persist_bytes(
                    organization_id=org,
                    kind="dxf",
                    data=dxf,
                    mime_type="image/vnd.dxf",
                    source_file_id=dxf_id,
                    durable=durable, project_id=pid, version_id=vid,
                    name=dxf_id,
                )
            )
        additional = [(str(sid), "svg", "image/svg+xml") for sid in (result.get("sheet_ids") or [])[1:]]
        additional.extend((str(sid), "assembly_step", "image/svg+xml") for sid in (result.get("assembly_step_ids") or []))
        for key, kind, mime in (("report_id", "report", "application/json"),
                                ("production_report_id", "production_report", "text/markdown"),
                                ("assembly_sheet_id", "assembly_sheet", "text/plain"),
                                ("bom_id", "bom", "text/plain")):
            if result.get(key):
                additional.append((str(result[key]), kind, mime))
        for source_id, kind, mime in additional:
            saved.append(persist_bytes(organization_id=org, kind=kind,
                data=_safe_output_file(source_id).read_bytes(), mime_type=mime,
                source_file_id=source_id, durable=durable, project_id=pid, version_id=vid, name=source_id))
    except Exception:
        result["artifact_persistence"] = "ARTIFACT_PERSISTENCE_FAILED"
        looks = result.get("look_again")
        note = "Durable artifact save failed. Local prototype file may still exist. Do not treat this as a stored customer artifact."
        if isinstance(looks, list):
            looks.append(note)
        elif looks:
            result["look_again"] = [str(looks), note]
        else:
            result["look_again"] = [note]
        return result
    result["durable_persistence"] = durable and bool(saved)
    result["artifact_persistence"] = (
        "ARTIFACT_PERSISTENCE_SUCCESS" if saved else "ARTIFACT_PERSISTENCE_SKIPPED"
    )
    result["artifacts"] = [
        {
            "id": a["id"],
            "kind": a["kind"],
            "file_size": a["file_size"],
            "mime_type": a["mime_type"],
            "hash": a["hash"],
            "expires_at": a.get("expires_at"),
        }
        for a in saved
    ]
    if saved and file_id:
        result["artifact_id"] = saved[0]["id"]
    # /files/ needs the caller's session cookie. MCP clients and shared links do not
    # have it, so attach short-lived Storage signed URLs for the same bytes.
    by_source = {str(a.get("source_file_id") or ""): a for a in saved if a.get("source_file_id")}
    store = StorageService()

    def _attach_signed(source_id: str, *url_keys: str) -> None:
        meta = by_source.get(str(source_id or ""))
        if not meta:
            return
        signed = store.signed_url(str(meta.get("storage_path") or ""))
        if not signed:
            return
        for key in url_keys:
            result[key] = signed

    if file_id:
        _attach_signed(file_id, "svg_url")
    if result.get("preview_id"):
        _attach_signed(str(result.get("preview_id")), "preview_url")
    if result.get("dxf_id"):
        _attach_signed(str(result.get("dxf_id")), "dxf_url")
    return result
