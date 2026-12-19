"""Building Footprint Detection Model Adapter.

IMPORTANT:
Standard COCO-pretrained YOLO weights do NOT reliably detect satellite building rooftops.
Configure `YOLO_MODEL_PATH` to point to a building-footprint-trained checkpoint (.pt)
for real inference. When no valid checkpoint is configured, this adapter explicitly operates
in DEMO MODE and never labels sample footprints as real AI model predictions.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import get_settings
from app.geospatial.imagery import generate_image_tiles, pixel_box_to_wgs84_polygon


def _box_iou_xyxy(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    iw = max(0.0, x2 - x1)
    ih = max(0.0, y2 - y1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def apply_nms(
    detections: List[Dict[str, Any]],
    iou_threshold: float = 0.45,
) -> List[Dict[str, Any]]:
    """Non-Maximum Suppression across tiled inference boxes."""
    if not detections:
        return []
    ordered = sorted(detections, key=lambda d: d["confidence"], reverse=True)
    kept: List[Dict[str, Any]] = []
    for cand in ordered:
        c_box = tuple(cand["bbox_xyxy"])
        if all(_box_iou_xyxy(c_box, tuple(k["bbox_xyxy"])) < iou_threshold for k in kept):
            kept.append(cand)
    return kept


class BuildingDetectorAdapter:
    """Adapter supporting real YOLO satellite building checkpoints with explicit DEMO fallback."""

    def __init__(self, model_path: Optional[str] = None):
        settings = get_settings()
        self.model_path = (model_path if model_path is not None else settings.YOLO_MODEL_PATH).strip()
        self._model = None
        self._load_error: Optional[str] = None

    @property
    def checkpoint_exists(self) -> bool:
        return bool(self.model_path) and Path(self.model_path).is_file()

    def status(self) -> Dict[str, Any]:
        return {
            "configured_model_path": self.model_path or None,
            "checkpoint_available": self.checkpoint_exists,
            "mode": "MODEL_INFERENCE" if self.checkpoint_exists else "DEMO_MODE",
            "warning": (
                None
                if self.checkpoint_exists
                else (
                    "No building-footprint YOLO checkpoint configured (YOLO_MODEL_PATH). "
                    "Standard COCO weights are intentionally NOT auto-downloaded for satellite imagery. "
                    "Detections run in explicitly labeled DEMO MODE until a trained checkpoint is provided."
                )
            ),
            "load_error": self._load_error,
        }

    def _ensure_model_loaded(self) -> Any:
        if self._model is not None:
            return self._model
        if not self.checkpoint_exists:
            raise FileNotFoundError(
                f"Configured YOLO building checkpoint not found: '{self.model_path}'"
            )
        try:
            from ultralytics import YOLO

            self._model = YOLO(self.model_path)
            return self._model
        except Exception as exc:
            self._load_error = str(exc)
            raise RuntimeError(f"Failed to load YOLO checkpoint: {exc}") from exc

    def detect_on_image(
        self,
        image_path: Path,
        bounds_wgs84: Dict[str, float],
        confidence_threshold: float = 0.35,
        iou_threshold: float = 0.45,
        tile_size: int = 640,
        tile_overlap: int = 128,
    ) -> Dict[str, Any]:
        """Execute tiled YOLO inference with overlap and NMS on a georeferenced raster preview."""
        model = self._ensure_model_loaded()
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"Could not read image at {image_path}")

        height_px, width_px = img.shape[:2]
        tiles = generate_image_tiles(img, tile_size=tile_size, overlap=tile_overlap)
        raw_detections: List[Dict[str, Any]] = []

        for offset_x, offset_y, tile in tiles:
            results = model.predict(
                source=tile,
                conf=confidence_threshold,
                iou=iou_threshold,
                verbose=False,
            )
            for res in results:
                boxes = getattr(res, "boxes", None)
                if boxes is None:
                    continue
                for box in boxes:
                    xyxy = box.xyxy[0].tolist()
                    conf = float(box.conf[0].item())
                    cls_id = int(box.cls[0].item())
                    label = res.names.get(cls_id, "building") if hasattr(res, "names") else "building"
                    gx1 = max(0.0, min(float(width_px), xyxy[0] + offset_x))
                    gy1 = max(0.0, min(float(height_px), xyxy[1] + offset_y))
                    gx2 = max(0.0, min(float(width_px), xyxy[2] + offset_x))
                    gy2 = max(0.0, min(float(height_px), xyxy[3] + offset_y))
                    if gx2 <= gx1 or gy2 <= gy1:
                        continue
                    raw_detections.append(
                        {
                            "bbox_xyxy": [gx1, gy1, gx2, gy2],
                            "confidence": round(conf, 4),
                            "label": str(label),
                        }
                    )

        merged = apply_nms(raw_detections, iou_threshold=iou_threshold)
        footprints: List[Dict[str, Any]] = []
        for det in merged:
            poly_geojson = pixel_box_to_wgs84_polygon(
                tuple(det["bbox_xyxy"]), width_px, height_px, bounds_wgs84
            )
            footprints.append(
                {
                    "label": det["label"],
                    "confidence": det["confidence"],
                    "bbox_pixel": {
                        "x1": round(det["bbox_xyxy"][0], 1),
                        "y1": round(det["bbox_xyxy"][1], 1),
                        "x2": round(det["bbox_xyxy"][2], 1),
                        "y2": round(det["bbox_xyxy"][3], 1),
                    },
                    "geojson": poly_geojson,
                    "source": "MODEL_INFERENCE",
                }
            )

        return {
            "mode": "MODEL_INFERENCE",
            "model_name": Path(self.model_path).stem,
            "tiles_processed": len(tiles),
            "raw_count": len(raw_detections),
            "merged_count": len(footprints),
            "detections": footprints,
        }
