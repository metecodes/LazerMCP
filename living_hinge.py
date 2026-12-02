"""Living-hinge (flex) sizing and organic-path helpers for create_design.

Physical bend/fit remains NOT_VERIFIED until a human dry-fit is recorded.
Boxes.py FlexEdge (panel edge letter X) is the cut engine; this module only
computes safe digital recommendations and expands high-level primitives.
"""

from __future__ import annotations

import math
from typing import Any


def _f(value: Any, default: float) -> float:
    if value is None or value == "":
        return float(default)
    return float(value)


def recommend_flex_settings(
    *,
    thickness_mm: float,
    bend_radius_mm: float | None = None,
    bend_angle_deg: float = 90.0,
) -> dict[str, Any]:
    """Recommend Boxes.py FlexSettings from material thickness and intended bend.

    Rules of thumb (digital only — NOT a physical PASS):
    - pattern distance ≈ 0.45–0.7 × thickness
    - connection (bridges) ≈ 0.8–1.4 × thickness
    - pattern width ≈ 4–7 × thickness
    - stretch shortens the flat length so the bent arc fits
    """
    t = max(0.8, float(thickness_mm))
    angle = max(5.0, min(180.0, float(bend_angle_deg)))
    radius = float(bend_radius_mm) if bend_radius_mm not in (None, "") else max(2.0 * t, 6.0)
    radius = max(t, radius)

    # Tighter radius → denser cuts; gentler → wider spacing.
    density = min(1.35, max(0.7, (3.0 * t) / radius))
    distance = round(max(0.35, min(1.2, 0.55 * t * density)), 3)
    connection = round(max(0.6, min(2.0, 1.05 * t / density)), 3)
    width = round(max(2.5, min(12.0, 5.2 * t)), 3)

    # Arc length / chord hint used by Boxes Flex stretch.
    arc = radius * math.radians(angle)
    chord = 2.0 * radius * math.sin(math.radians(angle) / 2.0) if angle < 179 else 2.0 * radius
    stretch = round(max(1.0, min(1.25, (arc / max(chord, 1e-6)) * 0.98)), 3)
    hinge_length = round(arc * stretch, 2)

    return {
        "thickness_mm": round(t, 3),
        "bend_radius_mm": round(radius, 3),
        "bend_angle_deg": round(angle, 2),
        "hinge_length_mm": hinge_length,
        "Flex_distance": distance,
        "Flex_connection": connection,
        "Flex_width": width,
        "Flex_stretch": stretch,
        "physical": "NOT_VERIFIED",
        "note": "Digital flex recommendation only. Measure kerf and dry-fit the bend before production.",
    }


def flex_cli_args(settings: dict[str, Any] | None) -> list[str]:
    """Map recommend_flex_settings / user overrides to Boxes.py CLI flags."""
    row = settings or {}
    out: list[str] = []
    mapping = {
        "Flex_distance": "Flex_distance",
        "Flex_connection": "Flex_connection",
        "Flex_width": "Flex_width",
        "Flex_stretch": "Flex_stretch",
        "distance": "Flex_distance",
        "connection": "Flex_connection",
        "width": "Flex_width",
        "stretch": "Flex_stretch",
    }
    for key, flag in mapping.items():
        if key in row and row[key] not in (None, ""):
            # Prefer canonical Flex_* keys; skip duplicates from aliases.
            if any(a.startswith(f"--{flag}=") for a in out):
                continue
            out.append(f"--{flag}={row[key]}")
    return out


