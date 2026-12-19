"""Satellite imagery metadata extraction, normalization, previews, and tiling.

Uses Rasterio as primary GeoTIFF reader/reprojector when available, with a standards-compliant
Pillow TIFF GeoKey tag fallback for environments where GDAL/Rasterio native DLLs are restricted.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from app.geospatial.geometry import WGS84_CRS

try:
    import rasterio
    from rasterio.warp import transform_bounds

    RASTERIO_AVAILABLE = True
except Exception:
    rasterio = None
    transform_bounds = None
    RASTERIO_AVAILABLE = False

ALLOWED_IMAGERY_EXTENSIONS = {".tif", ".tiff", ".geotiff", ".png", ".jpg", ".jpeg"}


def _read_geotiff_tags_via_pillow(image_path: Path) -> Dict[str, Any]:
    """Extract basic GeoTIFF CRS/bounds from standard TIFF GeoTags (33550, 33922, 34735)."""
    info: Dict[str, Any] = {
        "crs": None,
        "bounds": None,
        "resolution_m": None,
        "is_georeferenced": False,
        "width_px": None,
        "height_px": None,
        "band_count": 3,
    }
    with Image.open(image_path) as im:
        info["width_px"], info["height_px"] = im.size
        mode_bands = {"L": 1, "LA": 2, "RGB": 3, "RGBA": 4}
        info["band_count"] = mode_bands.get(im.mode, 3)
        tags = getattr(im, "tag_v2", None)
        if tags:
            pixel_scale = tags.get(33550)  # ModelPixelScaleTag (dx, dy, dz)
            tiepoint = tags.get(33922)     # ModelTiepointTag (i,j,k, x,y,z)
            geokeys = tags.get(34735)      # GeoKeyDirectoryTag
            epsg = None
            if geokeys and len(geokeys) >= 4:
                num_keys = geokeys[3]
                for idx in range(num_keys):
                    base = 4 + idx * 4
                    if base + 3 >= len(geokeys):
                        break
                    key_id, loc, _count, value = geokeys[base : base + 4]
                    # GeographicTypeGeoKey (2048) or ProjectedCSTypeGeoKey (3072)
                    if key_id in (2048, 3072) and loc == 0 and value not in (0, 32767):
                        epsg = int(value)
                        break
            if pixel_scale and tiepoint and len(pixel_scale) >= 2 and len(tiepoint) >= 6:
                dx, dy = float(pixel_scale[0]), float(pixel_scale[1])
                x0, y0 = float(tiepoint[3]), float(tiepoint[4])
                minx = x0
                maxy = y0
                maxx = x0 + dx * info["width_px"]
                miny = y0 - dy * info["height_px"]
                info["crs"] = f"EPSG:{epsg}" if epsg else WGS84_CRS
                info["bounds"] = {
                    "minx": round(minx, 7),
                    "miny": round(miny, 7),
                    "maxx": round(maxx, 7),
                    "maxy": round(maxy, 7),
                }
                if epsg == 4326 or (epsg is None and -180 <= minx <= 180 and -90 <= miny <= 90):
                    mid_lat = (miny + maxy) / 2.0
                    m_per_deg_lat = 111320.0
                    m_per_deg_lon = 111320.0 * max(0.1, float(np.cos(np.radians(mid_lat))))
                    info["resolution_m"] = round((abs(dx) * m_per_deg_lon + abs(dy) * m_per_deg_lat) / 2.0, 3)
                else:
                    info["resolution_m"] = round((abs(dx) + abs(dy)) / 2.0, 3)
                info["is_georeferenced"] = True
    return info


def inspect_and_preview_image(
    image_path: Path,
    preview_output_path: Path,
    georef_hint: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Extract spatial metadata using Rasterio (when available) or Pillow GeoTIFF/image fallback.

    PNG/JPEG images without georeferencing metadata are explicitly flagged as preview-only.
    """
    ext = image_path.suffix.lower()
    if ext not in ALLOWED_IMAGERY_EXTENSIONS:
        raise ValueError(f"Unsupported imagery format: {ext}")

    metadata: Dict[str, Any] = {
        "file_format": ext.lstrip(".").upper(),
        "crs": None,
        "is_georeferenced": False,
        "preview_only": True,
        "bounds": None,
        "width_px": None,
        "height_px": None,
        "band_count": None,
        "resolution_m": None,
        "normalization_status": "NORMALIZED_PREVIEW",
        "preview_path": None,
    }

    if ext in (".tif", ".tiff", ".geotiff") and RASTERIO_AVAILABLE:
        try:
            with rasterio.open(image_path) as src:
                metadata["width_px"] = int(src.width)
                metadata["height_px"] = int(src.height)
                metadata["band_count"] = int(src.count)
                if src.crs is not None:
                    metadata["crs"] = src.crs.to_string()
                    metadata["is_georeferenced"] = True
                    metadata["preview_only"] = False
                    bounds_wgs = transform_bounds(src.crs, WGS84_CRS, *src.bounds)
                    metadata["bounds"] = {
                        "minx": round(float(bounds_wgs[0]), 7),
                        "miny": round(float(bounds_wgs[1]), 7),
                        "maxx": round(float(bounds_wgs[2]), 7),
                        "maxy": round(float(bounds_wgs[3]), 7),
                    }
                    res_x, res_y = src.res
                    if src.crs.is_geographic:
                        mid_lat = (bounds_wgs[1] + bounds_wgs[3]) / 2.0
                        m_per_deg_lat = 111320.0
                        m_per_deg_lon = 111320.0 * max(0.1, float(np.cos(np.radians(mid_lat))))
                        metadata["resolution_m"] = round(
                            (abs(res_x) * m_per_deg_lon + abs(res_y) * m_per_deg_lat) / 2.0, 3
                        )
                    else:
                        metadata["resolution_m"] = round((abs(res_x) + abs(res_y)) / 2.0, 3)

                band_indices = [1, 2, 3] if src.count >= 3 else [1]
                arr = _normalize_raster_to_uint8(src.read(band_indices))
                rgb = np.repeat(arr[0][:, :, None], 3, axis=2) if arr.shape[0] == 1 else np.transpose(arr, (1, 2, 0))
                _save_preview_png(rgb, preview_output_path)
                metadata["preview_path"] = str(preview_output_path)
        except Exception as exc:
            raise ValueError(f"Unable to read TIFF raster: {exc}") from exc
    elif ext in (".tif", ".tiff", ".geotiff"):
        try:
            tag_info = _read_geotiff_tags_via_pillow(image_path)
            metadata.update(
                {
                    "width_px": tag_info["width_px"],
                    "height_px": tag_info["height_px"],
                    "band_count": tag_info["band_count"],
                    "crs": tag_info["crs"],
                    "bounds": tag_info["bounds"],
                    "resolution_m": tag_info["resolution_m"],
                    "is_georeferenced": tag_info["is_georeferenced"],
                    "preview_only": not tag_info["is_georeferenced"],
                    "normalization_status": "NORMALIZED_GEOTIFF_TAG_READER",
                }
            )
            with Image.open(image_path) as im:
                rgb_arr = np.array(im.convert("RGB"))
                _save_preview_png(rgb_arr, preview_output_path)
                metadata["preview_path"] = str(preview_output_path)
        except Exception as exc:
            raise ValueError(f"Unable to read TIFF image: {exc}") from exc
    else:
        try:
            with Image.open(image_path) as im:
                rgb_im = im.convert("RGB")
                metadata["width_px"], metadata["height_px"] = rgb_im.size
                metadata["band_count"] = 3
                _save_preview_png(np.array(rgb_im), preview_output_path)
                metadata["preview_path"] = str(preview_output_path)
        except Exception as exc:
            raise ValueError(f"Unable to read image file: {exc}") from exc

    # Apply explicit manual georeferencing hint for PNG/JPEG or ungeoreferenced TIFF
    if not metadata["is_georeferenced"] and georef_hint:
        minx = float(georef_hint["minx"])
        miny = float(georef_hint["miny"])
        maxx = float(georef_hint["maxx"])
        maxy = float(georef_hint["maxy"])
        if maxx > minx and maxy > miny and -180 <= minx <= 180 and -90 <= miny <= 90:
            metadata["crs"] = georef_hint.get("crs", WGS84_CRS)
            metadata["bounds"] = {
                "minx": round(minx, 7),
                "miny": round(miny, 7),
                "maxx": round(maxx, 7),
                "maxy": round(maxy, 7),
            }
            metadata["is_georeferenced"] = True
            metadata["preview_only"] = False
            mid_lat = (miny + maxy) / 2.0
            if metadata["width_px"] and metadata["height_px"]:
                width_m = (maxx - minx) * 111320.0 * max(0.1, float(np.cos(np.radians(mid_lat))))
                height_m = (maxy - miny) * 111320.0
                metadata["resolution_m"] = round(
                    ((width_m / metadata["width_px"]) + (height_m / metadata["height_px"])) / 2.0, 3
                )
            metadata["normalization_status"] = "GEOREFERENCED_MANUAL"

    return metadata


