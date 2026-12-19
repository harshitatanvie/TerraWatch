from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "TerraWatch"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEMO_MODE: bool = True
    API_PREFIX: str = "/api"

    # Security
    JWT_SECRET_KEY: str = Field(
        default="terrawatch-dev-secret-change-me-in-production-64chars-minimum-012345"
    )
    JWT_REFRESH_SECRET_KEY: str = Field(
        default="terrawatch-dev-refresh-secret-change-me-in-production-64chars-987654"
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Database
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'storage' / 'terrawatch.db').as_posix()}"

    # File storage
    STORAGE_DIR: str = str(BACKEND_DIR / "storage")
    MAX_UPLOAD_SIZE_MB: int = 50

    # AI detection
    YOLO_MODEL_PATH: str = ""
    YOLO_CONFIDENCE_THRESHOLD: float = 0.35
    YOLO_IOU_THRESHOLD: float = 0.45
    TILE_SIZE: int = 640
    TILE_OVERLAP: int = 128

    # Geospatial defaults
    DEFAULT_BOUNDARY_TOLERANCE_M: float = 1.0
    DEFAULT_PROXIMITY_THRESHOLDS_M: str = "5,10,25,50"

    # Risk weights
    RISK_WEIGHT_OVERLAP: float = 0.35
    RISK_WEIGHT_CONFIDENCE: float = 0.20
    RISK_WEIGHT_TEMPORAL: float = 0.20
    RISK_WEIGHT_RESTRICTION: float = 0.15
    RISK_WEIGHT_QUALITY: float = 0.10

    # Rate limiting
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 180

    # SMTP
    SMTP_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "alerts@terrawatch.example.org"
    SMTP_USE_TLS: bool = True

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def proximity_thresholds_list(self) -> List[float]:
        values: List[float] = []
        for item in self.DEFAULT_PROXIMITY_THRESHOLDS_M.split(","):
            item = item.strip()
            if item:
                try:
                    values.append(float(item))
                except ValueError:
                    continue
        return sorted(values) if values else [5.0, 10.0, 25.0, 50.0]

    @property
    def storage_path(self) -> Path:
        path = Path(self.STORAGE_DIR)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    def ensure_storage_dirs(self) -> None:
        for sub in ("uploads", "imagery", "evidence", "reports", "temp"):
            (self.storage_path / sub).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_storage_dirs()
    return settings
