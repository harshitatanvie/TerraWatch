"""Secure parsers for GeoJSON, KML, and Shapefile ZIP uploads."""

import io
import json
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import geopandas as gpd
from shapely.geometry import Polygon, shape

from app.geospatial.geometry import WGS84_CRS, validate_and_normalize_geometry


ALLOWED_VECTOR_EXTENSIONS = {".geojson", ".json", ".kml", ".zip"}
MAX_ZIP_MEMBERS = 64
MAX_ZIP_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB


def _safe_extract_zip(zip_bytes: bytes, dest_dir: Path) -> List[Path]:
    """Extract a ZIP archive safely, blocking zip-slip traversal and zip bombs."""
    dest_resolved = dest_dir.resolve()
    extracted: List[Path] = []
    total_size = 0

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        members = zf.infolist()
        if len(members) > MAX_ZIP_MEMBERS:
            raise ValueError(f"ZIP archive contains too many files ({len(members)} > {MAX_ZIP_MEMBERS}).")

        for info in members:
            name = info.filename
            # Reject absolute paths or parent directory traversal
            if name.startswith("/") or name.startswith("\\") or ".." in Path(name).parts:
                raise ValueError(f"Unsafe path detected inside ZIP archive: {name}")
            if info.is_dir():
                continue
            total_size += info.file_size
            if total_size > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise ValueError("ZIP archive exceeds maximum uncompressed size limit.")

            target = (dest_resolved / name).resolve()
            if dest_resolved not in target.parents:
                raise ValueError(f"Archive path traversal attempt blocked: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            extracted.append(target)
    return extracted


def _parse_kml_bytes(data: bytes) -> List[Tuple[Any, Dict[str, Any], str]]:
    """Parse KML Polygon / MultiGeometry features safely using stdlib XML."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid KML XML: {exc}") from exc

    def strip_ns(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    features: List[Tuple[Any, Dict[str, Any], str]] = []
    for elem in root.iter():
        if strip_ns(elem.tag) != "Placemark":
            continue
        props: Dict[str, Any] = {}
        name_val = ""
        desc_val = ""
        for child in elem:
            ctag = strip_ns(child.tag)
            if ctag == "name" and child.text:
                name_val = child.text.strip()
            elif ctag == "description" and child.text:
                desc_val = child.text.strip()
            elif ctag == "ExtendedData":
                for data_el in child.iter():
                    if strip_ns(data_el.tag) in ("Data", "SimpleData"):
                        key = data_el.attrib.get("name")
                        if not key:
                            continue
                        if strip_ns(data_el.tag) == "SimpleData" and data_el.text:
                            props[key] = data_el.text.strip()
                        else:
                            for val_el in data_el:
                                if strip_ns(val_el.tag) == "value" and val_el.text:
                                    props[key] = val_el.text.strip()
        if name_val:
            props.setdefault("name", name_val)
        if desc_val:
            props.setdefault("description", desc_val)

        # Find Polygon outerBoundaryIs/LinearRing/coordinates
        for poly_el in elem.iter():
            if strip_ns(poly_el.tag) != "Polygon":
                continue
            outer_coords = None
            holes = []
            for sub in poly_el:
                stag = strip_ns(sub.tag)
                if stag == "outerBoundaryIs":
                    for coord_el in sub.iter():
                        if strip_ns(coord_el.tag) == "coordinates" and coord_el.text:
                            outer_coords = _parse_kml_coords(coord_el.text)
                elif stag == "innerBoundaryIs":
                    for coord_el in sub.iter():
                        if strip_ns(coord_el.tag) == "coordinates" and coord_el.text:
                            holes.append(_parse_kml_coords(coord_el.text))
            if outer_coords and len(outer_coords) >= 4:
                geom = Polygon(outer_coords, holes=holes if holes else None)
                features.append((geom, dict(props), WGS84_CRS))
    if not features:
        raise ValueError("No valid Polygon features found in KML file.")
    return features


def _parse_kml_coords(coord_text: str) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for token in coord_text.replace("\n", " ").replace("\t", " ").split():
        parts = token.split(",")
        if len(parts) >= 2:
            pts.append((float(parts[0]), float(parts[1])))
    if pts and pts[0] != pts[-1]:
        pts.append(pts[0])
    return pts


def parse_vector_upload(
    filename: str,
    content: bytes,
    default_crs: str = WGS84_CRS,
) -> List[Dict[str, Any]]:
    """Parse GeoJSON, KML, or Shapefile ZIP bytes into normalized WGS84 features."""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_VECTOR_EXTENSIONS:
        raise ValueError(
            f"Unsupported vector format '{suffix}'. Allowed: GeoJSON (.geojson, .json), KML (.kml), Shapefile ZIP (.zip)."
        )

    raw_features: List[Tuple[Any, Dict[str, Any], str]] = []

    if suffix in (".geojson", ".json"):
        try:
            payload = json.loads(content.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"Invalid GeoJSON syntax: {exc}") from exc

        crs_hint = default_crs
        if isinstance(payload, dict) and "crs" in payload:
            crs_obj = payload.get("crs") or {}
            crs_name = (crs_obj.get("properties") or {}).get("name")
            if crs_name:
                crs_hint = crs_name

        ftype = payload.get("type") if isinstance(payload, dict) else None
        if ftype == "FeatureCollection":
            for feat in payload.get("features") or []:
                if not feat or not feat.get("geometry"):
                    continue
                geom = shape(feat["geometry"])
                raw_features.append((geom, dict(feat.get("properties") or {}), crs_hint))
        elif ftype == "Feature":
            if not payload.get("geometry"):
                raise ValueError("GeoJSON Feature has no geometry.")
            raw_features.append((shape(payload["geometry"]), dict(payload.get("properties") or {}), crs_hint))
        elif ftype in ("Polygon", "MultiPolygon"):
            raw_features.append((shape(payload), {}, crs_hint))
        else:
            raise ValueError("GeoJSON must be a FeatureCollection, Feature, Polygon, or MultiPolygon.")

    elif suffix == ".kml":
        raw_features = _parse_kml_bytes(content)

    elif suffix == ".zip":
        with tempfile.TemporaryDirectory() as tmp:
            extracted = _safe_extract_zip(content, Path(tmp))
            shp_files = [p for p in extracted if p.suffix.lower() == ".shp"]
            if not shp_files:
                raise ValueError("Shapefile ZIP archive must contain at least one .shp file.")
            gdf = gpd.read_file(shp_files[0])
            source_crs = str(gdf.crs) if gdf.crs is not None else default_crs
            for _, row in gdf.iterrows():
                geom = row.geometry
                if geom is None or geom.is_empty:
                    continue
                props = {
                    k: (None if (v is None or (isinstance(v, float) and v != v)) else v)
                    for k, v in row.drop(labels=["geometry"]).to_dict().items()
                }
                # Ensure JSON serializable props
                props = {k: (v if isinstance(v, (str, int, float, bool, type(None))) else str(v)) for k, v in props.items()}
                raw_features.append((geom, props, source_crs))

    if not raw_features:
        raise ValueError("No valid geometries were found in the uploaded file.")

    normalized: List[Dict[str, Any]] = []
    for geom, props, src_crs in raw_features:
        _, meta = validate_and_normalize_geometry(geom, source_crs=src_crs, auto_repair=True)
        normalized.append({"properties": props, "geometry_meta": meta})
    return normalized
