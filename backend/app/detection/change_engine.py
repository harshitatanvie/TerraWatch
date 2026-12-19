"""Temporal Change Detection Engine.

Primary method: building footprint polygon geometry comparison across dates.
Supporting evidence: OpenCV image-difference analysis when aligned georeferenced imagery exists.
Flags uncertainty whenever lighting, resolution, season, or alignment differ substantially.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import cv2
import numpy as np
from shapely.strtree import STRtree

from app.geospatial.geometry import WGS84_CRS, choose_utm_crs, geom_from_wkt, reproject_geometry


def _compute_iou(geom_a, geom_b) -> float:
    if not geom_a.intersects(geom_b):
        return 0.0
    inter_area = float(geom_a.intersection(geom_b).area)
    if inter_area <= 0:
        return 0.0
    union_area = float(geom_a.union(geom_b).area)
    return inter_area / union_area if union_area > 0 else 0.0


def compare_building_footprints(
    historical_buildings: Sequence[Dict[str, Any]],
    recent_buildings: Sequence[Dict[str, Any]],
    iou_match_threshold: float = 0.25,
    area_change_threshold_pct: float = 15.0,
) -> Dict[str, Any]:
    """Compare historical and recent building polygons to classify NEW, REMOVED, MODIFIED, UNCHANGED."""
    hist_geoms = [geom_from_wkt(b["geom_wkt"]) for b in historical_buildings]
    recent_geoms = [geom_from_wkt(b["geom_wkt"]) for b in recent_buildings]

    hist_tree = STRtree(hist_geoms) if hist_geoms else None
    matched_hist: set[int] = set()

    new_items: List[Dict[str, Any]] = []
    modified_items: List[Dict[str, Any]] = []
    unchanged_items: List[Dict[str, Any]] = []
    removed_items: List[Dict[str, Any]] = []

    for r_idx, r_b in enumerate(recent_buildings):
        r_geom = recent_geoms[r_idx]
        best_h_idx: Optional[int] = None
        best_iou = 0.0

        if hist_tree is not None:
            for h_idx in hist_tree.query(r_geom):
                h_i = int(h_idx)
                iou = _compute_iou(hist_geoms[h_i], r_geom)
                if iou > best_iou:
                    best_iou = iou
                    best_h_idx = h_i

        if best_h_idx is None or best_iou < iou_match_threshold:
            new_items.append(
                {
                    "building_id": r_b["id"],
                    "building_code": r_b["building_code"],
                    "area_sqm": r_b["area_sqm"],
                    "confidence": r_b["confidence"],
                    "status": "NEW",
                }
            )
            continue

        matched_hist.add(best_h_idx)
        h_b = historical_buildings[best_h_idx]
        c = r_geom.centroid
        proj_crs = choose_utm_crs(c.x, c.y)
        r_area = float(reproject_geometry(r_geom, WGS84_CRS, proj_crs).area)
        h_area = float(reproject_geometry(hist_geoms[best_h_idx], WGS84_CRS, proj_crs).area)
        pct_diff = abs(r_area - h_area) / max(1.0, h_area) * 100.0

        if pct_diff >= area_change_threshold_pct:
            modified_items.append(
                {
                    "building_id": r_b["id"],
                    "building_code": r_b["building_code"],
                    "matched_historical_code": h_b["building_code"],
                    "historical_area_sqm": round(h_area, 2),
                    "recent_area_sqm": round(r_area, 2),
                    "area_delta_sqm": round(r_area - h_area, 2),
                    "iou": round(best_iou, 3),
                    "status": "MODIFIED",
                }
            )
        else:
            unchanged_items.append(
                {
                    "building_id": r_b["id"],
                    "building_code": r_b["building_code"],
                    "matched_historical_code": h_b["building_code"],
                    "area_sqm": round(r_area, 2),
                    "iou": round(best_iou, 3),
                    "status": "UNCHANGED",
                }
            )

    for h_idx, h_b in enumerate(historical_buildings):
        if h_idx not in matched_hist:
            removed_items.append(
                {
                    "building_id": h_b["id"],
                    "building_code": h_b["building_code"],
                    "area_sqm": h_b["area_sqm"],
                    "status": "REMOVED",
                }
            )

    new_area = sum(item["area_sqm"] for item in new_items)
    removed_area = sum(item["area_sqm"] for item in removed_items)
    modified_delta = sum(item["area_delta_sqm"] for item in modified_items)
    net_area_change = round(new_area - removed_area + modified_delta, 2)

    return {
        "new_buildings": new_items,
        "removed_buildings": removed_items,
        "modified_buildings": modified_items,
        "unchanged_buildings": unchanged_items,
        "new_buildings_count": len(new_items),
        "removed_buildings_count": len(removed_items),
        "modified_buildings_count": len(modified_items),
        "unchanged_buildings_count": len(unchanged_items),
        "net_area_change_sqm": net_area_change,
    }


def compute_image_difference_evidence(
    historical_path: Optional[Path],
    recent_path: Optional[Path],
    diff_threshold: int = 32,
) -> Dict[str, Any]:
    """Run OpenCV grayscale absolute difference as supporting visual evidence.

    Also inspects brightness delta and aspect/resolution mismatch to flag uncertainty.
    """
    uncertainty_reasons: List[str] = []
    if not historical_path or not recent_path or not historical_path.exists() or not recent_path.exists():
        return {
            "pixel_diff_pct": None,
            "brightness_delta": None,
            "uncertainty_flag": True,
            "uncertainty_reasons": [
                "Paired georeferenced imagery files were not both available; comparison relies on building footprint vectors only."
            ],
        }

    img1 = cv2.imread(str(historical_path))
    img2 = cv2.imread(str(recent_path))
    if img1 is None or img2 is None:
        return {
            "pixel_diff_pct": None,
            "brightness_delta": None,
            "uncertainty_flag": True,
            "uncertainty_reasons": ["Unable to decode one or both raster preview images for pixel diff."],
        }

    h1, w1 = img1.shape[:2]
    h2, w2 = img2.shape[:2]
    res_ratio = max(w1 / max(1, w2), w2 / max(1, w1), h1 / max(1, h2), h2 / max(1, h1))
    if res_ratio > 1.35:
        uncertainty_reasons.append(
            f"Image resolution/aspect mismatch detected (ratio {res_ratio:.2f}x); alignment may be approximate."
        )

    target_w = min(w1, w2, 1024)
    target_h = min(h1, h2, 1024)
    g1 = cv2.cvtColor(cv2.resize(img1, (target_w, target_h)), cv2.COLOR_BGR2GRAY)
    g2 = cv2.cvtColor(cv2.resize(img2, (target_w, target_h)), cv2.COLOR_BGR2GRAY)

    mean1, mean2 = float(np.mean(g1)), float(np.mean(g2))
    brightness_delta = abs(mean1 - mean2)
    if brightness_delta > 28.0:
        uncertainty_reasons.append(
            f"Significant illumination/seasonal difference (mean brightness delta {brightness_delta:.1f}/255)."
        )

    # Mild Gaussian blur reduces registration noise before differencing
    b1 = cv2.GaussianBlur(g1, (5, 5), 0)
    b2 = cv2.GaussianBlur(g2, (5, 5), 0)
    diff = cv2.absdiff(b1, b2)
    _, thresh = cv2.threshold(diff, diff_threshold, 255, cv2.THRESH_BINARY)
    changed_ratio = float(np.count_nonzero(thresh)) / max(1, thresh.size) * 100.0

    return {
        "pixel_diff_pct": round(changed_ratio, 2),
        "brightness_delta": round(brightness_delta, 2),
        "uncertainty_flag": len(uncertainty_reasons) > 0,
        "uncertainty_reasons": uncertainty_reasons,
    }
