"""Standalone CLI helper wrapping TerraWatch's tiled YOLO BuildingDetectorAdapter."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.detector import BuildingDetectorAdapter


if __name__ == "__main__":
    adapter = BuildingDetectorAdapter()
    print(json.dumps(adapter.status(), indent=2))
