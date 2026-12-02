#!/usr/bin/env python3
"""S-letter advent calendar field-test command scenario.

Digital checks only. Kerf, living-hinge bend and door open/close stay NOT_VERIFIED
until a human records dry-fit / movement results.

Usage (from repo root, with venv):
  python tools/field_s_advent.py
  python tools/field_s_advent.py --days 12 --width 160 --height 220
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="S advent calendar digital field scenario")
    parser.add_argument("--days", type=int, default=24)
    parser.add_argument("--width", type=float, default=180)
    parser.add_argument("--height", type=float, default=260)
    parser.add_argument("--stroke", type=float, default=30)
    parser.add_argument("--thickness", type=float, default=3)
    parser.add_argument("--out", type=Path, default=None, help="Optional directory for SVG copy")
    args = parser.parse_args()

    from living_hinge import build_s_advent_calendar
    import payas_cad

    recipe = build_s_advent_calendar(
        {
            "days": args.days,
            "width": args.width,
            "height": args.height,
            "stroke_mm": args.stroke,
            "thickness": args.thickness,
        }
    )
    print("recipe", json.dumps({
        "maker": recipe["summary"]["maker"],
        "doors": recipe["summary"]["door_count"],
        "flex": recipe["summary"]["living_hinge"],
        "polygon_nest_ok": (recipe["summary"].get("polygon_nest") or {}).get("ok"),
        "physical": recipe["summary"]["physical"],
    }, ensure_ascii=False, indent=2))

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["MCP_DATA_DIR"] = tmp
        os.environ.pop("SUPABASE_URL", None)
        os.environ.pop("SUPABASE_SERVICE_ROLE_KEY", None)
        result = payas_cad.create_design(
            primitives=recipe["primitives"],
            parameters=recipe["parameters"],
            public_base_url="http://127.0.0.1:9",
        )

        status = result.get("final_status")
        print("final_status", status)
        print("export_allowed", status not in {"BLOCKED", "FAIL"} and bool(result.get("success")))
        print("look_again", (result.get("look_again") or [])[:5])
        print("physical", "NOT_VERIFIED — record dry-fit / hinge bend / door swing before production")

        if args.out and result.get("file_id"):
            args.out.mkdir(parents=True, exist_ok=True)
            src = Path(tmp) / "out" / str(result["file_id"])
            if src.is_file():
                dest = args.out / src.name
                dest.write_bytes(src.read_bytes())
                print("wrote", dest)

        return 0 if result.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
