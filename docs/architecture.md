# TerraWatch System Architecture

## Layer Overview

```text
React + TypeScript + Leaflet + Recharts (Frontend :5173)
              │  HTTPS / REST + JWT Bearer (Refresh Rotation)
              ▼
FastAPI Application (:8000)
  ├── Middleware: Request Logging, Security Headers, CORS, Rate Limiter
  ├── Auth & RBAC: Argon2, JWT Access/Refresh, Role Guards
  ├── Geospatial Layer: Shapely STRtree, PyProj UTM Projection, GeoJSON/KML/SHP ZIP
  ├── Imagery Layer: Rasterio (primary) / Pillow TIFF GeoKey fallback, Normalization, Tiling
  ├── AI Adapter: PyTorch / Ultralytics YOLO tiled inference + NMS + Explicit DEMO fallback
  ├── Detection Engines: Encroachment Intersection Engine + Temporal Change Engine
  ├── Risk Engine: Explainable 0–100 Weighted Scorer (configurable, reproducible)
  └── Reporting Engine: ReportLab PDF, CSV, GeoJSON
              │
              ▼
PostgreSQL 16 + PostGIS 3.4 (GiST Spatial Indexes)  [SQLite fallback for local dev]
+ Secure Filesystem Storage (/storage/uploads, /imagery, /evidence, /reports)
```

## Projected CRS Area Methodology

Calculating square metres directly on EPSG:4326 (latitude/longitude degrees) produces severely distorted results because longitude degree length varies with $\cos(\text{latitude})$.

TerraWatch implements `choose_utm_crs(lon, lat)`:
1. Determines UTM zone: $\text{zone} = \lfloor (\text{lon} + 180) / 6 \rfloor + 1$
2. Selects Northern (`EPSG:326xx`) or Southern (`EPSG:327xx`) hemisphere EPSG code.
3. Reprojects polygons using `pyproj.Transformer(..., always_xy=True)` into metres prior to computing `.area`, `.length`, `.intersection()`, `.buffer(tolerance_m)`, and `.distance()`.

## Risk Scoring Formula (v1.0)

Weights are normalized and configurable via `/api/settings`:
- Spatial overlap severity (`0.35`): combines overlap percentage and absolute affected area bonus (capped at +25 at ≥500 m²).
- Detection confidence (`0.20`): scaled 0–100 from detection confidence.
- Temporal change evidence (`0.20`): `NEW`=95, `MODIFIED`=70, `UNKNOWN`=45, `EXISTING`=30.
- Land restriction classification (`0.15`): `PROTECTED_ZONE`=95, `FOREST_AREA`=92, `RESTRICTED_ZONE`=90, `GOVERNMENT_LAND`=75, `PUBLIC_LAND`=62 (boosted to ≥96 if overlapping a restricted zone).
- Data quality (`0.10`): rewards verified boundaries, linked georeferenced imagery, and temporal baseline presence; marks score `PROVISIONAL` whenever any component is missing.

Categories: `0–29` Low, `30–59` Medium, `60–79` High, `80–100` Critical.
