"""Core Geospatial Encroachment Detection Engine.

Uses Shapely STRtree spatial indexing and projected UTM coordinate reference systems
for exact square-metre polygon intersection, overlap percentage, and boundary proximity analysis.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

from app.geospatial.geometry import (
    WGS84_CRS,
    choose_utm_crs,
    geom_from_wkt,
    reproject_geometry,
)


@dataclass
class ParcelFeature:
    parcel_id: str
    parcel_code: str
    ownership_category: str
    verification_status: str
    geom_wkt: str


@dataclass
class BuildingFeature:
    building_id: str
    building_code: str
    confidence: float
    change_status: str
    detected_date: str
    geom_wkt: str
    source: str = "DEMO_MODE"


@dataclass
class SpatialIntersectionResult:
    parcel_id: str
    parcel_code: str
    building_id: str
    building_code: str
    intersection_type: str  # FULLY_CONTAINED | PARTIAL_OVERLAP | PROXIMITY_ALERT
    building_area_sqm: float
    overlap_area_sqm: float
    overlap_percentage: float
    boundary_distance_m: float
    boundary_tolerance_m: float
    overlap_geom_geojson: Optional[Dict[str, Any]]
    centroid_lat: float
    centroid_lon: float
    projected_crs: str
    restricted_zone_overlap: bool


def analyze_spatial_intersections(
    parcels: Sequence[ParcelFeature],
    buildings: Sequence[BuildingFeature],
    restricted_zone_wkts: Optional[Sequence[str]] = None,
    boundary_tolerance_m: float = 1.0,
    proximity_threshold_m: float = 10.0,
    include_proximity_alerts: bool = False,
) -> List[SpatialIntersectionResult]:
    """Run spatial intersection analysis across land parcels and building footprints.

    All area and distance calculations execute in an appropriate UTM projected CRS (metres).
    Never computes m² directly from latitude/longitude degrees.
    """
    if not parcels or not buildings:
        return []

    parcel_geoms_wgs: List[BaseGeometry] = [geom_from_wkt(p.geom_wkt) for p in parcels]
    restricted_geoms_wgs: List[BaseGeometry] = [
        geom_from_wkt(w) for w in (restricted_zone_wkts or [])
    ]
    restricted_tree = STRtree(restricted_geoms_wgs) if restricted_geoms_wgs else None

    building_geoms_wgs: List[BaseGeometry] = [geom_from_wkt(b.geom_wkt) for b in buildings]
    building_tree = STRtree(building_geoms_wgs)

    results: List[SpatialIntersectionResult] = []
    seen_pairs: set[tuple[str, str]] = set()

    # Degree buffer used solely as a coarse spatial-index prefilter (~111 km per degree)
    coarse_deg_buffer = (max(boundary_tolerance_m, proximity_threshold_m) + 15.0) / 111000.0

    for p_idx, parcel in enumerate(parcels):
        p_geom_wgs = parcel_geoms_wgs[p_idx]
        centroid = p_geom_wgs.centroid
        proj_crs = choose_utm_crs(centroid.x, centroid.y)
        p_geom_proj = reproject_geometry(p_geom_wgs, WGS84_CRS, proj_crs)

        # Query candidate buildings via spatial index
        query_geom = p_geom_wgs.buffer(coarse_deg_buffer) if include_proximity_alerts else p_geom_wgs.buffer(
            max(0.0, boundary_tolerance_m + 2.0) / 111000.0
        )
        candidate_indices = building_tree.query(query_geom)

        for b_idx in candidate_indices:
            b_idx_int = int(b_idx)
            building = buildings[b_idx_int]
            pair_key = (parcel.parcel_id, building.building_id)
            if pair_key in seen_pairs:
                continue

            b_geom_wgs = building_geoms_wgs[b_idx_int]
            b_geom_proj = reproject_geometry(b_geom_wgs, WGS84_CRS, proj_crs)
            b_area_sqm = float(b_geom_proj.area)
            if b_area_sqm <= 0.0:
                continue

            intersects = p_geom_proj.intersects(b_geom_proj)
            dist_to_boundary = float(p_geom_proj.boundary.distance(b_geom_proj))
            dist_between = 0.0 if intersects else float(p_geom_proj.distance(b_geom_proj))

            overlap_area_sqm = 0.0
            overlap_pct = 0.0
            overlap_geojson: Optional[Dict[str, Any]] = None
            intersection_type: Optional[str] = None

            if intersects:
                inter_proj = p_geom_proj.intersection(b_geom_proj)
                overlap_area_sqm = float(inter_proj.area)
                # Ignore microscopic edge-touching slivers below tolerance
                min_significant_area = max(0.5, boundary_tolerance_m * 0.5)
                if overlap_area_sqm >= min_significant_area:
                    overlap_pct = min(100.0, (overlap_area_sqm / b_area_sqm) * 100.0)
                    # Snap near-complete containment accounting for boundary tolerance
                    if overlap_pct >= 98.5 or p_geom_proj.buffer(boundary_tolerance_m).contains(b_geom_proj):
                        intersection_type = "FULLY_CONTAINED"
                    else:
                        intersection_type = "PARTIAL_OVERLAP"
                    inter_wgs = reproject_geometry(inter_proj, proj_crs, WGS84_CRS)
                    overlap_geojson = mapping(inter_wgs)
                    focus_centroid = inter_wgs.centroid
                else:
                    # Only boundary grazing
                    dist_between = dist_to_boundary
                    if include_proximity_alerts and dist_between <= proximity_threshold_m:
                        intersection_type = "PROXIMITY_ALERT"
                        focus_centroid = b_geom_wgs.centroid
            elif include_proximity_alerts and dist_between <= proximity_threshold_m:
                intersection_type = "PROXIMITY_ALERT"
                focus_centroid = b_geom_wgs.centroid

            if intersection_type is None:
                continue

            # Check restricted zone overlap
            rz_overlap = False
            if restricted_tree is not None:
                rz_hits = restricted_tree.query(b_geom_wgs)
                for rz_idx in rz_hits:
                    if restricted_geoms_wgs[int(rz_idx)].intersects(b_geom_wgs):
                        rz_overlap = True
                        break

            seen_pairs.add(pair_key)
            results.append(
                SpatialIntersectionResult(
                    parcel_id=parcel.parcel_id,
                    parcel_code=parcel.parcel_code,
                    building_id=building.building_id,
                    building_code=building.building_code,
                    intersection_type=intersection_type,
                    building_area_sqm=round(b_area_sqm, 2),
                    overlap_area_sqm=round(overlap_area_sqm, 2),
                    overlap_percentage=round(overlap_pct, 2),
                    boundary_distance_m=round(dist_between, 2),
                    boundary_tolerance_m=round(boundary_tolerance_m, 2),
                    overlap_geom_geojson=overlap_geojson,
                    centroid_lat=round(float(focus_centroid.y), 7),
                    centroid_lon=round(float(focus_centroid.x), 7),
                    projected_crs=proj_crs,
                    restricted_zone_overlap=rz_overlap,
                )
            )

    return results