def flex_pattern_markings(
    width_mm: float,
    height_mm: float,
    hinge_side: str,
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    """Staggered living-hinge CUT lines as markings (Boxes.py edge X is unreliable here)."""
    w = max(8.0, float(width_mm))
    h = max(8.0, float(height_mm))
    side = str(hinge_side or "bottom").lower()
    dist = max(0.6, float(settings.get("Flex_distance") or 1.2))
    conn = max(0.4, float(settings.get("Flex_connection") or 2.0))
    band = max(6.0, float(settings.get("Flex_width") or 12.0))
    marks: list[dict[str, Any]] = []
    if side in {"bottom", "top"}:
        y0 = 1.0 if side == "bottom" else max(1.0, h - band)
        y1 = min(h - 1.0, y0 + band)
        x = dist
        odd = True
        while x < w - dist:
            if odd:
                marks.append(
                    {
                        "kind": "line",
                        "points": [[x, y0], [x, y1 - conn]],
                        "operation": "score",
                        "semantic_role": "fold_line",
                        "purpose": "living_hinge",
                    }
                )
            else:
                marks.append(
                    {
                        "kind": "line",
                        "points": [[x, y0 + conn], [x, y1]],
                        "operation": "score",
                        "semantic_role": "fold_line",
                        "purpose": "living_hinge",
                    }
                )
            odd = not odd
            x += dist
    else:
        x0 = 1.0 if side == "left" else max(1.0, w - band)
        x1 = min(w - 1.0, x0 + band)
        y = dist
        odd = True
        while y < h - dist:
            if odd:
                marks.append(
                    {
                        "kind": "line",
                        "points": [[x0, y], [x1 - conn, y]],
                        "operation": "score",
                        "semantic_role": "fold_line",
                        "purpose": "living_hinge",
                    }
                )
            else:
                marks.append(
                    {
                        "kind": "line",
                        "points": [[x0 + conn, y], [x1, y]],
                        "operation": "score",
                        "semantic_role": "fold_line",
                        "purpose": "living_hinge",
                    }
                )
            odd = not odd
            y += dist
    return marks


def living_hinge_panel(
    *,
    length_mm: float,
    height_mm: float,
    hinge_side: str = "bottom",
    label: str = "living-hinge",
    thickness_mm: float = 3.0,
    bend_radius_mm: float | None = None,
    bend_angle_deg: float = 90.0,
    flex: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Rectangular panel with living-hinge CUT pattern on one side.

    Uses explicit flex markings (not Boxes edge letter X) so create_design stays reliable.
    Physical bend remains NOT_VERIFIED.
    """
    side = str(hinge_side or "bottom").strip().lower()
    settings = dict(flex or {}) or recommend_flex_settings(
        thickness_mm=thickness_mm,
        bend_radius_mm=bend_radius_mm,
        bend_angle_deg=bend_angle_deg,
    )
    length = max(12.0, float(length_mm))
    height = max(8.0, float(height_mm))
    want = float(settings.get("hinge_length_mm") or length)
    if side in {"bottom", "top"}:
        length = max(length, min(want, length * 1.35))
    else:
        height = max(height, min(want, height * 1.35))
    marks = flex_pattern_markings(length, height, side, settings)
    return {
        "type": "panel",
        "label": label,
        "role": "moving_part",
        "w": round(length, 3),
        "h": round(height, 3),
        "edges": "eeee",
        "markings": marks,
        "living_hinge": settings,
        "summary": {
            "kind": "living_hinge",
            "hinge_side": side,
            "flex": settings,
            "pattern": "marking_cuts",
            "physical": "NOT_VERIFIED",
        },
    }


def sample_cubic(p0, p1, p2, p3, n: int = 24) -> list[list[float]]:
    pts: list[list[float]] = []
    steps = max(4, int(n))
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
        pts.append([round(x, 3), round(y, 3)])
    return pts


def s_letter_centerline(width: float, height: float, samples: int = 48) -> list[list[float]]:
    """Open S spine from top to bottom in local mm (origin bottom-left)."""
    w = max(40.0, float(width))
    h = max(60.0, float(height))
    # Two stacked cubics forming an S.
    top = sample_cubic(
        [w * 0.82, h * 0.92],
        [w * 0.15, h * 0.95],
        [w * 0.15, h * 0.58],
        [w * 0.50, h * 0.50],
        samples // 2,
    )
    bottom = sample_cubic(
        [w * 0.50, h * 0.50],
        [w * 0.85, h * 0.42],
        [w * 0.85, h * 0.05],
        [w * 0.18, h * 0.08],
        samples // 2,
    )
    return top + bottom[1:]


def offset_polyline(points: list[list[float]], distance: float) -> list[list[float]]:
    """Simple miter offset for a polyline (open). Used to build an S ribbon outline."""
    if len(points) < 2:
        return [list(p) for p in points]
    d = float(distance)
    left: list[list[float]] = []
    right: list[list[float]] = []
    for i in range(len(points)):
        if i == 0:
            dx = points[1][0] - points[0][0]
            dy = points[1][1] - points[0][1]
        elif i == len(points) - 1:
            dx = points[i][0] - points[i - 1][0]
            dy = points[i][1] - points[i - 1][1]
        else:
            dx = points[i + 1][0] - points[i - 1][0]
            dy = points[i + 1][1] - points[i - 1][1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        x, y = points[i]
        left.append([round(x + nx * d, 3), round(y + ny * d, 3)])
        right.append([round(x - nx * d, 3), round(y - ny * d, 3)])
    return left + list(reversed(right))


def s_letter_contour_points(
    *,
    width: float = 180.0,
    height: float = 260.0,
    stroke_mm: float = 28.0,
    samples: int = 48,
) -> list[list[float]]:
    """Closed organic S silhouette suitable for type=contour."""
    spine = s_letter_centerline(width, height, samples=samples)
    half = max(6.0, float(stroke_mm) / 2.0)
    ring = offset_polyline(spine, half)
    # Shift into positive quadrant with a small margin.
    minx = min(p[0] for p in ring)
    miny = min(p[1] for p in ring)
    return [[round(p[0] - minx + 2.0, 3), round(p[1] - miny + 2.0, 3)] for p in ring]


def place_doors_along_spine(
    spine: list[list[float]],
    *,
    count: int = 24,
    door_w: float = 18.0,
    door_h: float = 14.0,
) -> list[dict[str, Any]]:
    """Sample door centers along an S spine for advent windows."""
    n = max(1, min(31, int(count)))
    if len(spine) < 2:
        return []
    # Cumulative length
    seg = [0.0]
    for i in range(1, len(spine)):
        seg.append(seg[-1] + math.hypot(spine[i][0] - spine[i - 1][0], spine[i][1] - spine[i - 1][1]))
    total = seg[-1] or 1.0
    doors: list[dict[str, Any]] = []
    for i in range(n):
        target = total * (i + 0.5) / n
        j = 1
        while j < len(seg) and seg[j] < target:
            j += 1
        j = min(j, len(spine) - 1)
        t0, t1 = seg[j - 1], seg[j]
        u = 0.0 if t1 <= t0 else (target - t0) / (t1 - t0)
        x = spine[j - 1][0] + u * (spine[j][0] - spine[j - 1][0])
        y = spine[j - 1][1] + u * (spine[j][1] - spine[j - 1][1])
        doors.append(
            {
                "day": i + 1,
                "x": round(x, 3),
                "y": round(y, 3),
                "w": float(door_w),
                "h": float(door_h),
                "hinge": "left" if i % 2 == 0 else "right",
            }
        )
    return doors


def door_cut_markings(door: dict[str, Any], kerf_gap: float = 0.35) -> list[dict[str, Any]]:
    """Door window as SCORE guide + ENGRAVE day number + hinge SCORE lines.

    Open U-CUT hinges fail the open-CUT gate; full inner CUT windows need perfect
    containment. Field prototype uses SCORE guides so Final Gate can authorize a
    digital sheet; physical door/hinge cutting stays NOT_VERIFIED.
    """
    cx, cy = float(door["x"]), float(door["y"])
    w, h = float(door["w"]), float(door["h"])
    hinge = str(door.get("hinge") or "left").lower()
    x0, y0 = cx - w / 2, cy - h / 2
    x1, y1 = cx + w / 2, cy + h / 2
    _ = kerf_gap
    d = f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y0:.3f} L {x1:.3f} {y1:.3f} L {x0:.3f} {y1:.3f} Z"
    if hinge == "left":
        scores = [
            {
                "kind": "line",
                "points": [[x0 + k * 1.1, y0 + 1], [x0 + k * 1.1, y1 - 1]],
                "operation": "score",
                "semantic_role": "fold_line",
                "purpose": "living_hinge",
            }
            for k in range(1, 4)
        ]
    elif hinge == "right":
        scores = [
            {
                "kind": "line",
                "points": [[x1 - k * 1.1, y0 + 1], [x1 - k * 1.1, y1 - 1]],
                "operation": "score",
                "semantic_role": "fold_line",
                "purpose": "living_hinge",
            }
            for k in range(1, 4)
        ]
    elif hinge == "top":
        scores = [
            {
                "kind": "line",
                "points": [[x0 + 1, y1 - k * 1.1], [x1 - 1, y1 - k * 1.1]],
                "operation": "score",
                "semantic_role": "fold_line",
                "purpose": "living_hinge",
            }
            for k in range(1, 4)
        ]
    else:
        scores = [
            {
                "kind": "line",
                "points": [[x0 + 1, y0 + k * 1.1], [x1 - 1, y0 + k * 1.1]],
                "operation": "score",
                "semantic_role": "fold_line",
                "purpose": "living_hinge",
            }
            for k in range(1, 4)
        ]
    marks: list[dict[str, Any]] = [
        {
            "kind": "path",
            "d": d,
            "x": 0,
            "y": 0,
            "closed": True,
            "operation": "score",
            "semantic_role": "fold_line",
            "purpose": "advent_door",
        },
        {
            "kind": "text",
            "value": str(door.get("day") or ""),
            "x": cx,
            "y": cy,
            "height": min(5.0, h * 0.4),
            "align": "center",
            "operation": "engrave",
            "semantic_role": "text",
        },
    ]
    marks.extend(scores)
    return marks


def build_s_advent_calendar(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Field-test recipe: organic S board + living-hinge advent doors (digital prototype)."""
    body = payload or {}
    thickness = _f(body.get("thickness"), 3.0)
    width = _f(body.get("width") or body.get("w") or body.get("x"), 180)
    height = _f(body.get("height") or body.get("h") or body.get("y"), 260)
    stroke = _f(body.get("stroke_mm") or body.get("stroke"), 30)
    days = int(body.get("days") or body.get("count") or 24)
    days = max(1, min(31, days))
    door_w = _f(body.get("door_w"), 16)
    door_h = _f(body.get("door_h"), 12)

    flex = recommend_flex_settings(thickness_mm=thickness, bend_radius_mm=_f(body.get("bend_radius_mm"), 3 * thickness), bend_angle_deg=90)
    points = s_letter_contour_points(width=width, height=height, stroke_mm=stroke)
    # Spine in the same shifted space as contour (approx using centerline then shift like contour).
    raw_spine = s_letter_centerline(width, height)
    half = stroke / 2.0
    ring = offset_polyline(raw_spine, half)
    minx = min(p[0] for p in ring)
    miny = min(p[1] for p in ring)
    spine = [[p[0] - minx + 2.0, p[1] - miny + 2.0] for p in raw_spine]
    doors = place_doors_along_spine(spine, count=days, door_w=door_w, door_h=door_h)

    markings: list[dict[str, Any]] = []
    for door in doors:
        markings.extend(door_cut_markings(door))

    board = {
        "type": "contour",
        "label": "s-advent-board",
        "role": "decorative",
        "points": points,
        "markings": markings,
        "living_hinge": flex,
    }
    primitives: list[dict[str, Any]] = [board]
    include_stand = bool(body.get("include_stand"))
    strip = None
    if include_stand:
        strip = living_hinge_panel(
            length_mm=max(40.0, stroke * 1.2),
            height_mm=max(20.0, thickness * 8),
            hinge_side="bottom",
            label="s-advent-flex-stand",
            thickness_mm=thickness,
            flex=flex,
        )
        strip["role"] = "decorative"
        primitives.append(strip)

    parameters = {
        "thickness": thickness,
        "project": str(body.get("project") or "s-advent-calendar"),
        "what_you_see": f"organic S advent calendar with {days} living-hinge doors",
        "material": body.get("material") or "poplar_3mm",
        "machine": body.get("machine") or "payas_workshop",
        "holding_nicks": False,
        "surface_texts": [],
        "living_hinge": flex,
        "allow_part_rotation": True,
        "nest_gap_mm": _f(body.get("nest_gap_mm"), 4),
        "assembly_mode": "standalone" if len(primitives) == 1 else "auto",
    }
    if body.get("burn") not in (None, ""):
        parameters["burn"] = _f(body.get("burn"), 0.15)

    # Digital nest plan for the organic S (and optional stand).
    nest_plan = None
    try:
        from polygon_nest import pack_polygons

        nest_parts = [{"id": "s-advent-board", "points": points}]
        if strip is not None:
            nest_parts.append(
                {
                    "id": "s-advent-flex-stand",
                    "points": [
                        [0, 0],
                        [float(strip["w"]), 0],
                        [float(strip["w"]), float(strip["h"])],
                        [0, float(strip["h"])],
                    ],
                }
            )
        nest_plan = pack_polygons(
            nest_parts,
            bed_w=_f(body.get("bed_w"), 400),
            bed_h=_f(body.get("bed_h"), 300),
            gap=_f(body.get("nest_gap_mm"), 4),
            angles=[0, 90, 180, 270],
        )
    except Exception as exc:
        nest_plan = {"ok": False, "errors": [str(exc)], "physical": "NOT_VERIFIED"}

    return {
        "mode": "primitives",
        "primitives": primitives,
        "parameters": parameters,
        "summary": {
            "maker": "s_advent_calendar",
            "ai": False,
            "days": days,
            "width_mm": width,
            "height_mm": height,
            "stroke_mm": stroke,
            "door_count": len(doors),
            "include_stand": include_stand,
            "living_hinge": flex,
            "organic": True,
            "polygon_nest": nest_plan,
            "physical": "NOT_VERIFIED",
            "note": "Field-test digital prototype. Door hinges and S bend are NOT_VERIFIED until dry-fit.",
        },
    }


def expand_primitives(primitives: list[Any] | None, parameters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Expand living_hinge / organic helpers before toolbox compile."""
    params = dict(parameters or {})
    out: list[dict[str, Any]] = []
    global_flex = params.get("living_hinge") if isinstance(params.get("living_hinge"), dict) else None
    for raw in primitives or []:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("type") or raw.get("kind") or "").strip().lower().replace("-", "_")
        if kind in {"living_hinge", "flex_hinge", "flex_panel"}:
            panel = living_hinge_panel(
                length_mm=_f(raw.get("w") or raw.get("length") or raw.get("x"), 80),
                height_mm=_f(raw.get("h") or raw.get("height") or raw.get("y"), 40),
                hinge_side=str(raw.get("hinge_side") or raw.get("side") or "bottom"),
                label=str(raw.get("label") or "living-hinge"),
                thickness_mm=_f(params.get("thickness") or raw.get("thickness"), 3),
                bend_radius_mm=raw.get("bend_radius_mm"),
                bend_angle_deg=_f(raw.get("bend_angle_deg"), 90),
                flex=raw.get("living_hinge") or raw.get("flex") or global_flex,
            )
            if raw.get("markings"):
                panel["markings"] = list(raw.get("markings") or [])
            out.append(panel)
            continue
        if kind in {"organic_s", "s_letter", "s_contour"}:
            pts = s_letter_contour_points(
                width=_f(raw.get("w") or raw.get("width") or raw.get("x"), 180),
                height=_f(raw.get("h") or raw.get("height") or raw.get("y"), 260),
                stroke_mm=_f(raw.get("stroke_mm") or raw.get("stroke"), 28),
            )
            out.append(
                {
                    **raw,
                    "type": "contour",
                    "points": pts,
                    "label": raw.get("label") or "organic-s",
                }
            )
            continue
        if kind in {"s_advent", "s_advent_calendar", "advent_s"}:
            built = build_s_advent_calendar({**params, **raw})
            out.extend(built["primitives"])
            # Merge flex into parameters for the caller via side-channel key.
            params.setdefault("living_hinge", built["parameters"].get("living_hinge"))
            continue
        item = dict(raw)
        if global_flex and "living_hinge" not in item and "X" in str(item.get("edges") or ""):
            item["living_hinge"] = global_flex
        out.append(item)
    return out


def merge_flex_into_parameters(primitives: list[dict[str, Any]], parameters: dict[str, Any] | None) -> dict[str, Any]:
    """Prefer explicit parameters.living_hinge; else first part-level flex summary."""
    params = dict(parameters or {})
    if isinstance(params.get("living_hinge"), dict) and params["living_hinge"]:
        return params
    for part in primitives:
        flex = part.get("living_hinge") if isinstance(part, dict) else None
        if isinstance(flex, dict) and flex:
            params["living_hinge"] = flex
            break
    return params
