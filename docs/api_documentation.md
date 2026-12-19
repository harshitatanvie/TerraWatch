# TerraWatch API Documentation

Interactive OpenAPI / Swagger UI is served live at **`/docs`** (and ReDoc at **`/redoc`**).

## Authentication
- `POST /api/auth/login` — Exchange email & password for JWT access + refresh token pair.
- `POST /api/auth/register` — **ADMIN only.** Register a new user with role (`ADMIN`, `LAND_OFFICER`, `VIEWER`).
- `POST /api/auth/refresh` — Rotate refresh token (old token is immediately revoked).
- `POST /api/auth/logout` — Revoke refresh token(s).
- `GET /api/auth/me` / `PUT /api/auth/me` — Read or update authenticated user profile.
- `POST /api/auth/change-password` — Change password and revoke existing refresh tokens.

## Land Parcels
- `POST /api/parcels/upload` — **ADMIN / LAND_OFFICER.** Upload GeoJSON, KML, or Shapefile ZIP; validates, repairs self-intersections, reprojects to WGS84, computes UTM area, checks duplicates.
- `GET /api/parcels` — Paginated, searchable, filterable parcel listing.
- `GET /api/parcels/geojson/all` — GeoJSON FeatureCollection for Leaflet map rendering.
- `GET /api/parcels/restricted-zones` — Restricted-zone GeoJSON FeatureCollection.
- `GET /api/parcels/{parcel_id}` — Parcel details, ownership records, and audit history.
- `GET /api/parcels/{parcel_id}/geometry` — Single GeoJSON Feature.
- `PUT /api/parcels/{parcel_id}` — **ADMIN / LAND_OFFICER.** Update metadata/verification status.
- `DELETE /api/parcels/{parcel_id}` — **ADMIN only.** Delete parcel.

## Satellite Imagery
- `POST /api/imagery/upload` — **ADMIN / LAND_OFFICER.** Upload GeoTIFF/TIFF/PNG/JPEG; extracts CRS, bounds, dimensions, resolution; flags unreferenced images as preview-only.
- `GET /api/imagery` / `GET /api/imagery/{image_id}` / `GET /api/imagery/{image_id}/preview` / `DELETE /api/imagery/{image_id}`.

## AI Detection & Temporal Change
- `GET /api/detection/model-status` — Reports whether a building-footprint YOLO checkpoint is configured or if running in DEMO MODE.
- `POST /api/detection/upload-footprints` — Upload building polygons (GeoJSON/KML/ZIP).
- `POST /api/detection/run` — Execute tiled YOLO inference (or explicit DEMO MODE fallback).
- `GET /api/detection/runs` / `GET /api/detection/runs/{run_id}` / `GET /api/detection/buildings` / `GET /api/detection/buildings/geojson`.
- `POST /api/change-detection/run` — Compare historical vs. recent footprints + OpenCV image-difference supporting evidence.
- `GET /api/change-detection` / `GET /api/change-detection/{comparison_id}`.

## Encroachment Detection & Case Management
- `POST /api/encroachment/analyze` — Execute projected-CRS intersection engine, risk scoring, and auto-case creation (supports `async_mode: true` with `/api/jobs/{job_id}`).
- `GET /api/encroachment/cases` — Filterable, sortable, paginated cases.
- `GET /api/encroachment/cases/geojson` — Overlap polygons for GIS map.
- `GET /api/encroachment/cases/{case_id}` — Full case details, geometries, risk breakdown, evidence, and audit history.
- `PUT /api/encroachment/cases/{case_id}/status` — Update status (`DISMISSED`/`RESOLVED` require `decision_reason`).
- `POST /api/encroachment/cases/{case_id}/assign` — Assign officer and emit notification.
- `POST /api/encroachment/cases/{case_id}/evidence` / `GET /api/encroachment/cases/{case_id}/evidence/{evidence_id}`.

## Analytics, Reports, Notifications, Audit & Admin
- `GET /api/analytics/overview`, `/risk-distribution`, `/trends`, `/geographical`.
- `POST /api/reports/generate`, `GET /api/reports`, `GET /api/reports/{report_id}/download`.
- `GET /api/notifications`, `PUT /api/notifications/{id}/read`, `PUT /api/notifications/read-all`.
- `GET /api/audit-logs`, `GET /api/users`, `PUT /api/users/{user_id}`, `GET /api/settings`, `PUT /api/settings`.
- `GET /api/health`, `GET /api/health/db`, `GET /api/jobs/{job_id}`.
