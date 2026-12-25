"""Consent, redaction, deletion and export of user designs for training."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import supabase_auth
import training_data as td

UID = "u-train"
KEY = {"id": UID, "provider": "google"}
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm" viewBox="0 0 10 10"><title>Ayşe</title><path d="M0 0H10V10H0Z" stroke="#ff0000" fill="none"/></svg>'
RESULT = {"file_id": "t.svg", "final_status": "PROTOTYPE READY", "parameters": {"thickness": 3}}
PLAN = {"primitives": [{"type": "panel", "name": "a", "w": 100, "h": 80}], "parameters": {}, "summary": "s"}


class TrainingDataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"MCP_DATA_DIR": self.tmp.name, "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": ""})
        env.start()
        self.addCleanup(env.stop)
        svg = patch.object(td, "_svg_of", return_value=SVG)
        svg.start()
        self.addCleanup(svg.stop)
        self.user = {"id": UID, "email": "kid@example.com", "account_model": "user", "approval_status": "approved"}
        supabase_auth._persist_user(self.user)

    def save(self, prompt="100x80 mm plaka", source="lasermcp-tuned", plan=PLAN, key=KEY, result=RESULT, **kw):
        with td.origin(source, prompt, plan=plan, **kw):
            return td.record(result, key)

    def test_off_by_default_then_on_then_withdrawn(self):
        self.assertFalse(self.save())
        with self.assertRaises(ValueError):
            td.set_consent(self.user, True, adult=False)
        self.assertTrue(td.set_consent(self.user, True, adult=True)["granted"])
        self.assertTrue(self.save())
        self.assertEqual(len(td.all_rows()), 1)
        self.assertNotIn(UID, json.dumps(td.all_rows()))
        td.set_consent(supabase_auth.user_by_id(UID), False)
        self.assertEqual(td.all_rows(), [])
        self.assertFalse(self.save())

    def test_withdrawal_leaves_other_people_alone(self):
        td.set_consent(self.user, True, adult=True)
        self.save()
        td._insert({"owner_hash": td.owner_hash("other"), "id": "x"})
        td.set_consent(self.user, False)
        self.assertEqual([r["id"] for r in td.all_rows()], ["x"])

    def test_out_of_scope(self):
        td.set_consent(self.user, True, adult=True)
        self.assertFalse(self.save(key=None))
        self.assertFalse(self.save(key={"id": UID}))  # API key, not a signed-in person
        self.assertFalse(self.save(skip=True))
        self.assertFalse(self.save(result={**RESULT, "final_status": "BLOCKED"}))
        self.assertFalse(td.record(RESULT, KEY))  # nobody said where it came from
        with self.assertRaises(ValueError):
            td.set_consent({**self.user, "account_model": "org"}, True, adult=True)
        with patch.object(td, "CONSENT_VERSION", "newer"):
            self.assertFalse(self.save())

    def test_storage_failure_never_breaks_the_design(self):
        td.set_consent(self.user, True, adult=True)
        with patch.object(td, "_insert", side_effect=OSError("down")):
            self.assertFalse(self.save())

    def test_personal_data_is_removed(self):
        for raw in ("bana yaz ali.veli@example.com", "tel 0532 123 45 67", "tel +90 532 123 45 67", "Atatürk İlkokulu için kutu",
                    "Çiçek Mahallesi No: 5", "Mehmet Bey için stand", "benim adım Zeynep"):
            self.assertIn(td.REDACTED, td.redact(raw), raw)
        for raw in ("300x200x100 mm kutu, 3 mm kontrplak", "Raspberry Pi 5 kutusu 85x56", "120 mm yükseklik 4 bölmeli"):
            self.assertEqual(td.redact(raw), raw)

    def test_engraved_name_is_replaced_everywhere_and_svg_dropped(self):
        td.set_consent(self.user, True, adult=True)
        plan = {"primitives": [{"type": "panel", "name": "Zeynep plate", "w": 100, "h": 80,
                                "markings": [{"kind": "text", "text": "Zeynep", "x": 1, "y": 1}]}]}
        self.assertTrue(self.save("üstünde zeynep yazan 100x80 plaka", plan=plan))
        row = td.all_rows()[0]
        self.assertNotIn("zeynep", json.dumps(row, ensure_ascii=False).lower())
        self.assertIn(td.SAMPLE_TEXT, row["prompt"])
        self.assertEqual(row["plan"]["primitives"][0]["markings"][0]["kind"], "text")
        self.assertIsNone(row["svg"])

    def test_svg_cleanup(self):
        self.assertNotIn("Ayşe", td._clean_svg(SVG))
        self.assertIn("<path", td._clean_svg(SVG))
        self.assertEqual(td._clean_svg("<svg><text>Ayşe</text></svg>"), "")

    def test_export_keeps_only_own_sources(self):
        from tools.export_training import export
        from tools.train import _read_jsonl, usable

        td.set_consent(self.user, True, adult=True)
        self.save("100x80 mm düz plaka")
        self.save("120x80 mm plaka", source="gpt-5.5")
        self.save("130x80 mm plaka", source="lasermcp-tuned+gpt-5.5")
        self.save("140x80 mm plaka", source="unknown")
        self.save("çizimim", source="upload:dxf", plan=None)
        out = Path(self.tmp.name) / "train"
        with patch("tools.train.quality_problems", return_value=[]):
            counts = export(out)
            rows = _read_jsonl(out / "synthetic_users.jsonl")
            self.assertTrue(usable(rows[0]))
        self.assertEqual((counts["good"], counts["upload"], counts["provider_or_unknown"]), (1, 1, 3))
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(list((out / "user_drawings").glob("*.svg"))), 2)
        self.assertEqual(len(list((out / "user_drawings").glob("*.dxf"))), 2)
        # A withdrawn consent empties the next export, even if a row had survived.
        kept = td.all_rows()
        td.set_consent(self.user, False)
        td.write_json(td.STORE, kept)
        self.assertEqual(export(out)["no_current_consent"], 5)
        self.assertEqual((out / "synthetic_users.jsonl").read_text(encoding="utf-8"), "")
        self.assertEqual(list((out / "user_drawings").glob("*.svg")), [])

    def test_consent_endpoint(self):
        from starlette.testclient import TestClient
        import server

        app = server.mcp.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True)
        client = TestClient(app)
        url = "/api/account/training-consent"
        self.assertEqual(client.post(url, json={"granted": True, "adult": True}).status_code, 401)
        with patch("supabase_auth.session_user", return_value={"id": UID}):
            self.assertEqual(client.post(url, json={"granted": "yes"}).status_code, 400)
            self.assertEqual(client.post(url, json={"granted": True}).status_code, 400)
            self.assertTrue(client.post(url, json={"granted": True, "adult": True}).json()["training_consent"]["granted"])
            self.assertFalse(client.post(url, json={"granted": False}).json()["training_consent"]["granted"])

    def test_retention_sql_keeps_accounts(self):
        sql = (Path(td.__file__).parent / "migrations" / "0008_project_retention.sql").read_text(encoding="utf-8")
        body = sql.split("DELETE FROM", 1)[1].split(";", 1)[0]
        self.assertIn("id NOT LIKE 'account:%'", body)
        self.assertIn("jsonb_typeof(payload->'versions') = 'array'", body)


class StudioFlowTests(unittest.TestCase):
    """A real Studio upload and a real planner draft reach the store with the right source."""

    setUp = TrainingDataTests.setUp

    def test_studio_requests_are_recorded(self):
        import keys
        import workshop

        td.set_consent(self.user, True, adult=True)
        token = keys.current_auth.set({**self.user, "provider": "google"})
        try:
            square = ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">'
                      '<path data-operation="CUT" d="M0 0H100V100H0Z" stroke="#ff0000" fill="none"/></svg>')
            up = workshop.create_studio_ai({"prompt": "çizimim", "svg": square}, public_base_url="http://x")
            box = workshop.create_studio_ai({"prompt": "180x120x70 kapaklı kutu", "planner": "local"}, public_base_url="http://x")
        finally:
            keys.current_auth.reset(token)
        got = {r["source"]: r for r in td.all_rows()}
        self.assertIn("upload:svg", got, up.get("look_again"))
        self.assertIn("planner", got, box.get("look_again"))
        self.assertEqual(got["planner"]["prompt"], "180x120x70 kapaklı kutu")
        self.assertTrue(got["planner"]["plan"]["primitives"])


if __name__ == "__main__":
    unittest.main()
