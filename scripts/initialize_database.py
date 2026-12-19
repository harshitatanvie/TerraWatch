"""Initialize TerraWatch database schema and optionally populate DEMO MODE data."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _p in (ROOT_DIR, BACKEND_DIR):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.core.config import get_settings
from app.database.base import Base
from app.database.session import engine
import app.models  # noqa: F401
from scripts.generate_demo_data import generate_demo_data


def initialize():
    settings = get_settings()
    settings.ensure_storage_dirs()
    Base.metadata.create_all(bind=engine)
    print(f"Database initialized at: {settings.DATABASE_URL}")
    if "--no-demo" not in sys.argv:
        result = generate_demo_data(reset_existing=("--reset" in sys.argv))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    initialize()