def _normalize_raster_to_uint8(arr: np.ndarray) -> np.ndarray:
    arr = arr.astype(np.float32)
    out = np.zeros_like(arr, dtype=np.uint8)
    for idx in range(arr.shape[0]):
        band = arr[idx]
        valid = band[np.isfinite(band)]
        if valid.size == 0:
            continue
        p2, p98 = np.percentile(valid, [2, 98])
        scaled = np.clip(band, 0, 255) if p98 <= p2 else np.clip((band - p2) / (p98 - p2) * 255.0, 0, 255)
        out[idx] = scaled.astype(np.uint8)
    return out


def _save_preview_png(rgb_arr: np.ndarray, output_path: Path, max_dim: int = 1280) -> None:
    h, w = rgb_arr.shape[:2]
    scale = min(1.0, max_dim / max(h, w))
    if scale < 1.0:
        rgb_arr = cv2.resize(rgb_arr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb_arr).save(output_path, format="PNG")


def generate_image_tiles(
    image: np.ndarray,
    tile_size: int = 640,
    overlap: int = 128,
) -> List[Tuple[int, int, np.ndarray]]:
    """Slice a large raster image into overlapping tiles for building detection inference."""
    h, w = image.shape[:2]
    stride = max(64, tile_size - overlap)
    tiles: List[Tuple[int, int, np.ndarray]] = []
    y_positions = list(range(0, max(1, h - tile_size + 1), stride))
    x_positions = list(range(0, max(1, w - tile_size + 1), stride))
    if y_positions[-1] + tile_size < h:
        y_positions.append(max(0, h - tile_size))
    if x_positions[-1] + tile_size < w:
        x_positions.append(max(0, w - tile_size))

    for y in y_positions:
        for x in x_positions:
            tile = image[y : min(h, y + tile_size), x : min(w, x + tile_size)]
            if tile.shape[0] < tile_size or tile.shape[1] < tile_size:
                pad_h = tile_size - tile.shape[0]
                pad_w = tile_size - tile.shape[1]
                tile = cv2.copyMakeBorder(tile, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)
            tiles.append((x, y, tile))
    return tiles


def pixel_box_to_wgs84_polygon(
    box_xyxy: Tuple[float, float, float, float],
    width_px: int,
    height_px: int,
    bounds_wgs84: Dict[str, float],
) -> Dict[str, Any]:
    """Map an image pixel bounding box back to a WGS84 GeoJSON Polygon."""
    x1, y1, x2, y2 = box_xyxy
    minx, miny, maxx, maxy = bounds_wgs84["minx"], bounds_wgs84["miny"], bounds_wgs84["maxx"], bounds_wgs84["maxy"]
    dx = (maxx - minx) / max(1, width_px)
    dy = (maxy - miny) / max(1, height_px)
    lon1, lon2 = minx + x1 * dx, minx + x2 * dx
    lat1, lat2 = maxy - y1 * dy, maxy - y2 * dy
    return {
        "type": "Polygon",
        "coordinates": [[[lon1, lat1], [lon2, lat1], [lon2, lat2], [lon1, lat2], [lon1, lat1]]],
    }
