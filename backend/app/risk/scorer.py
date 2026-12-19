from dataclasses import dataclass
from typing import Dict, Optional


DEFAULT_WEIGHTS = {
    "overlap": 0.35,
    "confidence": 0.20,
    "temporal": 0.20,
    "restriction": 0.15,
    "quality": 0.10,
}

RESTRICTION_SCORES = {
    "PROTECTED_ZONE": 95.0,
    "FOREST_AREA": 92.0,
    "RESTRICTED_ZONE": 90.0,
    "GOVERNMENT_LAND": 75.0,
    "PUBLIC_LAND": 62.0,
}

TEMPORAL_SCORES = {
    "NEW": 95.0,
    "MODIFIED": 70.0,
    "EXISTING": 30.0,
    "UNKNOWN": 45.0,
}


@dataclass
class RiskResult:
    total_score: float
    risk_category: str
    is_provisional: bool
    data_quality_label: str
    weights: Dict[str, float]
    factors: Dict[str, Dict[str, float | str]]
    explanation: str
    formula_version: str = "v1.0"


def categorize_score(score: float) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 30:
        return "MEDIUM"
    return "LOW"


def normalize_weights(weights: Optional[Dict[str, float]]) -> Dict[str, float]:
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        for k in w:
            if k in weights and weights[k] is not None:
                w[k] = max(0.0, float(weights[k]))
    total = sum(w.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {k: round(v / total, 4) for k, v in w.items()}


def calculate_risk_score(
    overlap_percentage: float,
    overlap_area_sqm: float,
    detection_confidence: float,
    change_status: str,
    ownership_category: str,
    parcel_verified: bool = True,
    has_georeferenced_imagery: bool = True,
    has_temporal_comparison: bool = True,
    intersection_type: str = "PARTIAL_OVERLAP",
    restricted_zone_overlap: bool = False,
    weights: Optional[Dict[str, float]] = None,
) -> RiskResult:
    """Compute a transparent, reproducible 0–100 potential encroachment risk score.

    This score prioritizes human verification workflows only; it never constitutes legal proof.
    """
    norm_w = normalize_weights(weights)

    # 1. Spatial overlap severity (0-100)
    if intersection_type == "PROXIMITY_ALERT":
        overlap_raw = 20.0
    else:
        pct_component = min(100.0, max(0.0, overlap_percentage))
        area_bonus = min(25.0, overlap_area_sqm / 20.0)  # +25 at >= 500 m²
        overlap_raw = min(100.0, 0.78 * pct_component + area_bonus)

    # 2. AI detection confidence (0-100)
    conf_raw = min(100.0, max(0.0, detection_confidence * 100.0))

    # 3. Temporal change evidence (0-100)
    temporal_key = (change_status or "UNKNOWN").upper()
    temporal_raw = TEMPORAL_SCORES.get(temporal_key, 45.0)
    if not has_temporal_comparison:
        temporal_raw = min(temporal_raw, 45.0)

    # 4. Land restriction classification (0-100)
    cat_key = (ownership_category or "PUBLIC_LAND").upper()
    restriction_raw = RESTRICTION_SCORES.get(cat_key, 60.0)
    if restricted_zone_overlap:
        restriction_raw = max(restriction_raw, 96.0)

    # 5. Boundary & data quality (0-100)
    quality_points = 40.0
    missing_items: list[str] = []
    if parcel_verified:
        quality_points += 25.0
    else:
        missing_items.append("parcel boundary not yet verified")
    if has_georeferenced_imagery:
        quality_points += 20.0
    else:
        missing_items.append("no georeferenced imagery linked")
    if has_temporal_comparison:
        quality_points += 15.0
    else:
        missing_items.append("no historical temporal baseline")
    quality_raw = min(100.0, quality_points)
    is_provisional = len(missing_items) > 0
    if quality_raw >= 85:
        quality_label = "HIGH"
    elif quality_raw >= 60:
        quality_label = "MODERATE"
    else:
        quality_label = "LOW"

    overlap_contrib = round(overlap_raw * norm_w["overlap"], 2)
    conf_contrib = round(conf_raw * norm_w["confidence"], 2)
    temporal_contrib = round(temporal_raw * norm_w["temporal"], 2)
    restriction_contrib = round(restriction_raw * norm_w["restriction"], 2)
    quality_contrib = round(quality_raw * norm_w["quality"], 2)

    total_score = round(
        min(100.0, max(0.0, overlap_contrib + conf_contrib + temporal_contrib + restriction_contrib + quality_contrib)),
        2,
    )
    category = categorize_score(total_score)

    factors = {
        "spatial_overlap": {
            "raw_score": round(overlap_raw, 2),
            "weight": norm_w["overlap"],
            "contribution": overlap_contrib,
            "detail": f"{overlap_percentage:.1f}% overlap ({overlap_area_sqm:.1f} m²) [{intersection_type}]",
        },
        "detection_confidence": {
            "raw_score": round(conf_raw, 2),
            "weight": norm_w["confidence"],
            "contribution": conf_contrib,
            "detail": f"Detection confidence {detection_confidence * 100:.1f}%",
        },
        "temporal_change": {
            "raw_score": round(temporal_raw, 2),
            "weight": norm_w["temporal"],
            "contribution": temporal_contrib,
            "detail": f"Structure temporal status: {temporal_key}",
        },
        "land_restriction": {
            "raw_score": round(restriction_raw, 2),
            "weight": norm_w["restriction"],
            "contribution": restriction_contrib,
            "detail": f"Category: {cat_key}" + (" + Restricted zone overlap" if restricted_zone_overlap else ""),
        },
        "data_quality": {
            "raw_score": round(quality_raw, 2),
            "weight": norm_w["quality"],
            "contribution": quality_contrib,
            "detail": f"Data quality: {quality_label}" + (f" (missing: {', '.join(missing_items)})" if missing_items else ""),
        },
    }

    explanation = (
        f"Score {total_score:.1f}/100 ({category})"
        + (" [PROVISIONAL]" if is_provisional else "")
        + f". Driven by spatial overlap (+{overlap_contrib:.1f}), "
        f"detection confidence (+{conf_contrib:.1f}), "
        f"temporal evidence (+{temporal_contrib:.1f}), "
        f"land restriction (+{restriction_contrib:.1f}), "
        f"and data quality (+{quality_contrib:.1f}). "
        "Automated indicator only — field verification and ownership deed checks are required."
    )

    return RiskResult(
        total_score=total_score,
        risk_category=category,
        is_provisional=is_provisional,
        data_quality_label=quality_label,
        weights=norm_w,
        factors=factors,
        explanation=explanation,
    )
