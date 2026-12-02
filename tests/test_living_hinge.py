"""Living hinge sizing, organic S, and advent field-test recipe."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from living_hinge import (
    build_s_advent_calendar,
    expand_primitives,
    living_hinge_panel,
    recommend_flex_settings,
    s_letter_contour_points,
)
from polygon_nest import pack_polygons


class LivingHingeTests(unittest.TestCase):
    def test_flex_recommendation_scales_with_thickness(self):
        thin = recommend_flex_settings(thickness_mm=3, bend_radius_mm=9, bend_angle_deg=90)
        thick = recommend_flex_settings(thickness_mm=6, bend_radius_mm=18, bend_angle_deg=90)
        self.assertEqual(thin["physical"], "NOT_VERIFIED")
        self.assertGreaterEqual(thick["Flex_width"], thin["Flex_width"])
        self.assertIn("Flex_distance", thin)
        self.assertGreater(thin["hinge_length_mm"], 10)
        self.assertGreater(thick["thickness_mm"], thin["thickness_mm"])

    def test_expand_living_hinge_primitive(self):
        parts = expand_primitives(
            [{"type": "living_hinge", "w": 60, "h": 30, "hinge_side": "left", "label": "flex-a"}],
            {"thickness": 3},
        )
        self.assertEqual(len(parts), 1)
        self.assertEqual(parts[0]["type"], "panel")
        self.assertEqual(parts[0]["edges"], "eeee")
        self.assertTrue(parts[0].get("markings"))
        self.assertIn("living_hinge", parts[0])

    def test_organic_s_is_closed_enough(self):
        pts = s_letter_contour_points(width=120, height=180, stroke_mm=24)
        self.assertGreaterEqual(len(pts), 20)
        # Not self-collapsing to a line
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        self.assertGreater(max(xs) - min(xs), 40)
        self.assertGreater(max(ys) - min(ys), 60)

    def test_s_advent_recipe(self):
        built = build_s_advent_calendar({"days": 12, "width": 140, "height": 200, "thickness": 3})
        self.assertEqual(built["summary"]["maker"], "s_advent_calendar")
        self.assertFalse(built["summary"]["ai"])
        self.assertEqual(built["summary"]["door_count"], 12)
        self.assertEqual(built["summary"]["physical"], "NOT_VERIFIED")
        self.assertEqual(len(built["primitives"]), 1)
        board = built["primitives"][0]
        self.assertEqual(board["type"], "contour")
        self.assertGreaterEqual(len(board["markings"]), 12)
        self.assertEqual(built["parameters"].get("assembly_mode"), "standalone")
        self.assertIn("living_hinge", built["parameters"])

    def test_create_design_accepts_living_hinge(self):
        import payas_cad

        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, {"MCP_DATA_DIR": tmp, "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": ""}
        ):
            result = payas_cad.create_design(
                primitives=[{"type": "living_hinge", "w": 70, "h": 35, "hinge_side": "bottom"}],
                parameters={
                    "thickness": 3,
                    "holding_nicks": False,
                    "surface_texts": [],
                    "living_hinge": recommend_flex_settings(thickness_mm=3),
                },
                public_base_url="http://127.0.0.1:9",
            )
        self.assertTrue(result.get("success"), result.get("look_again"))
        self.assertIn(result.get("final_status"), {"PROTOTYPE READY", "DIGITAL_PROTOTYPE_READY", "PRODUCTION READY", "BLOCKED"})
        # Flex panel is a single part — assembly may be N/A; SVG must exist when not blocked for geometry.
        if result.get("final_status") != "BLOCKED":
            self.assertTrue(result.get("file_id") or result.get("svg_url"))

    def test_polygon_nest_places_two_parts(self):
        s = s_letter_contour_points(width=100, height=140, stroke_mm=22)
        plan = pack_polygons(
            [
                {"id": "s", "points": s},
                {"id": "rect", "points": [[0, 0], [40, 0], [40, 20], [0, 20]]},
            ],
            bed_w=500,
            bed_h=400,
            gap=4,
        )
        self.assertTrue(plan["ok"], plan.get("failures"))
        self.assertEqual(len(plan["placements"]), 2)
        self.assertEqual(plan["physical"], "NOT_VERIFIED")


class SAdventMakerTests(unittest.TestCase):
    def test_maker_alias(self):
        from studio_makers import build_maker, list_makers

        self.assertEqual(len(list_makers()), 6)
        built = build_maker("advent_s", {"days": 8, "thickness": 3})
        self.assertEqual(built["summary"]["maker"], "s_advent_calendar")
        self.assertEqual(built["summary"]["door_count"], 8)

    def test_field_create_design_prototype(self):
        import payas_cad

        built = build_s_advent_calendar({"days": 6, "width": 120, "height": 170, "thickness": 3})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, {"MCP_DATA_DIR": tmp, "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": ""}
        ):
            result = payas_cad.create_design(
                primitives=built["primitives"],
                parameters=built["parameters"],
                public_base_url="http://127.0.0.1:9",
            )
        self.assertTrue(result.get("success"), result.get("look_again"))
        self.assertNotEqual(result.get("final_status"), "BLOCKED")
        physical = result.get("physical") or {}
        for key in ("material_measurement", "kerf_test", "hardware_fit", "assembly", "movement", "powered_function", "safety_inspection"):
            self.assertIn(physical.get(key) or "NOT_VERIFIED", ("NOT_VERIFIED", "N/A"), key)


if __name__ == "__main__":
    unittest.main()
