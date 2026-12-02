"""create_design responses must include cookie-free signed download URLs."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class SignedArtifactUrlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = patch.dict(
            os.environ,
            {
                "MCP_DATA_DIR": self.tmp,
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "service-role-for-tests",
            },
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_attach_rewrites_urls_to_signed_storage_links(self):
        from boxes_adapter import OUTPUT_DIR
        from keys import current_auth
        from persist.job import attach_durable_artifacts

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        svg_id = "create-design-signed.svg"
        dxf_id = "create-design-signed.dxf"
        preview_id = "create-design-signed-preview.png"
        (OUTPUT_DIR / svg_id).write_text("<svg/>", encoding="utf-8")
        (OUTPUT_DIR / dxf_id).write_bytes(b"dxf")
        (OUTPUT_DIR / preview_id).write_bytes(b"png")

        token = current_auth.set({"id": "u-signed", "organization_id": "org-signed", "name": "S"})
        try:
            with patch("persist.job.persist_bytes", side_effect=lambda **kw: {
                "id": f"art-{kw['kind']}",
                "kind": kw["kind"],
                "file_size": len(kw["data"]),
                "mime_type": kw["mime_type"],
                "hash": "abc",
                "expires_at": "2099-01-01T00:00:00+00:00",
                "source_file_id": kw.get("source_file_id"),
                "storage_path": f"tmp/{kw.get('source_file_id')}",
            }), patch("persist.storage.StorageService.signed_url", side_effect=lambda path, ttl=None: f"https://signed.test/{path}"):
                out = attach_durable_artifacts(
                    {
                        "success": True,
                        "final_status": "BLOCKED",
                        "file_id": svg_id,
                        "dxf_id": dxf_id,
                        "preview_id": preview_id,
                        "svg_url": f"/files/{svg_id}",
                        "dxf_url": f"/files/{dxf_id}",
                        "preview_url": f"/files/{preview_id}",
                    }
                )
        finally:
            current_auth.reset(token)

        self.assertEqual(out["svg_url"], f"https://signed.test/tmp/{svg_id}")
        self.assertEqual(out["dxf_url"], f"https://signed.test/tmp/{dxf_id}")
        self.assertEqual(out["preview_url"], f"https://signed.test/tmp/{preview_id}")


if __name__ == "__main__":
    unittest.main()
