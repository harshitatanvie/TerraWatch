# TerraWatch ML Models Directory

Place trained satellite building-footprint detection checkpoints (`.pt` / `.onnx`) here and reference them via `YOLO_MODEL_PATH` in `.env`.

**Important:** Standard COCO-pretrained weights (e.g., `yolov8n.pt`) do NOT detect buildings reliably from overhead satellite imagery and are intentionally not auto-downloaded by TerraWatch.

## Setup
1. Train a YOLO detection/segmentation model on a labeled aerial/satellite building dataset (SpaceNet, WHU, or Inria).
2. Save the resulting checkpoint as e.g. `ml/models/building_detector_v1.pt`.
3. Update `.env`:
   ```env
   YOLO_MODEL_PATH=/app/ml/models/building_detector_v1.pt
   YOLO_CONFIDENCE_THRESHOLD=0.35
   YOLO_IOU_THRESHOLD=0.45
   ```
4. Verify `/api/detection/model-status` returns `"mode": "MODEL_INFERENCE"`.
