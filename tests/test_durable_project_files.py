"""Saved project files are kept; temporary files expire after 24 hours (0009)."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

try:
    from tests.test_sprint_0_5 import _Iso
except ImportError:  # unittest discover -s tests
    from test_sprint_0_5 import _Iso


class DurableProjectFiles(_Iso):
    def _attach(self, project, *, signed_in=True):
        import boxes_adapter
        from keys import current_auth
        from persist.job import attach_durable_artifacts
        from persist.orgs import ensure_personal_org

        out_dir = Path(tempfile.mkdtemp())
        (out_dir / "d.svg").write_text("<svg/>", encoding="utf-8")
        (out_dir / "d.dxf").write_text("0\nEOF\n", encoding="utf-8")
        result = {"success": True, "final_status": "NEEDS REVIEW", "file_id": "d.svg", "dxf_id": "d.dxf"}
        if project:
            result["project"] = project
        token = None
        if signed_in:
            org = ensure_personal_org("user-keep", "K")
            token = current_auth.set({"id": "user-keep", "organization_id": org, "name": "K"})
        try:
            with patch.object(boxes_adapter, "OUTPUT_DIR", out_dir), \
                 patch("boxes_adapter._safe_output_file", side_effect=lambda n: out_dir / n), \
                 patch("persist.job.OUTPUT_DIR", out_dir, create=True):
                return attach_durable_artifacts(result)
        finally:
            if token is not None:
                current_auth.reset(token)

    def test_saved_version_files_have_no_expiry_whatever_the_status(self):
        out = self._attach({"project_id": "kutu-1", "name": "Kutu", "version": 3})
        self.assertEqual(out["artifact_persistence"], "ARTIFACT_PERSISTENCE_SUCCESS")
        self.assertTrue(out["durable_persistence"])
        self.assertEqual({a["kind"] for a in out["artifacts"]}, {"svg", "dxf"})
        self.assertTrue(all(a["expires_at"] is None for a in out["artifacts"]))
        from persist.artifacts import ArtifactRepository

        row = ArtifactRepository().get(out["artifacts"][0]["id"])
        self.assertEqual(row["project_id"], "kutu-1")
        self.assertEqual(str(row["version_id"]), "3")
        self.assertTrue(str(row["storage_path"]).startswith("artifacts/"))

    def test_unsaved_result_stays_temporary(self):
        out = self._attach(None)
        self.assertFalse(out["durable_persistence"])
        self.assertTrue(all(a["expires_at"] for a in out["artifacts"]))

    def test_guest_project_stays_temporary(self):
        out = self._attach({"project_id": "misafir-1", "version": 1}, signed_in=False)
        self.assertFalse(out["durable_persistence"])
        self.assertTrue(all(a["expires_at"] for a in out["artifacts"]))

    def test_file_without_expiry_is_served_after_a_day(self):
        from persist.authz import authorize_customer_file

        old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
        art = {"organization_id": "org-1", "created_at": old, "expires_at": None, "storage_path": "artifacts/x"}
        with patch("persist.authz.resolve_artifact_ref", return_value=art), \
             patch("persist.authz.can_access_org", return_value=True):
            self.assertTrue(authorize_customer_file("x.svg", {"id": "u"}, auth_on=True)["allow"])
            art["expires_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            self.assertEqual(authorize_customer_file("x.svg", {"id": "u"}, auth_on=True)["reason"], "expired")

    def test_upload_is_retried_once(self):
        from persist.job import persist_bytes
        from persist.orgs import ensure_personal_org

        org = ensure_personal_org("user-retry", "R")
        calls = []
        from persist.storage import StorageService

        real = StorageService.put

        def flaky(self, path, data, mime):
            calls.append(path)
            if len(calls) == 1:
                raise OSError("transient")
            return real(self, path, data, mime)

        with patch.object(StorageService, "put", flaky):
            meta = persist_bytes(organization_id=org, kind="svg", data=b"<svg/>", mime_type="image/svg+xml",
                                 durable=True, name="r.svg", project_id="p", version_id="1")
        self.assertEqual(len(calls), 2)
        self.assertIsNone(meta["expires_at"])

    def test_migration_keeps_tmp_rule_and_drops_it_for_saved_files(self):
        sql = (Path(__file__).resolve().parent.parent / "migrations" / "0009_durable_project_files.sql").read_text(encoding="utf-8")
        self.assertIn("LIKE 'tmp/%'", sql)
        self.assertIn("interval '24 hours'", sql)
        self.assertIn("NEW.expires_at := NULL", sql)
        body = " ".join(l for l in sql.splitlines() if not l.lstrip().startswith("--")).upper()
        self.assertNotIn("DELETE", body)
        self.assertNotIn("UPDATE PUBLIC.LASERMCP_ARTIFACTS", body)


if __name__ == "__main__":
    unittest.main()
