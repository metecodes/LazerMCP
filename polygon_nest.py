"""Complex-polygon nesting planner (oriented bbox + rotation candidates).

Used to automate packing of organic contours beyond axis-aligned rectpack alone.
Physical sheet fit remains NOT_VERIFIED until a cut sheet is measured.
"""

from __future__ import annotations

import math
from typing import Any

from shapely.affinity import rotate, translate
from shapely.geometry import Polygon, box
from shapely.ops import unary_union


def _poly(points: list[list[float]] | list[tuple[float, float]]) -> Polygon:
    ring = [(float(p[0]), float(p[1])) for p in points]
    if ring[0] != ring[-1]:
        ring = ring + [ring[0]]
    poly = Polygon(ring)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty:
        raise ValueError("empty polygon")
    return poly


def oriented_size(poly: Polygon, angle_deg: float) -> tuple[float, float, Polygon]:
    spun = rotate(poly, angle_deg, origin="centroid", use_radians=False)
    minx, miny, maxx, maxy = spun.bounds
    return maxx - minx, maxy - miny, spun


def pack_polygons(
    parts: list[dict[str, Any]],
    *,
    bed_w: float = 400.0,
    bed_h: float = 300.0,
    gap: float = 3.0,
    angles: list[float] | None = None,
) -> dict[str, Any]:
    """Bottom-left fill using each part's best oriented bbox among ``angles``.

    ``parts`` items: {id, points:[[x,y],...]} 
    """
    turns = angles if angles is not None else [0.0, 90.0, 180.0, 270.0]
    gap = max(0.5, float(gap))
    bed = box(0, 0, float(bed_w), float(bed_h))
    placed: list[dict[str, Any]] = []
    occupied = None
    failures: list[str] = []

    # Largest first by area
    ranked = []
    for row in parts:
        try:
            poly = _poly(row["points"])
        except Exception as exc:
            failures.append(f"{row.get('id')}: {exc}")
            continue
        ranked.append((poly.area, str(row.get("id") or f"p{len(ranked)}"), poly))
    ranked.sort(key=lambda r: -r[0])

    for _area, pid, poly in ranked:
        best = None
        for ang in turns:
            w, h, spun = oriented_size(poly, float(ang))
            # grid search bottom-left
            step = max(2.0, min(w, h, 12.0) / 2)
            y = gap
            found = None
            while y + h + gap <= bed_h + 1e-6:
                x = gap
                while x + w + gap <= bed_w + 1e-6:
                    cand = translate(spun, xoff=x - spun.bounds[0], yoff=y - spun.bounds[1])
                    grown = cand.buffer(gap / 2.0)
                    if not bed.contains(cand):
                        x += step
                        continue
                    if occupied is not None and grown.intersects(occupied):
                        x += step
                        continue
                    found = {
                        "id": pid,
                        "angle_deg": float(ang),
                        "x": round(x, 3),
                        "y": round(y, 3),
                        "w": round(w, 3),
                        "h": round(h, 3),
                        "polygon": cand,
                    }
                    break
                if found:
                    break
                y += step
            if not found:
                continue
            if best is None or (found["w"] * found["h"]) < (best["w"] * best["h"]):
                best = found
                # Prefer first successful angle for speed on large sets
                if ang == turns[0]:
                    break
        if not best:
            failures.append(f"{pid}: does not fit {bed_w}×{bed_h} mm with gap {gap}")
            continue
        placed.append({k: v for k, v in best.items() if k != "polygon"})
        piece = best["polygon"].buffer(gap / 2.0)
        occupied = piece if occupied is None else unary_union([occupied, piece])

    used = sum(p["w"] * p["h"] for p in placed)
    sheet = bed_w * bed_h
    return {
        "ok": not failures and len(placed) == len(ranked),
        "method": "oriented_bbox_bottom_left",
        "gap_mm": gap,
        "bed_mm": [bed_w, bed_h],
        "placements": placed,
        "utilization": round(used / sheet, 3) if sheet else 0,
        "failures": failures,
        "physical": "NOT_VERIFIED",
        "note": "Digital polygon nest planner. Rectpack still packs the SVG sheet; this guides organic layouts.",
    }
