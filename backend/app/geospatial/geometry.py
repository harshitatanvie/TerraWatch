import hashlib
import json
import math
from typing import Any, Tuple

from pyproj import CRS, Transformer
from shapely import wkt as shapely_wkt
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform
from shapely.validation import explain_validity, make_valid


WGS84_CRS = "EPSG:4326"


def choose_utm_crs(lon: float, lat: float) -> str:
    """Select an appropriate UTM projected CRS from geographic centroid (WGS84).

    Never compute square-metre areas directly from longitude/latitude degrees.
    """
    lon_clamped = max(-180.0, min(180.0, lon))
    zone = int(math.floor((lon_clamped + 180.0) / 6.0)) + 1
    zone = max(1, min(60, zone))
    epsg = (32600 + zone) if lat >= 0 else (32700 + zone)
    return f"EPSG:{epsg}"


def normalize_crs_string(crs_input: Any) -> str:
    if not crs_input:
        return WGS84_CRS
    try:
        crs = CRS.from_user_input(crs_input)
        epsg = crs.to_epsg()
        return f"EPSG:{epsg}" if epsg else crs.to_string()
    except Exception as exc:
        raise ValueError(f"Invalid or unsupported CRS specification: {crs_input}") from exc


def reproject_geometry(geom: BaseGeometry, source_crs: str, target_crs: str) -> BaseGeometry:
    src = normalize_crs_string(source_crs)
    dst = normalize_crs_string(target_crs)
    if src == dst:
        return geom
    transformer = Transformer.from_crs(src, dst, always_xy=True)
    return transform(transformer.transform, geom)


def extract_polygonal(geom: BaseGeometry) -> BaseGeometry:
    """Ensure geometry is a Polygon or MultiPolygon (extracting polygons from collections)."""
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom
    if hasattr(geom, "geoms"):
        polys = []
        for part in geom.geoms:
            if isinstance(part, Polygon):
                polys.append(part)
            elif isinstance(part, MultiPolygon):
                polys.extend(list(part.geoms))
        if polys:
            return polys[0] if len(polys) == 1 else MultiPolygon(polys)
    raise ValueError(f"Expected Polygon or MultiPolygon geometry, received {geom.geom_type}")


def drop_z(geom: BaseGeometry) -> BaseGeometry:
    """Flatten 3D coordinates (Z) to 2D for consistent storage and intersection."""
    if not geom.has_z:
        return geom
    return transform(lambda x, y, *_z: (x, y), geom)


def validate_and_normalize_geometry(
    geom: BaseGeometry,
    source_crs: str = WGS84_CRS,
    auto_repair: bool = True,
) -> Tuple[BaseGeometry, dict]:
    """Validate, check self-intersections, repair if enabled, reproject to WGS84,
    and compute accurate area/perimeter in a suitable UTM projected CRS.
    """
    notes: list[str] = []
    if geom is None or geom.is_empty:
        raise ValueError("Geometry is empty.")

    geom = drop_z(geom)
    src_crs = normalize_crs_string(source_crs)
    had_self_intersection = False

    if not geom.is_valid:
        reason = explain_validity(geom)
        had_self_intersection = True
        if not auto_repair:
            raise ValueError(f"Invalid geometry (self-intersection or ring error): {reason}")
        geom = make_valid(geom)
        notes.append(f"Auto-repaired invalid geometry: {reason}")

    geom = extract_polygonal(geom)
    geom_wgs84 = reproject_geometry(geom, src_crs, WGS84_CRS)
    if not geom_wgs84.is_valid:
        geom_wgs84 = make_valid(geom_wgs84)
        geom_wgs84 = extract_polygonal(geom_wgs84)

    # Sanity-check WGS84 coordinate bounds
    minx, miny, maxx, maxy = geom_wgs84.bounds
    if not (-180.0 <= minx <= 180.0 and -180.0 <= maxx <= 180.0 and -90.0 <= miny <= 90.0 and -90.0 <= maxy <= 90.0):
        raise ValueError(
            f"Coordinates out of valid WGS84 lon/lat bounds ({minx:.4f}, {miny:.4f}, {maxx:.4f}, {maxy:.4f}). "
            "Check that the source CRS is properly declared."
        )

    centroid = geom_wgs84.centroid
    projected_crs = choose_utm_crs(centroid.x, centroid.y)
    geom_proj = reproject_geometry(geom_wgs84, WGS84_CRS, projected_crs)

    area_sqm = float(geom_proj.area)
    perimeter_m = float(geom_proj.length)
    if area_sqm <= 0:
        raise ValueError("Normalized polygon has zero area.")

    geojson = mapping(geom_wgs84)
    wkt_str = geom_wgs84.wkt
    canonical_hash = hashlib.sha256(
        json.dumps(geojson, sort_keys=True).encode("utf-8")
    ).hexdigest()

    metadata = {
        "source_crs": src_crs,
        "projected_crs": projected_crs,
        "area_sqm": round(area_sqm, 2),
        "perimeter_m": round(perimeter_m, 2),
        "centroid_lat": round(float(centroid.y), 7),
        "centroid_lon": round(float(centroid.x), 7),
        "bbox": {
            "minx": round(float(minx), 7),
            "miny": round(float(miny), 7),
            "maxx": round(float(maxx), 7),
            "maxy": round(float(maxy), 7),
        },
        "geom_wkt": wkt_str,
        "geom_geojson": geojson,
        "geom_hash": canonical_hash,
        "had_self_intersection": had_self_intersection,
        "validation_notes": notes,
    }
    return geom_wgs84, metadata


def geom_from_geojson(geojson_obj: dict) -> BaseGeometry:
    return shape(geojson_obj)


def geom_from_wkt(wkt_str: str) -> BaseGeometry:
    return shapely_wkt.loads(wkt_str)
